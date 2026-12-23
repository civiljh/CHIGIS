"""`warnings` 다섯 가지(docs/API.md 6장)가 나오는 경우와 나오지 않는 경우, 순서를 확인한다."""

from typing import Any

import pytest

from chigis.zone import texts
from chigis.zone.models import ZoneWarning
from chigis.zone.notices import build_warnings
from tests.zone.support import assert_no_assertions


def warnings(**overrides: Any) -> list[ZoneWarning]:
    values: dict[str, Any] = {
        "zone_area_m2": 50_000.0,
        "water_m2": 0.0,
        "outside_m2": 0.0,
        "excess": None,
        "nearest_distance_m": 100.0,
    }
    values.update(overrides)
    # 따로 정하지 않으면 분석한 육지는 구역에서 수면과 경계 밖을 뺀 나머지다.
    values.setdefault(
        "analyzed_m2", values["zone_area_m2"] - values["water_m2"] - values["outside_m2"]
    )
    return build_warnings(**values)


def codes(**overrides: Any) -> list[str]:
    return [warning.code for warning in warnings(**overrides)]


def test_an_ordinary_zone_has_no_warnings() -> None:
    assert warnings() == []


@pytest.mark.parametrize(
    ("area", "expected"),
    [
        (100.0, True),
        (9_999.0, True),
        (9_999.9, True),
        (9_999.99, False),  # 표시값 10,000.0㎡
        (10_000.0, False),
        (10_001.0, False),
    ],
)
def test_a_zone_smaller_than_one_cell_is_warned_about(area: float, expected: bool) -> None:
    assert (codes(zone_area_m2=area) == ["zone_smaller_than_cell"]) is expected


@pytest.mark.parametrize(
    ("field", "code"),
    [("water_m2", "zone_partly_water"), ("outside_m2", "zone_partly_outside")],
)
@pytest.mark.parametrize(
    ("area", "expected"), [(0.0, False), (0.5, False), (1.0, False), (1.01, True), (900.0, True)]
)
def test_water_and_outside_are_warned_about_above_one_square_metre(
    field: str, code: str, area: float, expected: bool
) -> None:
    assert (codes(**{field: area}) == [code]) is expected


def test_the_outside_warning_gives_the_share_of_the_zone() -> None:
    (warning,) = warnings(outside_m2=12_500.0)

    assert warning.message == texts.warning_partly_outside(12_500.0, percent=25.0)
    assert "12,500㎡(25.0%)" in warning.message


def test_the_outside_share_is_computed_from_the_shown_areas() -> None:
    # 구역 10,000.0㎡, 분석한 땅 2,190.0㎡(2,190.04), 수면 100.0㎡ → 1000 - 229 = 77.1%
    (_, warning) = warnings(
        zone_area_m2=10_000.04, analyzed_m2=2_190.04, water_m2=99.96, outside_m2=7_710.04
    )

    assert "(77.1%)" in warning.message


def test_a_zone_with_almost_no_analysed_land_is_never_said_to_be_wholly_outside() -> None:
    (warning,) = warnings(zone_area_m2=10_000.0, analyzed_m2=3.0, outside_m2=9_997.0)

    assert "(99.9% 초과)" in warning.message
    assert "100.0%" not in warning.message


def test_the_water_warning_gives_the_area() -> None:
    (warning,) = warnings(water_m2=1_340.5)

    assert warning.message == texts.warning_partly_water(1_340.5)


def test_a_reduced_excavation_is_warned_about() -> None:
    (warning,) = warnings(excess=(60_000.0, 50_000.0))

    assert warning.code == "excavation_exceeds_zone"
    assert warning.message == texts.warning_excavation_exceeds(
        requested_m2=60_000.0, land_m2=50_000.0
    )


@pytest.mark.parametrize(
    ("distance", "expected"),
    [(0.0, False), (2_999.0, False), (3_000.0, False), (3_000.001, True), (3_001.0, True)],
)
def test_far_from_known_sites_starts_above_3000_metres(distance: float, expected: bool) -> None:
    assert (codes(nearest_distance_m=distance) == ["far_from_known_sites"]) is expected


def test_without_any_heritage_the_zone_is_far_from_known_sites() -> None:
    (warning,) = warnings(nearest_distance_m=None)

    assert warning.code == "far_from_known_sites"
    assert warning.message == texts.FAR_FROM_KNOWN_SITES_MESSAGE


def test_the_warnings_come_in_the_order_of_the_api_doc() -> None:
    result = warnings(
        zone_area_m2=500.0,
        water_m2=100.0,
        outside_m2=100.0,
        excess=(900.0, 300.0),
        nearest_distance_m=5_000.0,
    )

    assert [warning.code for warning in result] == [
        "zone_smaller_than_cell",
        "zone_partly_water",
        "zone_partly_outside",
        "excavation_exceeds_zone",
        "far_from_known_sites",
    ]
    for warning in result:
        assert_no_assertions(warning.message)
