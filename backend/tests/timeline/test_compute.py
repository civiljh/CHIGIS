"""연도별 통계의 순수 함수. 모든 값은 시험용으로 지어낸 것이다."""

import numpy as np
import pytest

from chigis.risk.heritage_types import HeritageType
from chigis.risk.levels import LEVEL_LABELS
from chigis.timeline import compute

TOMB, BUDDHIST = HeritageType.TOMB, HeritageType.BUDDHIST


def test_the_base_years_end_with_the_official_year() -> None:
    assert compute.YEARS == (1965, 1975, 1985, 1995, 2005, 2015, 2026)
    assert compute.OFFICIAL_YEAR == 2026
    assert compute.SETTLED_YEARS == (1985, 1995, 2005, 2015)


def test_levels_are_those_of_the_risk_score() -> None:
    levels = compute.level_entries()

    assert [(entry.level, entry.name, entry.min, entry.max) for entry in levels] == [
        (1, "매우 낮음", 0.0, 35.0),
        (2, "낮음", 35.0, 65.0),
        (3, "보통", 65.0, 85.0),
        (4, "높음", 85.0, 95.0),
        (5, "매우 높음", 95.0, 100.0),
    ]
    assert tuple(entry.name for entry in levels) == LEVEL_LABELS


def test_change_classes_cover_every_difference_once() -> None:
    entries = compute.change_class_entries()

    assert [(entry.id, entry.name) for entry in entries] == [
        ("up_large", "많이 올라감"),
        ("up", "올라감"),
        ("similar", "비슷함"),
        ("down", "내려감"),
        ("down_large", "많이 내려감"),
    ]
    covered = [value for entry in entries for value in range(entry.min, entry.max + 1)]
    assert sorted(covered) == list(range(-100, 101))


@pytest.mark.parametrize(
    ("difference", "position"),
    [
        (100, 0),
        (15, 0),
        (14, 1),
        (5, 1),
        (4, 2),
        (0, 2),
        (-4, 2),
        (-5, 3),
        (-14, 3),
        (-15, 4),
        (-100, 4),
    ],
)
def test_a_difference_falls_into_its_class(difference: int, position: int) -> None:
    earlier = np.array([50 if abs(difference) <= 50 else (0 if difference > 0 else 100)])
    current = earlier + difference

    counts = compute.change_counts(current.astype(np.int32), earlier.astype(np.int32))

    assert counts == [int(index == position) for index in range(5)]


def test_changes_are_listed_from_the_nearest_earlier_year() -> None:
    scores = {
        1965: np.array([10, 10], dtype=np.int32),
        1975: np.array([10, 40], dtype=np.int32),
        1985: np.array([30, 41], dtype=np.int32),
    }

    changes = compute.changes_from(1985, scores)

    assert [(change.from_year, change.counts) for change in changes] == [
        (1975, [1, 0, 1, 0, 0]),
        (1965, [2, 0, 0, 0, 0]),
    ]
    assert compute.changes_from(1965, scores) == []


def test_heritage_is_known_from_its_designation_year_on() -> None:
    years = np.array([1965, 1966, 1975, -1], dtype=np.int64)

    assert compute.known_mask(years, 1965).tolist() == [True, False, False, False]
    assert compute.known_mask(years, 1975).tolist() == [True, True, True, False]
    assert compute.known_mask(years, 2026).tolist() == [True, True, True, False]


def test_a_type_with_fewer_than_twenty_known_sites_is_marked() -> None:
    types = [TOMB] * 20 + [BUDDHIST] * 19
    known = np.ones(39, dtype=np.bool_)

    summary = compute.known_summary(types, known)

    assert summary.total == 39
    found = {entry.type: (entry.name, entry.count, entry.few) for entry in summary.by_type}
    assert found == {
        "tomb": ("고분·묘", 20, False),
        "buddhist": ("불교유산", 19, True),
        "fortress": ("성곽·관아", 0, True),
        "living": ("생활·생산·기타", 0, True),
    }
    assert [entry.type for entry in summary.by_type] == ["tomb", "buddhist", "fortress", "living"]


def test_added_sites_are_counted_by_type() -> None:
    types = [TOMB, BUDDHIST, BUDDHIST]

    added = compute.added_summary(types, np.array([False, True, True]))

    assert added.total == 2
    assert [(entry.type, entry.count) for entry in added.by_type] == [
        ("tomb", 0),
        ("buddhist", 2),
        ("fortress", 0),
        ("living", 0),
    ]


def test_a_year_is_compared_with_the_official_score() -> None:
    official = np.array([10.0, 40.0, 70.0, 90.0, 99.0], dtype=np.float32)
    year = np.array([40.0, 10.0, 70.0, 99.0, 90.0], dtype=np.float32)

    found = compute.against_official(year, official)

    # 줄은 그해의 등급, 칸은 지금의 등급.
    assert found.matrix[1][0] == 1  # 그해 낮음, 지금 매우 낮음
    assert found.matrix[0][1] == 1
    assert found.matrix[2][2] == 1
    assert found.matrix[4][3] == 1
    assert found.matrix[3][4] == 1
    assert sum(map(sum, found.matrix)) == 5
    assert found.same_level_cells == 1
    # 순위는 (2, 1, 3, 5, 4)와 (1, 2, 3, 4, 5): 1 − 6·4/(5·24) = 0.8
    assert found.rank_correlation == 0.8


def test_equal_scores_have_no_rank_correlation() -> None:
    values = np.full(4, 50.0, dtype=np.float32)

    found = compute.against_official(values, values)

    assert found.rank_correlation is None
    assert found.same_level_cells == 4


def test_settled_area_is_summed_overall_and_by_level() -> None:
    pixels = np.array([100, 50, 0, 25, 0], dtype=np.int64)
    levels = np.array([1, 1, 3, 3, 5], dtype=np.int8)

    found = compute.settled_summary(pixels, levels)

    assert (found.area_km2, found.share_percent) == (0.0175, 35.0)
    by_level = [
        (entry.level, entry.name, entry.cells, entry.settled_km2, entry.share_percent)
        for entry in found.by_level
    ]
    assert by_level == [
        (1, "매우 낮음", 2, 0.015, 75.0),
        (2, "낮음", 0, 0.0, None),
        (3, "보통", 2, 0.0025, 12.5),
        (4, "높음", 0, 0.0, None),
        (5, "매우 높음", 1, 0.0, 0.0),
    ]


def test_later_keeps_only_the_current_method() -> None:
    captured = [{"area_percent": 5, "site_percent": 12.5, "low": 0.0, "high": 25.0}]
    other = [{"area_percent": 5, "site_percent": 99.0, "low": 90.0, "high": 100.0}]
    group = {"site_count": 8, "block_count": 3, "full": captured, "proximity_only": other}
    found = {
        "known_until": 1985,
        "known_count": 3,
        "later": group,
        "later_apart": {"min_distance_m": 1000, **group, "site_count": 2},
    }

    summary = compute.later_summary(found)

    assert summary.model_dump(mode="json") == {
        "later": {"site_count": 8, "block_count": 3, "captured": captured},
        "later_apart": {
            "site_count": 2,
            "block_count": 3,
            "captured": captured,
            "min_distance_m": 1000,
        },
    }
