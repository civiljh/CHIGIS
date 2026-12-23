"""참고 레이어(GeoJSON)의 속성과 기하. 좌표와 이름은 시험용으로 지어낸 것이다."""

import json
from typing import Any, cast

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box, shape
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import lonlat_to_analysis_array
from chigis.mapdata import layers
from chigis.mapdata.models import HeritageShape, Waterway
from chigis.risk.errors import RiskInputError

E0 = 1_155_000
N0 = 1_760_000


def parse(data: bytes) -> dict[str, Any]:
    def refuse(constant: str) -> None:
        raise AssertionError(f"GeoJSON에 {constant}이 있습니다.")

    payload: dict[str, Any] = json.loads(data, parse_constant=refuse)
    assert payload["type"] == "FeatureCollection"
    return payload


def geometry_of(feature: dict[str, Any]) -> BaseGeometry:
    """feature의 도형을 EPSG:5179로 되돌린다."""

    def convert(coords: np.ndarray) -> np.ndarray:
        easting, northing = lonlat_to_analysis_array(coords[:, 0], coords[:, 1])
        return np.column_stack([easting, northing])

    return shapely.transform(shape(feature["geometry"]), convert)


def heritage(
    code: str,
    geometry: BaseGeometry,
    zone_kind: str = "designated",
    designation: str = "사적",
    kind: str | None = "tomb",
    era: str | None = "시험용 시대",
) -> HeritageShape:
    return HeritageShape(
        code=code,
        zone_kind=zone_kind,
        geometry=geometry,
        name=f"시험용 {code}",
        designation=designation,
        type=kind,
        era=era,
    )


# --- 경계 ----------------------------------------------------------------------------------------


def test_the_boundary_is_one_line_without_properties() -> None:
    city = MultiPolygon([box(E0, N0, E0 + 2000, N0 + 1000)])

    features = parse(layers.boundary_geojson(city))["features"]

    assert len(features) == 1
    assert features[0]["properties"] == {}
    assert features[0]["geometry"]["type"] == "LineString"
    assert geometry_of(features[0]).length == pytest.approx(6000, rel=0.001)


def test_the_boundary_keeps_holes_and_parts_as_lines() -> None:
    donut = box(E0, N0, E0 + 1000, N0 + 1000).difference(
        box(E0 + 400, N0 + 400, E0 + 600, N0 + 600)
    )
    city = MultiPolygon([cast(Polygon, donut), box(E0 + 2000, N0, E0 + 2500, N0 + 500)])

    features = parse(layers.boundary_geojson(city))["features"]

    assert features[0]["geometry"]["type"] == "MultiLineString"
    assert len(features[0]["geometry"]["coordinates"]) == 3


# --- 제외 격자 ------------------------------------------------------------------------------------


def cells(*corners: tuple[int, int]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    easting = np.array([E0 + 100 * col for col, _ in corners], dtype=np.int64)
    northing = np.array([N0 + 100 * row for _, row in corners], dtype=np.int64)
    return easting, northing, ["water"] * len(corners)


def test_excluded_cells_are_merged_and_keep_their_area() -> None:
    block = [(col, row) for col in range(3) for row in range(2)]
    easting, northing, reasons = cells(*block, (10, 10))

    features = parse(layers.excluded_geojson(easting, northing, reasons))["features"]

    assert [f["properties"] for f in features] == [{"reason": "water"}]
    merged = geometry_of(features[0])
    assert merged.geom_type == "MultiPolygon"
    assert len(shapely.get_parts(merged)) == 2
    assert merged.area == pytest.approx(7 * 10_000, rel=0.002)
    assert merged.is_valid


def test_excluded_cells_of_an_unknown_reason_are_an_error() -> None:
    easting, northing, _ = cells((0, 0), (1, 0))

    with pytest.raises(RiskInputError, match="mountain"):
        layers.excluded_geojson(easting, northing, ["water", "mountain"])


def test_no_excluded_cells_gives_an_empty_collection() -> None:
    empty = np.array([], dtype=np.int64)

    assert parse(layers.excluded_geojson(empty, empty, []))["features"] == []


# --- 하천 ----------------------------------------------------------------------------------------


def line(x1: float, y1: float, x2: float, y2: float) -> LineString:
    return LineString([(E0 + x1, N0 + y1), (E0 + x2, N0 + y2)])


def test_waterways_more_than_two_kilometres_from_the_city_are_left_out() -> None:
    city = box(E0, N0, E0 + 1000, N0 + 1000)
    waterways = [
        Waterway("river", "시험용 안쪽 강", line(100, 500, 900, 500)),
        Waterway("stream", "시험용 1.9km", line(2900, 0, 2900, 1000)),
        Waterway("stream", "시험용 2.1km", line(3100, 0, 3100, 1000)),
        Waterway("canal", None, line(500, 500, 6000, 500)),  # 안에서 밖으로: 선 전체를 담는다
    ]

    features = parse(layers.waterways_geojson(waterways, city))["features"]

    assert [f["properties"]["name"] for f in features] == [
        "시험용 안쪽 강",
        "시험용 1.9km",
        None,
    ]
    assert [f["properties"]["kind"] for f in features] == ["river", "stream", "canal"]
    assert geometry_of(features[2]).length == pytest.approx(5500, rel=0.001)


def test_the_distance_is_measured_to_the_city_area_not_only_to_its_outline() -> None:
    city = box(E0, N0, E0 + 10_000, N0 + 10_000)
    middle = Waterway("river", None, line(5000, 4000, 5000, 6000))  # 외곽선까지 4km, 면 안

    assert len(parse(layers.waterways_geojson([middle], city))["features"]) == 1


# --- 지정·보호구역 ------------------------------------------------------------------------------


def sites() -> list[HeritageShape]:
    core = box(E0 + 100, N0 + 100, E0 + 180, N0 + 180)
    ring = box(E0 + 60, N0 + 60, E0 + 220, N0 + 220).difference(core)
    return [
        heritage("S2", box(E0 + 500, N0 + 100, E0 + 540, N0 + 140), "protection", "보물"),
        heritage(
            "S3", box(E0 + 700, N0 + 500, E0 + 720, N0 + 520), "designated", "천연기념물", None
        ),
        heritage("S1", ring, "protection", era=None),
        heritage("S1", core, "designated", era=None),
    ]


def test_heritage_features_have_exactly_the_documented_properties() -> None:
    features = parse(layers.heritage_geojson(sites()))["features"]

    assert [(f["properties"]["code"], f["properties"]["zone"]) for f in features] == [
        ("S1", "designated"),
        ("S1", "protection"),
        ("S2", "protection"),
        ("S3", "designated"),
    ]
    for feature in features:
        assert set(feature["properties"]) == {"code", "name", "designation", "zone", "type"}
        assert feature["geometry"]["type"] in ("Polygon", "MultiPolygon")
    assert features[0]["properties"] == {
        "code": "S1",
        "name": "시험용 S1",
        "designation": "사적",
        "zone": "designated",
        "type": "tomb",
    }
    assert features[3]["properties"]["type"] is None
    assert features[3]["properties"]["designation"] == "천연기념물"


def test_a_protection_ring_keeps_its_hole() -> None:
    features = parse(layers.heritage_geojson(sites()))["features"]

    ring = geometry_of(features[1])
    assert ring.area == pytest.approx(160 * 160 - 80 * 80, rel=0.02)
    assert not ring.contains(Point(E0 + 140, N0 + 140))


def test_heritage_points_are_one_per_code_and_prefer_the_designated_zone() -> None:
    features = parse(layers.heritage_points_geojson(sites()))["features"]

    assert [(f["properties"]["code"], f["properties"]["zone"]) for f in features] == [
        ("S1", "designated"),
        ("S2", "protection"),
        ("S3", "designated"),
    ]
    for feature in features:
        assert feature["geometry"]["type"] == "Point"
        assert set(feature["properties"]) == {"code", "name", "designation", "zone", "type"}
    core = box(E0 + 100, N0 + 100, E0 + 180, N0 + 180)
    assert core.contains(geometry_of(features[0]))


def test_a_heritage_point_lies_on_an_oddly_shaped_zone() -> None:
    ell = Polygon(
        [
            (E0, N0),
            (E0 + 100, N0),
            (E0 + 100, N0 + 10),
            (E0 + 10, N0 + 10),
            (E0 + 10, N0 + 100),
            (E0, N0 + 100),
        ]
    )

    features = parse(layers.heritage_points_geojson([heritage("S1", ell)]))["features"]

    assert ell.distance(geometry_of(features[0])) < 0.2


def test_missing_values_are_null_and_the_files_are_compact() -> None:
    data = layers.heritage_geojson([heritage("S9", box(E0, N0, E0 + 50, N0 + 50), kind=None)])

    assert b'"type":null' in data
    assert b"NaN" not in data
    assert b'""' not in data
    assert b"\n  " not in data  # 좌표마다 줄을 바꾸지 않는다
