"""겹친 면적 가중 통계(ADR-0006 "구역 내부", "주변", "지형")를 손으로 계산해 확인한다.

2×2 격자의 가운데 모서리를 둘러싼 100m 사각형은 네 칸과 2,500㎡씩 겹친다.
"""

import numpy as np
import pytest
from shapely.geometry import Polygon, box

from chigis.zone.context import ZoneContext
from chigis.zone.models import HERITAGE_TYPE_KEYS, ClassArea
from chigis.zone.overlay import CellOverlap
from chigis.zone.stats import (
    class_percents,
    inside_summary,
    surroundings_summary,
    terrain_summaries,
)
from tests.zone.support import BASE_E, BASE_N, cell, make_context, water

E, N = BASE_E, BASE_N
# 가운데 모서리(E+100, N+100)를 둘러싼 100m 사각형
CENTRE = box(E + 50, N + 50, E + 150, N + 150)


def overlap(context: ZoneContext, geometry: Polygon) -> CellOverlap:
    return context.cells.index.overlaps(geometry)


def areas(classes: list[ClassArea]) -> list[float]:
    return [item.area_m2 for item in classes]


def percents(classes: list[ClassArea]) -> list[float]:
    return [item.percent for item in classes]


def four_cells(**values: dict[str, float]) -> ZoneContext:
    """(0,0) (1,0) (0,1) (1,1) 네 칸. values는 "col_row": {...}로 칸마다 다른 값을 준다."""
    cells = []
    for row in range(2):
        for col in range(2):
            cells.append(cell(col, row, **values.get(f"c{col}{row}", {})))
    return make_context(cells)


def test_a_square_over_four_cells_splits_their_areas_equally() -> None:
    context = four_cells(
        c00={"risk_score": 90},
        c10={"risk_score": 50},
        c01={"risk_score": 96},
        c11={"risk_score": 10},
    )

    result = overlap(context, CENTRE)

    assert result.indices.size == 4
    assert result.areas == pytest.approx([2500, 2500, 2500, 2500])


def test_the_risk_summary_is_weighted_by_the_overlapping_area() -> None:
    context = four_cells(
        c00={"risk_score": 90},
        c10={"risk_score": 50},
        c01={"risk_score": 96},
        c11={"risk_score": 10},
    )

    summary = inside_summary(context, overlap(context, CENTRE))

    assert summary.area_m2 == 10000.0
    assert summary.risk.mean == 61.5  # (90 + 50 + 96 + 10) / 4
    assert summary.risk.max == 96.0
    assert summary.risk.max_cell_id == f"100m_E{E}_N{N + 100}"
    assert [c.level for c in summary.risk.classes] == [1, 2, 3, 4, 5]
    assert [c.label for c in summary.risk.classes] == [
        "매우 낮음",
        "낮음",
        "보통",
        "높음",
        "매우 높음",
    ]
    assert areas(summary.risk.classes) == [2500.0, 2500.0, 0.0, 2500.0, 2500.0]
    assert percents(summary.risk.classes) == [25.0, 25.0, 0.0, 25.0, 25.0]


def test_unequal_areas_change_the_mean_and_the_percentages() -> None:
    context = four_cells(c00={"risk_score": 90}, c10={"risk_score": 50})

    summary = inside_summary(context, overlap(context, box(E, N, E + 150, N + 100)))

    assert summary.area_m2 == 15000.0
    assert summary.risk.mean == 76.6  # (90×10000 + 50×5000) / 15000 = 76.66…
    assert areas(summary.risk.classes) == [0.0, 5000.0, 0.0, 10000.0, 0.0]
    assert percents(summary.risk.classes) == [0.0, 33.3, 0.0, 66.7, 0.0]


def test_the_level_columns_decide_the_class_areas_not_the_scores() -> None:
    context = four_cells(c00={"risk_score": 10, "risk_level": 5})

    summary = inside_summary(context, overlap(context, box(E, N, E + 100, N + 100)))

    assert areas(summary.risk.classes) == [0.0, 0.0, 0.0, 0.0, 10000.0]
    assert summary.risk.mean == 10.0


def test_a_tie_for_the_highest_score_goes_to_the_north_then_the_west() -> None:
    context = four_cells(
        c00={"risk_score": 20},
        c10={"risk_score": 80},
        c01={"risk_score": 80},
        c11={"risk_score": 80},
    )

    summary = inside_summary(context, overlap(context, CENTRE))

    assert summary.risk.max_cell_id == f"100m_E{E}_N{N + 100}"


def test_environment_is_a_separate_summary_from_its_own_level_column() -> None:
    context = four_cells(
        c00={"environment_score": 10, "environment_level": 4},
        c10={"environment_score": 30, "environment_level": 1},
        c01={"environment_score": 50, "environment_level": 2},
        c11={"environment_score": 70, "environment_level": 2},
    )

    summary = inside_summary(context, overlap(context, CENTRE))

    assert summary.environment.mean == 40.0
    assert summary.environment.max == 70.0
    assert areas(summary.environment.classes) == [2500.0, 5000.0, 0.0, 2500.0, 0.0]
    # 등급 이름은 위험도의 것을 쓴다
    assert [c.label for c in summary.environment.classes] == [c.label for c in summary.risk.classes]
    assert not hasattr(summary.environment, "max_cell_id")


def test_confidence_reports_the_mean_and_minimum_and_uncertainty_the_mean_and_maximum() -> None:
    context = four_cells(
        c00={"data_confidence": 70, "prediction_uncertainty": 4},
        c10={"data_confidence": 30, "prediction_uncertainty": 12},
        c01={"data_confidence": 50, "prediction_uncertainty": 25},
        c11={"data_confidence": 90, "prediction_uncertainty": 31},
    )

    summary = inside_summary(context, overlap(context, CENTRE))

    assert (summary.confidence.mean, summary.confidence.min) == (60.0, 30.0)
    assert areas(summary.confidence.classes) == [0.0, 2500.0, 2500.0, 2500.0, 2500.0]
    assert (summary.uncertainty.mean, summary.uncertainty.max) == (18.0, 31.0)
    assert areas(summary.uncertainty.classes) == [2500.0, 0.0, 2500.0, 2500.0, 2500.0]


def test_types_come_in_a_fixed_order_and_are_classed_by_the_risk_bounds() -> None:
    context = four_cells(
        c00={"score_tomb": 85, "score_living": 34.999996},
        c10={"score_tomb": 84.999996},
        c01={"score_tomb": 35},
        c11={"score_tomb": 95},
    )

    summary = inside_summary(context, overlap(context, CENTRE))

    assert [t.key for t in summary.types] == list(HERITAGE_TYPE_KEYS)
    assert [t.name for t in summary.types] == ["고분·묘", "불교유산", "성곽·관아", "생활·생산·기타"]
    tomb = summary.types[0]
    # 경계값은 위 등급: 85 → 높음, 84.999996 → 보통, 35 → 낮음, 95 → 매우 높음
    assert areas(tomb.classes) == [0.0, 2500.0, 2500.0, 2500.0, 2500.0]
    assert tomb.max == 95.0
    living = summary.types[3]
    assert areas(living.classes) == [2500.0, 7500.0, 0.0, 0.0, 0.0]
    assert living.max == 50.0


def test_a_single_cell_just_below_a_boundary_never_shows_a_mean_above_its_maximum() -> None:
    context = make_context([cell(0, 0, risk_score=34.999996, environment_score=84.999996)])

    summary = inside_summary(context, overlap(context, box(E + 10, N + 10, E + 90, N + 90)))

    assert summary.risk.max == 34.9
    assert summary.risk.mean == 34.9
    assert summary.environment.max == 84.9
    assert summary.environment.mean == 84.9


def test_a_mean_of_stored_float32_scores_is_not_pulled_down_by_their_error() -> None:
    context = four_cells(
        c00={"risk_score": 61.3},
        c10={"risk_score": 61.1},
        c01={"risk_score": 61.3},
        c11={"risk_score": 61.1},
    )

    summary = inside_summary(context, overlap(context, CENTRE))

    assert summary.risk.mean == 61.2
    assert summary.risk.max == 61.3


@pytest.mark.parametrize(
    "triangle",
    [
        Polygon([(E + 13, N + 7), (E + 271, N + 33), (E + 99, N + 249), (E + 13, N + 7)]),
        Polygon([(E + 1, N + 1), (E + 299.3, N + 2), (E + 150.7, N + 298.9), (E + 1, N + 1)]),
    ],
)
def test_the_shown_class_areas_add_up_to_the_shown_area(triangle: Polygon) -> None:
    cells = [cell(col, row, risk_score=20 * col + 30 * row) for row in range(3) for col in range(3)]
    context = make_context(cells)

    summary = inside_summary(context, overlap(context, triangle))

    assert summary.area_m2 == pytest.approx(triangle.area, abs=0.06)
    for part in (
        summary.risk.classes,
        summary.environment.classes,
        summary.confidence.classes,
        summary.uncertainty.classes,
        *(t.classes for t in summary.types),
    ):
        assert round(sum(areas(part)) * 10) == round(summary.area_m2 * 10)


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ([2500, 2500, 0, 2500, 2500], [25.0, 25.0, 0.0, 25.0, 25.0]),
        # 따로 반올림하면 99.9가 된다. 모자란 0.1은 소수 부분이 같으면 앞쪽에 간다
        ([1, 1, 1, 0, 0], [33.4, 33.3, 33.3, 0.0, 0.0]),
        # 0보다 큰 면적이 0.0%로 보일 수 있고, 면적이 0인 등급은 올리지 않는다
        ([0, 1, 100_000, 0, 0], [0.0, 0.0, 100.0, 0.0, 0.0]),
    ],
)
def test_class_percents_add_up_to_one_hundred(parts: list[float], expected: list[float]) -> None:
    assert class_percents(parts, sum(parts)) == expected


def test_class_percents_without_any_area_are_all_zero() -> None:
    assert class_percents([0.0, 0.0, 0.0, 0.0, 0.0], 0.0) == [0.0] * 5


def test_a_zone_smaller_than_one_cell_is_summarised_from_that_cell() -> None:
    context = four_cells(c11={"risk_score": 42.5})

    summary = inside_summary(context, overlap(context, box(E + 110, N + 110, E + 130, N + 130)))

    assert summary.area_m2 == 400.0
    assert (summary.risk.mean, summary.risk.max) == (42.5, 42.5)


def test_surroundings_have_the_same_shape_as_inside_plus_the_buffer_distance() -> None:
    context = four_cells(c00={"risk_score": 90})

    summary = surroundings_summary(context, overlap(context, CENTRE), buffer_m=300)

    assert summary.buffer_m == 300
    assert summary.area_m2 == 10000.0
    assert summary.risk is not None
    assert summary.risk.mean == 60.0
    assert summary.environment is not None
    assert summary.types is not None
    assert summary.confidence is not None
    assert summary.uncertainty is not None


def test_surroundings_without_any_analysed_land_have_no_metrics() -> None:
    context = make_context([cell(0, 0)], excluded=[water(1, 0)])
    nothing = overlap(context, box(E + 1000, N + 1000, E + 1100, N + 1100))

    summary = surroundings_summary(context, nothing, buffer_m=500)

    assert summary.area_m2 == 0.0
    assert summary.risk is None
    assert summary.environment is None
    assert summary.types is None
    assert summary.confidence is None
    assert summary.uncertainty is None


def test_terrain_has_three_items_in_order_weighted_by_area() -> None:
    context = four_cells(
        c00={"elevation_m": 40, "slope_deg": 2, "dist_water_m": 100},
        c10={"elevation_m": 80, "slope_deg": 6, "dist_water_m": 300},
    )

    items = terrain_summaries(context, overlap(context, box(E, N, E + 150, N + 100)))

    assert [item.key for item in items] == ["elevation_m", "slope_deg", "dist_water_m"]
    assert [item.name for item in items] == ["표고", "경사", "가장 가까운 하천까지 거리"]
    assert [item.unit for item in items] == ["m", "°", "m"]
    elevation, slope, water_distance = items
    assert (elevation.mean, elevation.min, elevation.max) == (53.3, 40.0, 80.0)
    assert (slope.mean, slope.min, slope.max) == (3.3, 2.0, 6.0)
    assert (water_distance.mean, water_distance.min, water_distance.max) == (166.7, 100.0, 300.0)


def test_terrain_means_stay_between_the_minimum_and_maximum() -> None:
    value = float(np.float32(44.05))
    context = make_context(
        [cell(col, row, elevation_m=value) for row in range(3) for col in range(3)]
    )
    triangle = Polygon([(E + 13, N + 7), (E + 271, N + 33), (E + 99, N + 249), (E + 13, N + 7)])

    elevation = terrain_summaries(context, overlap(context, triangle))[0]

    assert elevation.min == elevation.mean == elevation.max
