"""`analyze_zone` 전체 흐름을 인공 격자로 확인한다.

요청을 거치는 시험은 구역의 변을 격자선에 맞추지 않는다(경위도를 왕복하며 생기는 아주 작은
겹침이 이웃 칸에 섞이지 않게). 경계값이 정확해야 하는 시험은 EPSG:5179 도형으로 `analyze_shape`를
직접 부른다.
"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from shapely.geometry import Polygon, box

from chigis.errors import AppError
from chigis.zone.analyze import analyze_shape, analyze_zone
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import ZoneShape
from chigis.zone.models import DevelopmentConditions, ZoneAnalysis, ZoneRequest
from tests.zone.support import (
    ANALYSIS,
    BASE_E,
    BASE_N,
    cell,
    flat_grid,
    make_context,
    polygon_geometry,
    rectangle,
    site,
    water,
)

E, N = BASE_E, BASE_N
NOW = datetime(2026, 12, 26, 3, 0, tzinfo=UTC)


def rect(west: float, south: float, east: float, north: float) -> list[tuple[float, float]]:
    """격자 원점에서 잰 직사각형 고리(m)."""
    return rectangle(E + west, N + south, E + east, N + north)


def request(
    *rings: Sequence[tuple[float, float]],
    buffer_m: int = 500,
    name: str = "검토 구역 1",
    **conditions: Any,
) -> ZoneRequest:
    values = {"development_type": "housing", **conditions}
    return ZoneRequest(
        name=name,
        geometry=polygon_geometry(*rings),
        buffer_m=buffer_m,
        conditions=DevelopmentConditions.model_validate(values),
    )


def analyze(
    context: ZoneContext, *rings: Sequence[tuple[float, float]], **kwargs: Any
) -> ZoneAnalysis:
    return analyze_zone(request(*rings, **kwargs), context, NOW)


def analyze_exact(
    context: ZoneContext, polygon: Polygon, *, buffer_m: int = 500, **conditions: Any
) -> ZoneAnalysis:
    shape = ZoneShape(
        polygon=polygon,
        area_m2=float(polygon.area),
        perimeter_m=float(polygon.length),
        center=(129.2, 35.8),
        bounds=(129.19, 35.79, 129.21, 35.81),
    )
    values = {"development_type": "housing", **conditions}
    return analyze_shape(
        shape,
        name="시험 구역",
        buffer_m=buffer_m,
        conditions=DevelopmentConditions.model_validate(values),
        context=context,
        now=NOW,
    )


def warning_codes(result: ZoneAnalysis) -> list[str]:
    return [warning.code for warning in result.warnings]


def check(result: ZoneAnalysis, key: str) -> Any:
    return next(item for item in result.checks if item.key == key)


def total(classes: list[Any]) -> float:
    return float(round(sum(item.area_m2 for item in classes), 1))


# --- 기본 흐름 --------------------------------------------------------------------------------


def test_a_square_over_four_cells_gives_the_area_weighted_result() -> None:
    cells = flat_grid(10, 10)
    cells[0] = cell(0, 0, risk_score=90)
    cells[1] = cell(1, 0, risk_score=50)
    cells[10] = cell(0, 1, risk_score=96)
    cells[11] = cell(1, 1, risk_score=10)
    context = make_context(cells)

    result = analyze(context, rect(50, 50, 150, 150))

    zone = result.zone
    assert zone.name == "검토 구역 1"
    assert zone.area_m2 == pytest.approx(10_000, abs=0.2)
    assert zone.analyzed_area_m2 == pytest.approx(10_000, abs=0.2)
    assert (zone.excluded_area_m2, zone.outside_area_m2, zone.cell_count) == (0.0, 0.0, 4)
    assert zone.perimeter_m == pytest.approx(400, abs=0.2)
    assert result.inside.risk.mean == pytest.approx(61.5, abs=0.1)
    assert result.inside.risk.max == 96.0
    assert result.inside.risk.max_cell_id == f"100m_E{E}_N{N + 100}"
    assert [item.area_m2 for item in result.inside.risk.classes] == pytest.approx(
        [2500, 2500, 0, 2500, 2500], abs=0.2
    )
    assert total(result.inside.risk.classes) == result.inside.area_m2
    assert result.inside.area_m2 == zone.analyzed_area_m2


def test_the_surroundings_are_the_band_outside_the_zone() -> None:
    context = make_context(flat_grid(20, 20))

    result = analyze(context, rect(950, 950, 1050, 1050), buffer_m=100)

    around = result.surroundings
    assert around.buffer_m == 100
    # 100m 사각형의 100m 띠 = 변 4개 × 10,000 + 원 하나(100m 반지름). 원은 다각형 근사다.
    assert around.area_m2 == pytest.approx(40_000 + 3.14159 * 10_000, rel=0.01)
    assert around.risk is not None
    assert total(around.risk.classes) == around.area_m2
    assert result.inside.area_m2 == pytest.approx(10_000, abs=0.2)


def test_a_zone_with_a_hole_is_analysed_without_the_hole() -> None:
    context = make_context(flat_grid(10, 10))

    result = analyze(context, rect(50, 50, 350, 350), rect(150, 150, 250, 250))

    assert result.zone.area_m2 == pytest.approx(90_000 - 10_000, abs=0.5)
    assert result.zone.analyzed_area_m2 == pytest.approx(80_000, abs=0.5)
    assert result.zone.perimeter_m == pytest.approx(1600, abs=0.2)
    assert result.zone.cell_count == 16  # 구멍에 걸친 네 칸도 일부는 구역 안이다
    # 구멍 안(10,000㎡)도 구역 바깥이므로 주변에 들어간다
    assert result.surroundings.area_m2 > 10_000


def test_a_zone_smaller_than_one_cell_is_warned_about() -> None:
    context = make_context(flat_grid(3, 3))

    result = analyze(context, rect(110, 110, 140, 130))

    assert result.zone.area_m2 == pytest.approx(600, abs=0.1)
    assert result.zone.cell_count == 1
    assert "zone_smaller_than_cell" in warning_codes(result)


# --- 수면과 경계 밖 --------------------------------------------------------------------------


def test_part_of_a_zone_outside_the_analysed_grid_is_reported_as_outside() -> None:
    context = make_context(flat_grid(2, 2))  # 0–200m

    result = analyze(context, rect(150, 50, 250, 150))

    assert result.zone.area_m2 == pytest.approx(10_000, abs=0.2)
    assert result.zone.analyzed_area_m2 == pytest.approx(5_000, abs=0.2)
    assert result.zone.excluded_area_m2 == 0.0
    assert result.zone.outside_area_m2 == pytest.approx(5_000, abs=0.2)
    assert "zone_partly_outside" in warning_codes(result)
    assert "zone_partly_water" not in warning_codes(result)


def test_part_of_a_zone_on_water_is_excluded_and_reported() -> None:
    cells = [item for item in flat_grid(3, 3) if item["easting"] < E + 200]
    context = make_context(cells, excluded=[water(2, row) for row in range(3)])

    result = analyze(context, rect(150, 50, 250, 150))

    assert result.zone.analyzed_area_m2 == pytest.approx(5_000, abs=0.2)
    assert result.zone.excluded_area_m2 == pytest.approx(5_000, abs=0.2)
    assert result.zone.outside_area_m2 == 0.0
    assert result.zone.cell_count == 2
    assert "zone_partly_water" in warning_codes(result)
    assert "zone_partly_outside" not in warning_codes(result)
    assert result.surroundings.area_m2 > 0


def test_the_three_parts_add_up_to_the_zone_area_within_one_square_metre() -> None:
    cells = [item for item in flat_grid(3, 3) if item["easting"] < E + 200]
    context = make_context(cells, excluded=[water(2, row) for row in range(3)])

    result = analyze(context, rect(137, 41, 353, 388))

    zone = result.zone
    parts = zone.analyzed_area_m2 + zone.excluded_area_m2 + zone.outside_area_m2
    assert parts == pytest.approx(zone.area_m2, abs=1.0)
    assert set(warning_codes(result)) >= {"zone_partly_water", "zone_partly_outside"}


def test_a_zone_that_is_all_water_cannot_be_analysed() -> None:
    context = make_context(flat_grid(2, 2), excluded=[water(3, 0), water(4, 0)])

    with pytest.raises(AppError) as caught:
        analyze(context, rect(310, 10, 490, 90))

    assert (caught.value.code, caught.value.status_code) == ("zone_not_analyzable", 422)


def test_water_and_outside_without_any_land_is_still_not_analyzable() -> None:
    context = make_context(flat_grid(2, 2), excluded=[water(3, 0)])

    with pytest.raises(AppError) as caught:
        analyze(context, rect(310, 10, 390, 290))

    assert caught.value.code == "zone_not_analyzable"


@pytest.mark.parametrize("corner", [(5_000, 5_000), (-50_000, -20_000)])
def test_a_zone_that_misses_the_grid_is_outside_the_study_area(corner: tuple[int, int]) -> None:
    context = make_context(flat_grid(3, 3), excluded=[water(3, 0)])
    west, south = corner

    with pytest.raises(AppError) as caught:
        analyze(context, rect(west, south, west + 100, south + 100))

    assert caught.value.code == "zone_outside_study_area"


def test_geometry_errors_are_passed_on_unchanged() -> None:
    context = make_context()
    bowtie = [(E, N), (E + 100, N + 100), (E + 100, N), (E, N + 100), (E, N)]

    with pytest.raises(AppError) as caught:
        analyze(context, bowtie)

    assert caught.value.code == "zone_invalid_geometry"


# --- 시각, 결정성, 로그, 그대로 싣는 값 -------------------------------------------------------


def test_the_time_of_analysis_is_the_given_one_in_utc() -> None:
    context = make_context()
    seoul = timezone(timedelta(hours=9))

    result = analyze_zone(request(rect(50, 50, 150, 150)), context, NOW.astimezone(seoul))

    assert result.analyzed_at == NOW
    assert result.model_dump(mode="json")["analyzed_at"] == "2026-12-26T03:00:00Z"


def test_a_time_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="시간대"):
        analyze_zone(request(rect(50, 50, 150, 150)), make_context(), datetime(2026, 12, 26, 3, 0))


def test_the_same_input_gives_the_same_result() -> None:
    cells = flat_grid(10, 10)
    cells[0] = cell(0, 0, risk_score=70)
    context = make_context(cells, heritage=[site("T1", box(E + 300, N, E + 400, N + 100))])
    zone_request = request(rect(13, 7, 271, 249), building_area_m2=5_000)

    first = analyze_zone(zone_request, context, NOW).model_dump_json()
    second = analyze_zone(zone_request, context, NOW).model_dump_json()

    assert first == second


def test_two_halves_of_a_zone_add_up_to_the_whole() -> None:
    cells = [item for item in flat_grid(10, 10) if item["easting"] < E + 800]
    for index, item in enumerate(cells):
        cells[index] = cell(
            (item["easting"] - E) // 100, (item["northing"] - N) // 100, risk_score=index % 100
        )
    context = make_context(cells, excluded=[water(8, row) for row in range(10)])

    whole = analyze_exact(context, box(E + 13, N + 7, E + 987, N + 351))
    left = analyze_exact(context, box(E + 13, N + 7, E + 437, N + 351))
    right = analyze_exact(context, box(E + 437, N + 7, E + 987, N + 351))

    for name in ("area_m2", "analyzed_area_m2", "excluded_area_m2", "outside_area_m2"):
        assert getattr(left.zone, name) + getattr(right.zone, name) == pytest.approx(
            getattr(whole.zone, name), abs=1.0
        ), name
    for level in range(5):
        halves = left.inside.risk.classes[level].area_m2 + right.inside.risk.classes[level].area_m2
        assert halves == pytest.approx(whole.inside.risk.classes[level].area_m2, abs=1.0)


def test_nothing_about_the_zone_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    context = make_context(heritage=[site("T1", box(E + 50, N + 50, E + 150, N + 150))])

    analyze(context, rect(50, 50, 150, 150), name="남의 이름이 든 구역")
    with pytest.raises(AppError):
        analyze(context, rect(50_000, 50_000, 50_100, 50_100), name="남의 이름이 든 구역")

    logged = [record for record in caplog.records if record.name.startswith("chigis")]
    assert logged == []
    assert "남의 이름" not in caplog.text


def test_the_analysis_limitations_and_sources_are_passed_on() -> None:
    context = make_context(limitations=("첫째 한계", "둘째 한계"), source_ids=("x", "y"))

    result = analyze(context, rect(50, 50, 150, 150))

    assert result.analysis == ANALYSIS
    assert result.limitations == ["첫째 한계", "둘째 한계"]
    assert result.source_ids == ["x", "y"]
    assert result.law_checked_on.isoformat() == "2026-12-20"


# --- 개발 조건에 따른 영향 --------------------------------------------------------------------


def high_and_water_context() -> ZoneContext:
    """(0,0) (1,0) 두 칸 가운데 (0,0)만 '높음', 그 동쪽 (2,0)은 수면."""
    return make_context(
        [cell(0, 0, risk_score=90), cell(1, 0, risk_score=10)], excluded=[water(2, 0)]
    )


def test_without_conditions_the_analysed_land_is_the_excavation_not_the_water() -> None:
    result = analyze_exact(high_and_water_context(), box(E, N, E + 300, N + 100))

    impact = result.impact
    assert impact.excavation_area_assumed is True
    assert impact.excavation_area_m2 == 20_000.0
    assert impact.high_risk_area_m2 == 10_000.0
    assert impact.excavation_volume_m3 is None
    assert (impact.excavation_in_high_risk_m2.min, impact.excavation_in_high_risk_m2.max) == (
        10_000.0,
        10_000.0,
    )
    assert impact.avoidable_by_layout is False


def test_water_is_not_land_that_could_take_the_excavation() -> None:
    result = analyze_exact(
        high_and_water_context(), box(E, N, E + 300, N + 100), building_area_m2=15_000
    )

    assert result.impact.excavation_in_high_risk_m2.min == 5_000.0  # 15,000 - 10,000
    assert result.impact.avoidable_by_layout is False


def test_an_input_larger_than_the_land_is_reduced_and_warned_about() -> None:
    result = analyze_exact(
        high_and_water_context(),
        box(E, N, E + 300, N + 100),
        building_area_m2=25_000,
        excavation_depth_m=2,
    )

    assert result.impact.excavation_area_m2 == 20_000.0
    assert result.impact.excavation_volume_m3 == 40_000.0
    assert "excavation_exceeds_zone" in warning_codes(result)
    message = next(w for w in result.warnings if w.code == "excavation_exceeds_zone").message
    assert "25,000㎡" in message
    assert "20,000㎡" in message


def test_without_high_areas_avoidability_is_null() -> None:
    result = analyze_exact(make_context(flat_grid(3, 3)), box(E, N, E + 100, N + 100))

    assert result.impact.avoidable_by_layout is None
    assert result.impact.excavation_in_high_risk_m2.max == 0.0


# --- 확인할 사항, 의견, 경고 ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("width", "height", "status"),
    [
        (200, 149.9997, "not_indicated"),  # 29,999.94㎡ → 29,999.9㎡로 보인다
        (200, 149.9999, "may_apply"),  # 29,999.98㎡ → 30,000.0㎡로 보인다
        (200, 150, "may_apply"),
        (200, 150.0001, "may_apply"),
    ],
)
def test_the_area_threshold_uses_the_drawn_area(width: float, height: float, status: str) -> None:
    result = analyze_exact(make_context(flat_grid(3, 3)), box(E, N, E + width, N + height))

    assert check(result, "area_threshold").status == status


def test_the_drawn_area_includes_water_and_outside_for_the_threshold() -> None:
    context = make_context([cell(0, 0)], excluded=[water(1, 0)])

    result = analyze_exact(context, box(E, N, E + 300, N + 100))  # 분석한 육지는 1만㎡

    assert check(result, "area_threshold").status == "may_apply"
    assert "30,000㎡" in check(result, "area_threshold").detail


@pytest.mark.parametrize(
    ("gap", "preservation"), [(499, "may_apply"), (500, "may_apply"), (501, "not_indicated")]
)
def test_the_500_metre_check_does_not_follow_the_requested_buffer(
    gap: float, preservation: str
) -> None:
    heritage = [site("T1", box(E + 100 + gap, N, E + 200 + gap, N + 100), designation="보물")]
    context = make_context(flat_grid(20, 3), heritage=heritage)

    result = analyze_exact(context, box(E, N, E + 100, N + 100), buffer_m=100)

    assert result.heritage.nearby == []
    assert result.heritage.nearest is not None
    assert check(result, "preservation_area").status == preservation


def test_a_ring_shaped_protection_area_is_measured_together_with_its_core() -> None:
    core = box(E - 100, N - 100, E + 300, N + 300)
    ring = box(E - 300, N - 300, E + 500, N + 500).difference(core)
    context = make_context(
        flat_grid(3, 3),
        heritage=[site("T1", core), site("T1", ring, zone_kind="protection")],
    )

    result = analyze_exact(context, box(E, N, E + 100, N + 100))

    assert check(result, "designated_overlap").status == "may_apply"
    assert result.heritage.nearest is not None
    assert (result.heritage.nearest.distance_m, result.heritage.nearest.zone) == (0.0, "designated")
    assert result.recommendation.key == "consult_first"


def test_touching_heritage_is_not_an_overlap_but_is_within_500_metres() -> None:
    context = make_context(heritage=[site("T1", box(E + 100, N, E + 200, N + 100))])

    result = analyze_exact(context, box(E, N, E + 100, N + 100))

    assert result.heritage.overlaps == []
    assert check(result, "designated_overlap").status == "not_indicated"
    assert check(result, "preservation_area").status == "may_apply"
    assert result.recommendation.key == "no_strong_signal"


@pytest.mark.parametrize(("gap", "warned"), [(2_999, False), (3_000, False), (3_001, True)])
def test_far_from_known_sites_uses_the_distance_to_the_nearest_area(
    gap: float, warned: bool
) -> None:
    heritage = [site("T1", box(E + 100 + gap, N, E + 200 + gap, N + 100))]
    context = make_context(flat_grid(3, 3), heritage=heritage)

    result = analyze_exact(context, box(E, N, E + 100, N + 100))

    assert ("far_from_known_sites" in warning_codes(result)) is warned


def test_without_any_heritage_nearest_is_null_and_the_warning_is_given() -> None:
    result = analyze_exact(make_context(flat_grid(3, 3)), box(E, N, E + 100, N + 100))

    assert result.heritage.nearest is None
    assert "far_from_known_sites" in warning_codes(result)
    assert result.model_dump(mode="json")["heritage"]["nearest"] is None


def test_the_recommendation_uses_the_share_of_the_analysed_land() -> None:
    # 구역은 4칸이지만 두 칸은 수면이다. '높음'이 분석한 육지의 50%다.
    context = make_context(
        [cell(0, 0, risk_score=90), cell(1, 0, risk_score=10)],
        excluded=[water(0, 1), water(1, 1)],
    )

    result = analyze_exact(context, box(E, N, E + 200, N + 200))

    assert result.recommendation.key == "onsite_review_first"
    assert "50.0%" in result.recommendation.notes[0]


def test_weak_data_adds_the_extra_sentence_without_counting_areas_twice() -> None:
    cells = [
        cell(0, 0, data_confidence=30, prediction_uncertainty=25),  # 둘 다 해당
        cell(1, 0, data_confidence=30),  # 신뢰도만
        cell(2, 0),
        cell(3, 0),
    ]
    result = analyze_exact(make_context(cells), box(E, N, E + 400, N + 100))

    # 두 조건에 드는 면적은 2칸(50%)이라 "절반을 넘음"이 아니다. 중복해서 세면 3칸이 된다.
    assert len(result.recommendation.notes) == 1

    cells[2] = cell(2, 0, prediction_uncertainty=35)
    result = analyze_exact(make_context(cells), box(E, N, E + 400, N + 100))
    assert len(result.recommendation.notes) == 2
    assert "75.0%" in result.recommendation.notes[1]
