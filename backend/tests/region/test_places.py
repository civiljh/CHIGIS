"""지어낸 시험군을 고르면 요청 주소, 타일, 검사 기준, 문장이 그 값으로 바뀐다.

경주시의 요청 주소·질의·타일 주소는 각 모듈의 시험이 글자 그대로 확인한다. 여기서는 조사가 붙는
경주시의 문장도 글자 그대로 확인한다.
"""

from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import geopandas as gpd
import numpy as np
import pytest
from numpy.typing import NDArray
from rasterio.transform import Affine
from shapely.geometry import LineString, MultiPolygon, box

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, read_manifest
from chigis.catalog.quality import QualityCheck, check_bounds
from chigis.catalog.quality_osm import _check_names, run_osm_checks
from chigis.catalog.quality_raster import run_dem_checks
from chigis.geo import crs
from chigis.geo.errors import CoordinateError
from chigis.ingest import (
    aef,
    khs_attributes,
    khs_boundary,
    osm_gyeongju,
    osm_overpass,
    raster_datasets,
    refresh_compare,
    refresh_report,
    settlement,
)
from chigis.ingest.errors import InvalidDownloadError
from chigis.risk import levels
from tests.data_support import FIXED_NOW, build_world, make_rig
from tests.ingest.osm_support import boundary_response
from tests.region.support import SIHEOM, variant

# --- 요청과 타일 ---------------------------------------------------------------------------------


def test_requests_use_the_citys_codes() -> None:
    with region.use(SIHEOM):
        download = khs_boundary.request_url()
        listing = khs_attributes.list_url(1)
        boundary = osm_overpass.boundary_query()
        waterways = osm_overpass.waterways_query()

    query = parse_qs(urlsplit(download).query, keep_blank_values=True)
    assert query["sggList"] == ["ADD0000000"]
    # 검색 조건 문구는 두 번 인코딩한다. parse_qs가 한 번 푼다.
    assert unquote(query["searchParams"][0]) == "소재지:가상도>시험군  / "
    assert parse_qs(urlsplit(listing).query)["ccbaCtcd"] == ["00"]
    assert boundary == "[out:json][timeout:90];relation(1);out geom;"
    assert waterways == (
        "[out:json][timeout:150][bbox:33.0,125.0,33.5,125.5];"
        'way["waterway"~"^(river|stream|canal)$"];out geom;'
    )


def test_tiles_follow_the_profile() -> None:
    with region.use(SIHEOM):
        dem = raster_datasets.dem_tiles()
        landcover = raster_datasets.landcover_tiles()
        (embedding,) = aef.tile_urls()
        settled = settlement.wsf_tiles()

    name = "Copernicus_DSM_COG_10_N33_00_E125_00_DEM"
    assert dem == (f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif",)
    assert landcover == (
        "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
        "ESA_WorldCover_10m_2021_v200_N33E123_Map.tif",
    )
    assert embedding.endswith("/annual/2021/52N/test-tile-a.tiff")
    assert settled == (
        "https://download.geoservice.dlr.de/WSF_EVO/files/test-wsf-tile/test-wsf-tile.tif",
    )


def test_overpass_answers_are_read_with_the_citys_range_and_relation() -> None:
    with region.use(SIHEOM):
        assert osm_overpass.rounded_points([{"lat": 33.2, "lon": 125.2}], "선 1") == [(125.2, 33.2)]
        with pytest.raises(InvalidDownloadError, match="선 1에 시험 주변 범위를 벗어난 좌표"):
            osm_overpass.rounded_points([{"lat": 35.8, "lon": 129.2}], "선 1")
        # 시험용 응답은 경주시의 relation이다.
        with pytest.raises(InvalidDownloadError, match=r"요청\(1\)과 다릅니다"):
            osm_overpass.parse_boundary(boundary_response(), "질의", FIXED_NOW)


# --- 좌표와 검사 기준 ----------------------------------------------------------------------------


def test_coordinates_are_checked_against_the_citys_wide_range() -> None:
    with region.use(SIHEOM):
        crs.lonlat_to_analysis(125.2, 33.2)
        with pytest.raises(CoordinateError, match=r"\(경도 124–126\.5, 위도 32–34\.5\)를"):
            crs.lonlat_to_analysis(129.2, 35.8)
        with pytest.raises(CoordinateError, match="순서가 바뀐 것으로 보입니다"):
            crs.lonlat_to_analysis(33.2, 125.2)
        with pytest.raises(CoordinateError, match="시험 주변 범위를 벗어났습니다"):
            crs.analysis_to_lonlat(1_155_200.0, 1_761_100.0)  # 첨성대의 자리


def squares(*centres: tuple[float, float]) -> gpd.GeoDataFrame:
    """EPSG:5179 점을 가운데에 둔 100m 사각형들."""
    return gpd.GeoDataFrame(
        {
            "heritage_code": [str(number) for number in range(len(centres))],
            "source_layer": ["시험"] * len(centres),
        },
        geometry=[box(e - 50, n - 50, e + 50, n + 50) for e, n in centres],
        crs="EPSG:5179",
    )


def test_bounds_are_the_citys_narrow_range() -> None:
    elsewhere = crs.lonlat_to_analysis(129.2, 35.8)
    with region.use(SIHEOM):
        here = crs.lonlat_to_analysis(125.2, 33.2)
        inside = check_bounds(squares(here))
        mixed = check_bounds(squares(here, elsewhere))

    assert inside.message == "모든 항목이 시험군 범위 안에 있습니다."
    assert inside.expected == "경도 125.0–125.5, 위도 33.0–33.5"
    assert (mixed.status, mixed.value, mixed.items) == ("warn", 1, ["1 (시험)"])
    assert mixed.message == "시험군 범위를 벗어난 항목이 1건 있습니다."


def osm_checks(profile: region.RegionProfile, *names: str) -> dict[str, QualityCheck]:
    """144㎢ 사각형 경계와 이름을 붙인 하천 선으로 실행한 OSM 검사."""
    with region.use(profile):
        east, north = crs.lonlat_to_analysis(125.2, 33.2)
        boundary = gpd.GeoDataFrame(
            geometry=[MultiPolygon([box(east, north, east + 12_000, north + 12_000)])],
            crs="EPSG:5179",
        )
        lines = [
            LineString([(east + 100, north + 100 * row), (east + 1_100, north + 100 * row)])
            for row in range(1, len(names) + 1)
        ]
        waterways = gpd.GeoDataFrame({"name": list(names)}, geometry=lines, crs="EPSG:5179")
        checks = run_osm_checks(boundary, waterways, None, None)
    return {check.check_id: check for check in checks}


def test_osm_checks_use_the_citys_thresholds_and_skip_the_names_it_lacks() -> None:
    checks = osm_checks(SIHEOM, "가강", "다내", "라천")

    area = checks["boundary_area"]
    assert (area.status, area.value, area.expected) == ("pass", 144.0, "100–200㎢")
    count = checks["waterway_count"]
    assert (count.status, count.expected) == ("pass", "3건 이상")
    names = checks["waterway_names"]
    assert (names.status, names.message) == (
        "warn",
        "검사하지 못했습니다: 꼭 있어야 하는 하천 이름이 정해져 있지 않습니다",
    )


def test_required_waterway_names_take_the_right_particle() -> None:
    profile = variant(
        osm={"boundary_includes_sea": True}, checks={"waterway_names": ["가강", "다내"]}
    )

    found = osm_checks(profile, "가강", "다내", "라천")
    missing = osm_checks(profile, "가강")

    assert found["boundary_area"].expected == "100–200㎢(바다 포함)"
    assert found["waterway_names"].message == "가강·다내가 있습니다."
    assert missing["waterway_names"].message == "주요 하천이 없습니다: 다내"
    assert missing["waterway_count"].status == "fail"


def last_dem_check(profile: region.RegionProfile, elevation: float) -> QualityCheck:
    data: NDArray[np.float32] = np.full((100, 100), elevation, dtype=np.float32)
    covered = np.ones((100, 100), dtype=bool)
    transform = Affine(0.001, 0.0, 125.2, 0.0, -0.001, 33.3)
    inside = (125.21, 33.21, 125.29, 33.29)
    with region.use(profile):
        checks = run_dem_checks(data, covered, transform, requested=inside, required=inside)
    return checks[-1]


def test_a_city_without_an_elevation_point_skips_that_check() -> None:
    check = last_dem_check(SIHEOM, 45.0)

    assert (check.check_id, check.status) == ("elevation_point", "warn")
    assert check.message == "검사하지 못했습니다: 표고를 확인할 지점이 정해져 있지 않습니다"


def test_the_elevation_check_uses_the_citys_point() -> None:
    point = {
        "check_id": "test_point",
        "name": "시험지점",
        "lon": 125.25,
        "lat": 33.25,
        "range_m": [40.0, 50.0],
    }
    profile = variant(checks={"elevation_point": point})

    flat = last_dem_check(profile, 45.0)
    hill = last_dem_check(profile, 80.0)

    assert (flat.check_id, flat.status) == ("test_point", "pass")
    assert flat.expected == "시험지점 둘레 3×3 화소의 중앙값 40–50m"
    assert flat.message == "시험지점 둘레의 표고는 45.0m입니다."
    assert (hill.check_id, hill.status) == ("test_point", "fail")
    assert hill.message.startswith("시험지점 둘레의 표고 80.0m가 평지의 값이 아닙니다.")


# --- 문장 ----------------------------------------------------------------------------------------


def test_stored_sentences_name_the_city() -> None:
    with region.use(SIHEOM):
        boundary = khs_boundary._notes()[0]
        attributes = khs_attributes._notes(0)
        osm = osm_gyeongju._notes()[0]
        risk = levels.RISK.description

    assert boundary.startswith("지역 코드 ADD0000000(시험군)으로 요청했다. ")
    assert "보관 장소이고, 좌표가 없는" in attributes[0]
    assert attributes[1] == (
        "유물을 옮겨 둔 박물관 이름이 없어 relocated는 판정하지 않았다(모두 false)."
    )
    assert osm.startswith("경계는 시험군 행정경계(OSM relation)이다. ")
    assert risk == "시험군 안에서 문화유산 관련 신호가 강한 순서. 발견 확률이 아니다."


def test_gyeongju_sentences_keep_their_particles() -> None:
    waterways = gpd.GeoDataFrame(
        {"name": ["형산강", "남천", "북천"]},
        geometry=[LineString([(0, 0), (1, 1)])] * 3,
        crs="EPSG:5179",
    )
    with region.use(region.load_region("gyeongju")):
        boundary = khs_boundary._notes()[0]
        relocation = khs_attributes._notes(0)[1]
        rivers = _check_names(waterways).message
        risk = levels.RISK.description

    assert boundary.startswith("지역 코드 ADD1471300(경주시)로 요청했다. ")
    assert relocation == "relocated는 주소(address)에 '국립경주박물관'이 들어 있으면 true다."
    assert rivers == "형산강·남천·북천이 있습니다."
    assert risk == "경주시 안에서 문화유산 관련 신호가 강한 순서. 발견 확률이 아니다."


def test_the_update_check_counts_and_names_the_citys_items() -> None:
    items = [
        khs_attributes.ListItem("1" * 17, "시험군", None),
        khs_attributes.ListItem("2" * 17, "경주시", None),
    ]
    diff = refresh_compare.ListDiff(
        used_count=0,
        previous_city_count=0,
        current_city_count=1,
        updated=[],
        missing=[],
        new_city_items=[refresh_compare.HeritageRef(heritage_code="1" * 17, name="시험 유산")],
    )
    with region.use(SIHEOM):
        codes = refresh_compare._city_codes(items)
        lines = refresh_report._list_lines(diff)

    assert codes == {"1" * 17}
    assert "시험군 항목 0건 → 1건" in lines[0]
    assert lines[-1] == f"  새로 나타남(시험군): 시험 유산 ({'1' * 17})"


def detail(address: str) -> khs_attributes.DetailRecord:
    return khs_attributes.DetailRecord(
        name="시험 유산",
        designation_name="국보",
        category_major=None,
        category_mid=None,
        category_minor=None,
        category_detail=None,
        era=None,
        address=address,
        designated_on=None,
        designated_on_invalid=False,
        api_lon=None,
        api_lat=None,
        coordinates_missing=True,
    )


def test_moved_relics_are_judged_only_with_a_museum_name() -> None:
    stored = detail("가상도 시험군 시험보관소")

    with region.use(SIHEOM):
        assert khs_attributes.attribute_record(stored, None)["relocated"] is False
        (skipped_check,) = khs_attributes._relocation_checks()
    assert (skipped_check.check_id, skipped_check.status) == ("relocated", "warn")

    with region.use(variant(khs={"museum_name": "시험보관소"})):
        assert khs_attributes.attribute_record(stored, None)["relocated"] is True
        assert khs_attributes._relocation_checks() == []
        note = khs_attributes._notes(0)[1]
    assert note == "relocated는 주소(address)에 '시험보관소'가 들어 있으면 true다."


@pytest.mark.parametrize("museum", [True, False])
def test_the_skipped_relocation_check_is_stored_with_the_attributes(
    tmp_path: Path, museum: bool
) -> None:
    gyeongju = region.load_region("gyeongju")
    without = gyeongju.model_copy(
        update={"khs": gyeongju.khs.model_copy(update={"museum_name": None})}
    )
    rig = make_rig(tmp_path, build_world())
    with region.use(gyeongju if museum else without):
        khs_boundary.fetch_boundary(rig.new_run())
        khs_attributes.fetch_attributes(rig.new_run())
    rig.close()

    folder = rig.data_dir / "raw" / khs_attributes.ATTRIBUTES_ID
    manifest = read_manifest(folder / MANIFEST_FILENAME)
    assert manifest is not None
    ids = [check.check_id for check in manifest.quality]
    assert ("relocated" in ids) is not museum
