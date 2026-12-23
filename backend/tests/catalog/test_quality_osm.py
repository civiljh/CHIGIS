"""OSM 경계·하천의 품질 검사. 좌표는 EPSG:5179의 가짜 사각형과 직선이다."""

from typing import Any

import geopandas as gpd
import pytest
from shapely.geometry import LineString, MultiPolygon, Polygon, box

from chigis.catalog.quality import QualityCheck
from chigis.catalog.quality_osm import run_osm_checks

WEST, SOUTH = 1_130_000.0, 1_740_000.0


def boundary_frame(area_km2: float = 1_400.0, *, geometry: Any = None) -> gpd.GeoDataFrame:
    """가로 40km 사각형. 세로 길이로 면적을 맞춘다."""
    if geometry is None:
        geometry = MultiPolygon(
            [box(WEST, SOUTH, WEST + 40_000.0, SOUTH + area_km2 * 1_000_000 / 40_000.0)]
        )
    return gpd.GeoDataFrame(
        {"name": ["시험용 시"], "osm_id": [7740688]}, geometry=[geometry], crs=5179
    )


def waterway_frame(
    count: int = 1_000, *, names: tuple[str, ...] = ("형산강", "남천", "북천")
) -> gpd.GeoDataFrame:
    """1km 가로 직선 `count`개. 처음 몇 개에 이름을 붙인다."""
    lines = [
        LineString(
            [(WEST + 1_000, SOUTH + 10 + index * 10), (WEST + 2_000, SOUTH + 10 + index * 10)]
        )
        for index in range(count)
    ]
    titles = [names[index] if index < len(names) else None for index in range(count)]
    return gpd.GeoDataFrame(
        {"osm_id": range(count), "kind": ["stream"] * count, "name": titles},
        geometry=lines,
        crs=5179,
    )


def heritage_frame(*polygons: Polygon) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "heritage_code": [f"1190000000000{index:02d}37" for index in range(len(polygons))],
            "name": [f"시험용 유산 {index + 1}" for index in range(len(polygons))],
        },
        geometry=list(polygons),
        crs=5179,
    )


def run(
    boundary: gpd.GeoDataFrame | None = None,
    waterways: gpd.GeoDataFrame | None = None,
    heritage: gpd.GeoDataFrame | None = None,
    previous: dict[str, int] | None = None,
) -> dict[str, QualityCheck]:
    checks = run_osm_checks(
        boundary_frame() if boundary is None else boundary,
        waterway_frame() if waterways is None else waterways,
        heritage,
        previous,
    )
    return {check.check_id: check for check in checks}


def inside(offset: float = 100.0) -> Polygon:
    return box(WEST + offset, SOUTH + offset, WEST + offset + 100, SOUTH + offset + 100)


def test_the_checks_are_listed_in_a_fixed_order() -> None:
    checks = run_osm_checks(boundary_frame(), waterway_frame(), heritage_frame(inside()), None)

    assert [check.check_id for check in checks] == [
        "boundary_geometry",
        "boundary_area",
        "heritage_inside_boundary",
        "waterway_count",
        "waterway_names",
        "waterway_length_inside",
        "count_change",
    ]
    assert {check.status for check in checks} == {"pass"}
    assert all(check.message for check in checks)


@pytest.mark.parametrize(
    ("area", "status"),
    [
        (1_349.9, "fail"),
        (1_350.0, "pass"),
        (1_400.31, "pass"),
        (1_450.0, "pass"),
        (1_450.1, "fail"),
    ],
)
def test_boundary_area_must_be_between_1350_and_1450(area: float, status: str) -> None:
    check = run(boundary=boundary_frame(area))["boundary_area"]

    assert check.status == status
    assert check.value == pytest.approx(area, abs=0.01)


def test_an_invalid_boundary_fails_and_is_not_measured() -> None:
    bowtie = Polygon(
        [
            (WEST, SOUTH),
            (WEST + 40_000, SOUTH + 35_000),
            (WEST + 40_000, SOUTH),
            (WEST, SOUTH + 35_000),
        ]
    )

    checks = run(boundary=boundary_frame(geometry=bowtie))

    assert checks["boundary_geometry"].status == "fail"
    for check_id in ("boundary_area", "heritage_inside_boundary", "waterway_length_inside"):
        assert checks[check_id].status == "warn", check_id
        assert "검사하지 못했습니다" in checks[check_id].message


def test_heritage_areas_that_touch_no_boundary_are_listed_as_a_warning() -> None:
    far = box(WEST - 5_000, SOUTH, WEST - 4_900, SOUTH + 100)
    crossing = box(WEST - 50, SOUTH + 500, WEST + 50, SOUTH + 600)

    check = run(heritage=heritage_frame(inside(), far, crossing))["heritage_inside_boundary"]

    assert check.status == "warn"
    assert check.value == 1
    assert check.items == ["119000000000001" + "37 (시험용 유산 2)"]


def test_without_heritage_data_the_overlap_is_not_reported_as_passing() -> None:
    check = run(heritage=None)["heritage_inside_boundary"]

    assert check.status == "warn"
    assert "검사하지 못했습니다" in check.message
    assert check.value is None


def test_empty_heritage_geometries_are_ignored_by_the_overlap_check() -> None:
    check = run(heritage=heritage_frame(inside(), Polygon()))["heritage_inside_boundary"]

    assert check.status == "pass"


@pytest.mark.parametrize(("count", "status"), [(999, "fail"), (1_000, "pass"), (1_039, "pass")])
def test_at_least_a_thousand_waterways_are_required(count: int, status: str) -> None:
    check = run(waterways=waterway_frame(count))["waterway_count"]

    assert check.status == status
    assert check.value == count


def test_the_three_main_streams_must_be_present() -> None:
    check = run(waterways=waterway_frame(names=("형산강",)))["waterway_names"]

    assert check.status == "fail"
    assert check.items == ["남천", "북천"]


def test_the_length_inside_the_boundary_is_recorded() -> None:
    lines = waterway_frame(count=1_000)
    lines.loc[0, "geometry"] = LineString([(WEST - 500, SOUTH + 10), (WEST + 500, SOUTH + 10)])
    lines.loc[1, "geometry"] = LineString([(WEST - 900, SOUTH + 20), (WEST - 100, SOUTH + 20)])

    check = run(waterways=lines)["waterway_length_inside"]

    # 998개 × 1km + 걸친 선의 안쪽 500m, 바깥의 선은 0
    assert check.value == pytest.approx(998.5, abs=0.05)
    assert check.status == "pass"


def test_a_drop_of_more_than_ten_percent_is_a_warning() -> None:
    check = run(waterways=waterway_frame(1_000), previous={"waterways": 1_200, "boundary": 1})[
        "count_change"
    ]

    assert check.status == "warn"
    assert check.items == ["waterways: 1200건 → 1000건"]
