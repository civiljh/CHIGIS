"""개발 조건에 따른 영향(ADR-0006): 굴착 예상 면적·부피와 '높음' 이상 구간과의 겹침 범위."""

from typing import Any

import pytest

from chigis.zone.impact import ImpactResult, assess_impact
from chigis.zone.models import DevelopmentConditions

LAND, HIGH = 10_000.0, 4_000.0  # '높음' 미만 육지 6,000㎡


def impact(*, land: float = LAND, high: float = HIGH, **conditions: Any) -> ImpactResult:
    values = DevelopmentConditions.model_validate({"development_type": "housing", **conditions})
    return assess_impact(values, land_m2=land, high_risk_m2=high)


def numbers(result: ImpactResult) -> tuple[float, float, float, bool | None]:
    summary = result.summary
    overlap = summary.excavation_in_high_risk_m2
    return (summary.excavation_area_m2, overlap.min, overlap.max, summary.avoidable_by_layout)


def test_without_areas_the_whole_analysed_land_is_assumed_to_be_excavated() -> None:
    result = impact()

    assert result.summary.excavation_area_assumed is True
    assert numbers(result) == (10_000.0, 4_000.0, 4_000.0, False)
    assert result.excess is None


@pytest.mark.parametrize("field", ["building_area_m2", "infrastructure_area_m2"])
def test_one_given_area_is_enough_to_stop_assuming(field: str) -> None:
    result = impact(**{field: 3_000})

    assert result.summary.excavation_area_assumed is False
    assert result.summary.excavation_area_m2 == 3_000.0


def test_a_layout_that_can_stay_below_the_high_area_is_avoidable() -> None:
    result = impact(building_area_m2=3_000, infrastructure_area_m2=2_000)

    assert result.summary.excavation_area_m2 == 5_000.0
    assert numbers(result) == (5_000.0, 0.0, 4_000.0, True)
    assert result.summary.excavation_area_assumed is False
    assert result.excess is None


def test_a_layout_larger_than_the_low_area_cannot_avoid_the_high_area() -> None:
    result = impact(building_area_m2=8_000)

    assert numbers(result) == (8_000.0, 2_000.0, 4_000.0, False)


def test_an_excavation_of_exactly_the_low_area_is_still_avoidable() -> None:
    assert numbers(impact(building_area_m2=6_000)) == (6_000.0, 0.0, 4_000.0, True)


def test_zero_is_an_input_not_a_missing_value() -> None:
    result = impact(building_area_m2=0, infrastructure_area_m2=0)

    assert result.summary.excavation_area_assumed is False
    assert numbers(result) == (0.0, 0.0, 0.0, True)


def test_areas_larger_than_the_analysed_land_are_reduced_to_it_and_reported() -> None:
    result = impact(building_area_m2=9_000, infrastructure_area_m2=3_000)

    assert result.summary.excavation_area_m2 == 10_000.0
    assert numbers(result) == (10_000.0, 4_000.0, 4_000.0, False)
    assert result.excess == (12_000.0, 10_000.0)


@pytest.mark.parametrize(
    ("requested", "exceeds"),
    [(10_000.0, False), (10_000.04, False), (10_000.1, True), (9_999.0, False)],
)
def test_the_excess_ignores_rounding_noise(requested: float, exceeds: bool) -> None:
    result = impact(building_area_m2=requested)

    assert (result.excess is not None) is exceeds


def test_without_any_high_area_the_range_is_zero_and_avoidability_is_unknown() -> None:
    result = impact(high=0.0, building_area_m2=5_000)

    assert result.summary.high_risk_area_m2 == 0.0
    assert numbers(result) == (5_000.0, 0.0, 0.0, None)


def test_a_high_area_that_would_be_shown_as_zero_does_not_count() -> None:
    assert impact(high=0.04, building_area_m2=5_000).summary.avoidable_by_layout is None


@pytest.mark.parametrize(
    ("depth", "volume"), [(8, 40_000.0), (0, 0.0), (0.5, 2_500.0), (None, None)]
)
def test_the_volume_is_computed_only_when_the_depth_is_given(
    depth: float | None, volume: float | None
) -> None:
    result = impact(building_area_m2=5_000, excavation_depth_m=depth)

    assert result.summary.excavation_volume_m3 == volume


def test_the_volume_uses_the_reduced_area() -> None:
    result = impact(building_area_m2=20_000, excavation_depth_m=2)

    assert result.summary.excavation_volume_m3 == 20_000.0


def test_numbers_are_rounded_to_one_decimal_only_at_the_end() -> None:
    result = impact(land=1_000.0, high=333.35, building_area_m2=999.99, excavation_depth_m=3)

    assert result.summary.excavation_area_m2 == 1_000.0
    assert result.summary.high_risk_area_m2 == 333.4
    assert result.summary.excavation_in_high_risk_m2.min == 333.3  # 999.99 - 666.65 = 333.34
    assert result.summary.excavation_in_high_risk_m2.max == 333.4
    assert result.summary.excavation_volume_m3 == 3_000.0  # 999.99 × 3 = 2,999.97


def test_the_conditions_are_echoed_back_unchanged() -> None:
    result = impact(building_area_m2=12_000, floors_above=15, floors_below=2)

    assert result.summary.conditions.floors_above == 15
    assert result.summary.conditions.floors_below == 2
    assert result.summary.conditions.building_area_m2 == 12_000
    assert result.summary.conditions.excavation_depth_m is None
