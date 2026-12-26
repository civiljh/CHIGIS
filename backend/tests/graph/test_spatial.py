"""Shapely 공간 관계를 손으로 계산한 값과 비교한다. 도형은 지어낸 것이다."""

import math

import pytest

from chigis.graph.spatial import Relation, SiteShape, first_difference, shapely_relations
from tests.graph.shapes import site, square


def relations(*sites: SiteShape) -> list[tuple[str, str, str, float | None]]:
    found = shapely_relations(sites)
    return [(r.a, r.b, r.kind, None if r.value is None else round(r.value, 4)) for r in found]


def test_shapes_that_only_touch_are_near_at_distance_zero() -> None:
    found = relations(site("1", square(0, 0, 100)), site("2", square(100, 0, 100)))

    assert found == [("1", "2", "near", 0.0)]


def test_a_partial_overlap_is_measured() -> None:
    found = relations(site("1", square(0, 0, 100)), site("2", square(60, 70, 100)))

    assert found == [("1", "2", "overlap", 40.0 * 30.0)]


def test_a_shape_inside_another_keeps_its_direction() -> None:
    big, small = square(0, 0, 100), square(10, 10, 20)

    assert relations(site("1", big), site("2", small)) == [
        ("1", "2", "overlap", 400.0),
        ("2", "1", "inside", None),
    ]
    assert relations(site("1", small), site("2", big)) == [
        ("1", "2", "inside", None),
        ("1", "2", "overlap", 400.0),
    ]


def test_the_same_shape_is_same() -> None:
    found = relations(site("1", square(0, 0, 50)), site("2", square(0, 0, 50)))

    assert found == [("1", "2", "overlap", 2500.0), ("1", "2", "same", None)]


@pytest.mark.parametrize(("gap", "expected"), [(499.0, [("1", "2", "near", 499.0)]), (501.0, [])])
def test_five_hundred_metres_is_the_limit(
    gap: float, expected: list[tuple[str, str, str, float | None]]
) -> None:
    found = relations(site("1", square(0, 0, 100)), site("2", square(100 + gap, 0, 100)))

    assert found == expected


def test_distance_uses_both_zones_and_inside_only_the_designated_zone() -> None:
    wide = site("1", square(0, 0, 10), protection=square(0, 0, 100))
    protected_only = site("2", protection=square(40, 40, 10))
    outside = site("3", square(400, 0, 10))

    assert relations(wide, protected_only, outside) == [
        ("1", "2", "overlap", 100.0),
        ("1", "3", "near", 300.0),
        ("2", "3", "near", round(math.hypot(350, 30), 4)),
    ]


@pytest.mark.parametrize(
    ("sticking_out", "kinds"),
    [(0.0004, ["inside", "overlap"]), (0.0006, ["overlap"])],
)
def test_area_noise_is_ignored_for_inside(sticking_out: float, kinds: list[str]) -> None:
    # 100m 변에서 0.0004m 튀어나오면 0.04㎡, 0.0006m면 0.06㎡다.
    inner = square(10, 0, 100, 100)
    outer = square(0, 0, 110 - sticking_out, 100)

    found = relations(site("1", inner), site("2", outer))

    assert [kind for _, _, kind, _ in found] == kinds


def test_an_overlap_as_small_as_noise_is_only_near() -> None:
    found = relations(site("1", square(0, 0, 100)), site("2", square(99.9996, 0, 100)))

    assert found == [("1", "2", "near", 0.0)]


def test_a_tiny_designated_zone_is_not_inside_everything_it_touches() -> None:
    speck = square(0, 0, 0.1)

    found = relations(site("1", speck), site("2", square(0, 0, 100)))

    assert [kind for _, _, kind, _ in found] == ["near"]


def test_no_sites_have_no_relations() -> None:
    assert shapely_relations([]) == []


def test_two_results_are_compared_by_pairs_and_values() -> None:
    near = Relation("1", "2", "near", 12.0)
    inside = Relation("3", "4", "inside", None)

    assert first_difference([near, inside], [inside, Relation("1", "2", "near", 12.009)]) is None
    missing = first_difference([near, inside], [near])
    assert missing is not None
    assert "Shapely에만 1건(예: 3 4 inside)" in missing
    extra = first_difference([near], [near, inside])
    assert extra is not None
    assert "PostGIS에만 1건" in extra
    moved = first_difference([near], [Relation("1", "2", "near", 12.02)])
    assert moved is not None
    assert "값이 다릅니다" in moved
