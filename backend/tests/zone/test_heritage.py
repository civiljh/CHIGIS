"""지정·보호구역과의 겹침, 거리, 가장 가까운 유산(ADR-0006, docs/API.md 6장)을 확인한다.

거리가 정확해야 하는 시험은 EPSG:5179 사각형을 바로 넘긴다.
"""

from typing import Any

import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

from chigis.zone.heritage import HeritageResult, analyze_heritage
from tests.zone.support import BASE_E, BASE_N, make_context, site

E, N = BASE_E, BASE_N
ZONE = box(E, N, E + 100, N + 100)


def east_of_zone(gap: float, width: float = 50.0) -> Polygon:
    """구역의 동쪽 변에서 `gap`m 떨어진 사각형."""
    return box(E + 100 + gap, N, E + 100 + gap + width, N + 100)


def analyze(*rows: dict[str, Any], zone: Polygon = ZONE, buffer_m: int = 500) -> HeritageResult:
    context = make_context(heritage=rows)
    return analyze_heritage(context.heritage, zone, buffer_m=buffer_m)


def codes(entries: list[Any]) -> list[str]:
    return [entry.code for entry in entries]


def test_an_overlap_reports_the_area_and_counts_as_distance_zero() -> None:
    result = analyze(
        site("T1", box(E + 50, N, E + 150, N + 100), heritage_type="tomb", era="시험 시대")
    )

    (entry,) = result.summary.overlaps
    assert (entry.code, entry.zone, entry.overlap_area_m2) == ("T1", "designated", 5000.0)
    assert (entry.name, entry.designation) == ("시험용 유산 T1", "사적")
    assert (entry.type, entry.era) == ("tomb", "시험 시대")
    assert result.summary.nearby == []
    nearest = result.summary.nearest
    assert nearest is not None
    assert (nearest.code, nearest.distance_m, nearest.zone) == ("T1", 0.0, "designated")
    assert (nearest.type, nearest.era) == ("tomb", "시험 시대")
    assert result.nearest_distance_m == 0.0


def test_designated_and_protection_areas_are_listed_separately() -> None:
    result = analyze(
        site("T1", box(E, N, E + 30, N + 100)),
        site("T1", box(E + 30, N, E + 90, N + 100), zone_kind="protection"),
    )

    assert [(e.zone, e.overlap_area_m2) for e in result.summary.overlaps] == [
        ("designated", 3000.0),
        ("protection", 6000.0),
    ]
    assert [ref.code for ref in result.overlapping] == ["T1"]  # 문구에서는 유산 하나로 센다
    assert result.summary.nearest is not None
    assert result.summary.nearest.zone == "designated"  # 거리가 같으면 지정구역


def test_touching_an_area_without_sharing_any_is_not_an_overlap() -> None:
    result = analyze(site("T1", east_of_zone(0)))

    assert result.summary.overlaps == []
    assert result.overlapping == ()
    assert [(e.code, e.distance_m) for e in result.summary.nearby] == [("T1", 0.0)]
    assert result.summary.nearest is not None
    assert result.summary.nearest.distance_m == 0.0


def test_a_sliver_that_would_be_shown_as_zero_is_not_an_overlap() -> None:
    sliver = box(E + 99.9999, N, E + 150, N + 100)  # 0.01㎡

    result = analyze(site("T1", sliver))

    assert result.summary.overlaps == []
    assert codes(result.summary.nearby) == ["T1"]


def test_a_small_overlap_above_the_noise_is_reported() -> None:
    result = analyze(site("T1", box(E + 99.9, N, E + 150, N + 100)))  # 10㎡

    assert [e.overlap_area_m2 for e in result.summary.overlaps] == [10.0]


def test_the_distance_is_to_the_designated_and_protection_areas_together() -> None:
    # 공식 자료의 보호구역에는 지정구역이 빠져 있다. 구역은 고리 모양 보호구역 안쪽에 있다.
    core = box(E - 100, N - 100, E + 200, N + 200)
    ring = shapely.difference(box(E - 300, N - 300, E + 400, N + 400), core)
    assert isinstance(ring, Polygon)

    result = analyze(site("T1", core), site("T1", ring, zone_kind="protection"))

    nearest = result.summary.nearest
    assert nearest is not None
    assert (nearest.distance_m, nearest.zone) == (0.0, "designated")
    assert [e.zone for e in result.summary.overlaps] == ["designated"]


def test_a_protection_area_apart_on_one_side_can_be_the_closer_part() -> None:
    result = analyze(
        site("T1", east_of_zone(800)),
        site("T1", box(E - 400, N, E - 100, N + 100), zone_kind="protection"),
    )

    nearest = result.summary.nearest
    assert nearest is not None
    assert (nearest.distance_m, nearest.zone) == (100.0, "protection")
    assert [(e.code, e.zone, e.distance_m) for e in result.summary.nearby] == [
        ("T1", "protection", 100.0)
    ]


def test_parts_at_the_same_distance_report_the_designated_one() -> None:
    result = analyze(
        site("T1", box(E - 200, N, E - 100, N + 100), zone_kind="protection"),
        site("T1", box(E + 200, N, E + 300, N + 100)),
    )

    assert result.summary.nearest is not None
    assert result.summary.nearest.zone == "designated"


def test_the_nearby_list_ends_at_the_requested_distance_inclusive() -> None:
    at = site("T-at", east_of_zone(500))
    beyond = site("T-beyond", box(E - 600, N, E - 501, N + 100))

    assert codes(analyze(at, beyond, buffer_m=500).summary.nearby) == ["T-at"]
    assert codes(analyze(at, beyond, buffer_m=501).summary.nearby) == ["T-at", "T-beyond"]
    assert codes(analyze(at, beyond, buffer_m=499).summary.nearby) == []


def test_nearby_is_ordered_by_distance_then_by_code() -> None:
    result = analyze(
        site("T3", east_of_zone(40)),
        site("T2", box(E - 90, N, E - 40, N + 100)),
        site("T1", box(E, N + 110, E + 100, N + 200)),
    )

    assert [(e.code, e.distance_m) for e in result.summary.nearby] == [
        ("T1", 10.0),
        ("T2", 40.0),
        ("T3", 40.0),
    ]


def test_an_overlapped_site_is_not_repeated_in_nearby() -> None:
    result = analyze(
        site("T1", box(E + 50, N, E + 150, N + 100)),
        site("T1", box(E - 200, N, E - 100, N + 100), zone_kind="protection"),
        site("T2", east_of_zone(100)),
    )

    assert codes(result.summary.nearby) == ["T2"]


def test_the_nearest_of_several_overlapping_sites_is_the_one_covering_the_most_area() -> None:
    result = analyze(
        site("T1", box(E, N, E + 100, N + 30)),
        site("T2", box(E, N + 30, E + 100, N + 60)),
        site("T2", box(E, N + 60, E + 100, N + 80), zone_kind="protection"),
        site("T3", box(E, N + 80, E + 100, N + 100)),
    )

    nearest = result.summary.nearest
    assert nearest is not None
    assert (nearest.code, nearest.distance_m) == ("T2", 0.0)  # 3,000 + 2,000
    assert [ref.code for ref in result.overlapping] == ["T2", "T1", "T3"]
    # 겹친 면적이 넓은 유산부터, 한 유산은 지정구역 다음에 보호구역
    assert [(e.code, e.zone) for e in result.summary.overlaps] == [
        ("T2", "designated"),
        ("T2", "protection"),
        ("T1", "designated"),
        ("T3", "designated"),
    ]


def test_the_overlap_list_is_ordered_by_area_then_code() -> None:
    result = analyze(
        site("T2", box(E, N, E + 100, N + 30)),
        site("T1", box(E, N + 30, E + 100, N + 60)),
        site("T3", box(E, N + 60, E + 100, N + 100)),
    )

    assert codes(result.summary.overlaps) == ["T3", "T1", "T2"]


def test_the_nearest_site_is_reported_even_when_it_is_outside_the_surroundings() -> None:
    result = analyze(site("T1", east_of_zone(2000)))

    assert result.summary.nearby == []
    assert result.summary.nearest is not None
    assert result.summary.nearest.distance_m == 2000.0
    assert result.nearest_distance_m == 2000.0


def test_without_any_heritage_there_is_nothing_to_report() -> None:
    result = analyze()

    assert result.summary.overlaps == []
    assert result.summary.nearby == []
    assert result.summary.nearest is None
    assert result.nearest_distance_m is None
    assert result.sites == ()
    assert result.overlapping == ()


def test_every_kind_of_designation_is_included() -> None:
    result = analyze(
        site("T1", east_of_zone(10), designation="천연기념물"),
        site("T2", east_of_zone(200), designation="명승"),
        site("T3", east_of_zone(300), designation="국가등록문화유산"),
    )

    assert codes(result.summary.nearby) == ["T1", "T2", "T3"]


def test_every_site_is_listed_once_with_the_raw_distance_in_order() -> None:
    result = analyze(
        site("T2", east_of_zone(700.04)),
        site("T1", box(E + 50, N, E + 150, N + 100)),
        site("T1", east_of_zone(5), zone_kind="protection"),
    )

    assert [(ref.code, ref.distance_m) for ref in result.sites] == [
        ("T1", 0.0),
        ("T2", pytest.approx(700.04)),
    ]
    assert result.summary.nearest is not None


def test_distances_are_shown_with_one_decimal() -> None:
    result = analyze(site("T1", east_of_zone(123.456)))

    assert result.summary.nearest is not None
    assert result.summary.nearest.distance_m == 123.5


def test_a_site_inside_a_hole_of_the_zone_is_not_overlapped() -> None:
    zone = Polygon(
        box(E, N, E + 1000, N + 1000).exterior.coords,
        [box(E + 300, N + 300, E + 700, N + 700).exterior.coords],
    )

    result = analyze(site("T1", box(E + 450, N + 450, E + 550, N + 550)), zone=zone)

    assert result.summary.overlaps == []
    assert result.summary.nearest is not None
    assert result.summary.nearest.distance_m == 150.0


def test_several_rows_of_one_area_are_reported_as_one_entry() -> None:
    result = analyze(
        site("T1", box(E, N, E + 100, N + 10)),
        site("T1", box(E, N + 20, E + 100, N + 30)),
        site("T1", east_of_zone(30)),
    )

    assert [(e.zone, e.overlap_area_m2) for e in result.summary.overlaps] == [
        ("designated", 2000.0)
    ]
    assert result.summary.nearest is not None
    assert result.summary.nearest.distance_m == 0.0


def test_a_multipolygon_area_counts_every_piece() -> None:
    pieces = MultiPolygon([box(E, N, E + 10, N + 10), box(E + 90, N + 90, E + 200, N + 200)])

    result = analyze(site("T1", pieces))

    assert [e.overlap_area_m2 for e in result.summary.overlaps] == [200.0]
