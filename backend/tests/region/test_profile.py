"""프로필 파일 읽기. 경주시의 값은 코드에 흩어져 있던 값 그대로여야 한다."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from chigis import region
from chigis.geo import crs
from chigis.geo.errors import GeoError
from tests.region.support import SIHEOM, siheom_data

Change = Callable[[dict[str, Any]], object]


def test_gyeongju_holds_the_values_the_code_used_before() -> None:
    profile = region.load_region("gyeongju")

    assert profile.names.model_dump() == {
        "ko": "경주시",
        "short_ko": "경주",
        "en": "Gyeongju",
        "province_ko": "경상북도",
    }
    assert profile.khs.model_dump() == {
        "region_code": "ADD1471300",
        "province_code": "37",
        "museum_name": "국립경주박물관",
        "coordinate_remark": "국립경주박물관 한 지점에 겹침, 서울 좌표 포함",
    }
    assert profile.osm.boundary_relation_id == 7_740_688
    assert profile.osm.boundary_includes_sea is True
    box = profile.osm.waterway_bbox
    assert (box.west, box.south, box.east, box.north) == (128.92, 35.58, 129.58, 36.13)
    tiles = profile.tiles
    assert (tiles.dem_latitudes, tiles.dem_longitudes) == ((35, 36), (128, 129))
    assert (tiles.landcover_latitudes, tiles.landcover_longitudes) == ((33, 36), (126, 129))
    assert tiles.aef == (
        "xgaj4dij8ckxeudoh-0000000000-0000008192.tiff",
        "xw7zlq3jk83rqt229-0000000000-0000000000.tiff",
    )
    assert tiles.wsf_evolution == ("WSFevolution_v1_128_34", "WSFevolution_v1_128_36")
    checks = profile.checks
    assert (checks.bounds.lon, checks.bounds.lat) == ((128.9, 129.6), (35.6, 36.1))
    assert checks.area_km2 == (1_350.0, 1_450.0)
    assert checks.min_waterways == 1_000
    assert checks.waterway_names == ("형산강", "남천", "북천")
    point = checks.elevation_point
    assert point is not None
    assert (point.check_id, point.name) == ("cheomseongdae", "첨성대")
    assert (point.lon, point.lat, point.range_m) == (129.21903, 35.83470, (30.0, 60.0))


def test_the_names_that_stay_in_geo_crs_match_the_default_city() -> None:
    # address, georef, zone이 `crs.LON_RANGE`·`LAT_RANGE`를 가져다 쓴다.
    wide = region.load_region("gyeongju").checks.wide

    assert (wide.lon, wide.lat) == (crs.LON_RANGE, crs.LAT_RANGE)


def test_the_test_city_is_read_from_its_file() -> None:
    assert SIHEOM.names.ko == "시험군"
    assert SIHEOM.checks.elevation_point is None
    assert SIHEOM.checks.waterway_names == ()


def test_the_listed_names_can_all_be_loaded() -> None:
    names = region.available_regions()

    assert "gyeongju" in names
    for name in names:
        region.load_region(name)


def test_an_unknown_name_lists_the_available_ones() -> None:
    with pytest.raises(region.RegionError) as caught:
        region.load_region("nowhere")

    assert "모르는 도시 이름입니다: 'nowhere'" in str(caught.value)
    assert "쓸 수 있는 이름: gyeongju" in str(caught.value)
    assert isinstance(caught.value, GeoError)  # `chigis build`가 입력 오류처럼 알린다


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "bad.json"
    path.write_text(text, encoding="utf-8")
    return path


POINT: dict[str, Any] = {
    "check_id": "outside",
    "name": "바깥",
    "lon": 126.0,
    "lat": 33.2,
    "range_m": [0.0, 10.0],
}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda d: d["names"].pop("en"), "names.en: 값이 없습니다."),
        (lambda d: d["checks"].update(extra=1), "checks.extra: 알 수 없는 칸입니다."),
        (
            lambda d: d["osm"].update(boundary_relation_id="1"),
            "osm.boundary_relation_id: 정수여야 합니다.",
        ),
        (
            lambda d: d["khs"].update(region_code="1471300"),
            "khs.region_code: 형식이 맞지 않습니다.",
        ),
        (
            lambda d: d["checks"].update(area_km2=[200.0, 100.0]),
            "checks.area_km2: 앞의 값이 뒤의 값보다 작아야 합니다.",
        ),
        (
            lambda d: d["names"].update(ko="Siheom"),
            "names.ko: 조사를 붙일 수 있게 한글로 끝나야 합니다.",
        ),
        (lambda d: d["tiles"].update(aef=[]), "tiles.aef: 항목이 모자랍니다."),
        (
            lambda d: d["osm"]["waterway_bbox"].update(east=124.5),
            "osm.waterway_bbox: west < east, south < north여야 합니다.",
        ),
        (
            lambda d: d["osm"]["waterway_bbox"].update(east=127.0),
            "osm.waterway_bbox이(가) checks.wide 밖으로 나갑니다.",
        ),
        (
            lambda d: d["checks"].update(elevation_point=POINT),
            "checks.elevation_point가 checks.bounds 밖에 있습니다.",
        ),
    ],
)
def test_a_bad_file_says_which_field_is_wrong_and_why(
    tmp_path: Path, change: Change, expected: str
) -> None:
    data = siheom_data()
    change(data)
    path = write(tmp_path, json.dumps(data, ensure_ascii=False))

    with pytest.raises(region.RegionError) as caught:
        region.load_profile(path)

    assert "도시 프로필 bad.json이(가) 올바르지 않습니다." in str(caught.value)
    assert expected in str(caught.value)


def test_a_file_that_is_not_json_is_refused(tmp_path: Path) -> None:
    with pytest.raises(region.RegionError, match="JSON 형식이 아닙니다"):
        region.load_profile(write(tmp_path, "{names:"))


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(region.RegionError, match="읽을 수 없습니다"):
        region.load_profile(tmp_path / "none.json")


def test_a_profile_cannot_be_changed_after_loading() -> None:
    with pytest.raises(ValueError, match="frozen"):
        SIHEOM.names.ko = "다른시"  # type: ignore[misc]
