"""`ZoneContext`: 열·형식·좌표계가 맞지 않으면 추측하지 않고 만들 때 오류를 내는지 확인한다."""

from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, Polygon, box

from chigis.zone.context import CELL_COLUMNS, ZoneContext, ZoneDataError
from tests.zone.support import (
    ANALYSIS,
    BASE_E,
    BASE_N,
    cell,
    cells_frame,
    excluded_frame,
    flat_grid,
    heritage_frame,
    make_classes,
    make_context,
    site,
    water,
)

E, N = BASE_E, BASE_N
SQUARE = box(E, N, E + 200, N + 200)


def build(**overrides: Any) -> ZoneContext:
    arguments: dict[str, Any] = {
        "cells": cells_frame(flat_grid(3, 3)),
        "excluded": excluded_frame([water(3, 0)]),
        "heritage": heritage_frame([site("T1", SQUARE)]),
        "classes": make_classes(),
        "analysis": ANALYSIS,
        "limitations": ("시험용 한계",),
        "source_ids": ("test_source",),
    }
    arguments.update(overrides)
    return ZoneContext(**arguments)


def fails(match: str, **overrides: Any) -> None:
    with pytest.raises(ZoneDataError, match=match):
        build(**overrides)


def test_a_valid_context_keeps_the_values_it_was_given() -> None:
    context = make_context(flat_grid(3, 3), excluded=[water(3, 0)], source_ids=("a", "b"))

    assert context.analysis == ANALYSIS
    assert context.limitations == ("시험용 자료의 한계 문장이다.",)
    assert context.source_ids == ("a", "b")
    assert len(context.cells.cell_id) == 9
    assert len(context.water.boxes) == 1
    assert [c.label for c in context.classes["risk"]] == [
        "매우 낮음",
        "낮음",
        "보통",
        "높음",
        "매우 높음",
    ]


def test_the_grid_extent_is_given_in_longitude_and_latitude() -> None:
    context = build()

    west, south, east, north = context.study_bounds

    assert 129 < west < east < 130
    assert 35 < south < north < 36
    # 3 × 3 격자와 그 동쪽의 수면 격자: 동서 400m, 남북 300m
    assert (east - west) * 90_000 == pytest.approx(400, rel=0.1)
    assert (north - south) * 111_000 == pytest.approx(300, rel=0.1)


def test_the_arrays_are_read_only_copies_of_the_input() -> None:
    frame = cells_frame(flat_grid(3, 3))
    context = build(cells=frame)

    frame.loc[:, "risk_score"] = 1.0
    frame.loc[:, "cell_id"] = "x"

    assert set(context.cells.risk_score.tolist()) == {50.0}
    assert context.cells.cell_id[0].startswith("100m_E")
    with pytest.raises(ValueError, match="read-only"):
        context.cells.risk_score[0] = 0.0
    with pytest.raises(AttributeError):
        context.analysis = ANALYSIS  # type: ignore[misc]


def test_scores_are_kept_as_float32_like_the_stored_values() -> None:
    context = build()

    assert context.cells.risk_score.dtype == np.float32
    assert context.cells.score_by_type["tomb"].dtype == np.float32
    assert context.cells.risk_level.dtype == np.int8


@pytest.mark.parametrize("column", CELL_COLUMNS)
def test_a_missing_cell_column_is_an_error_that_names_it(column: str) -> None:
    frame = cells_frame(flat_grid(2, 2)).drop(columns=[column])

    fails(column, cells=frame)


@pytest.mark.parametrize("column", ["cell_id", "easting", "northing", "reason"])
def test_a_missing_excluded_column_is_an_error(column: str) -> None:
    fails(column, excluded=excluded_frame([water(5, 5)]).drop(columns=[column]))


@pytest.mark.parametrize(
    "column", ["heritage_code", "name", "designation_name", "zone_kind", "type", "era"]
)
def test_a_missing_heritage_column_is_an_error(column: str) -> None:
    frame = heritage_frame([site("T1", SQUARE)]).drop(columns=[column])

    fails(column, heritage=frame)


def test_extra_columns_are_ignored() -> None:
    frame = cells_frame(flat_grid(2, 2))
    frame["lon"] = 129.0

    build(cells=frame)


@pytest.mark.parametrize(
    "epsg",
    ["EPSG:4326", "EPSG:5186", "EPSG:3857"],
)
def test_heritage_in_another_coordinate_system_is_an_error(epsg: str) -> None:
    frame = heritage_frame([site("T1", SQUARE)]).set_crs(epsg, allow_override=True)

    fails("5179", heritage=frame)


def test_heritage_without_a_coordinate_system_is_an_error() -> None:
    plain = pd.DataFrame(heritage_frame([site("T1", SQUARE)]).drop(columns="geometry"))

    fails("좌표계", heritage=gpd.GeoDataFrame(plain, geometry=[SQUARE]))


def test_heritage_that_is_not_a_geodataframe_is_an_error() -> None:
    fails("GeoDataFrame", heritage=pd.DataFrame(heritage_frame([site("T1", SQUARE)])))


def test_no_heritage_at_all_is_valid() -> None:
    context = build(heritage=heritage_frame([]))

    assert len(context.heritage.code) == 0


def test_a_missing_type_or_era_becomes_none() -> None:
    frame = heritage_frame([site("T1", SQUARE), site("T2", SQUARE, heritage_type="tomb")])
    frame.loc[0, "era"] = np.nan

    context = build(heritage=frame)

    assert list(context.heritage.type) == [None, "tomb"]
    assert list(context.heritage.era) == [None, None]


@pytest.mark.parametrize(
    ("row", "match"),
    [
        (site("T1", SQUARE, zone_kind="buffer"), "zone_kind"),
        (site("T1", SQUARE, heritage_type="temple"), "type"),
        (site("T1", LineString([(E, N), (E + 1, N + 1)])), "면"),
        (site("T1", Polygon([(E, N), (E + 9, N + 9), (E + 9, N), (E, N + 9), (E, N)])), "올바르지"),
        (site("T1", Polygon()), "비어"),
    ],
)
def test_bad_heritage_rows_are_errors(row: dict[str, Any], match: str) -> None:
    fails(match, heritage=heritage_frame([row]))


@pytest.mark.parametrize("column", ["heritage_code", "name", "designation_name"])
def test_a_blank_heritage_attribute_is_an_error(column: str) -> None:
    frame = heritage_frame([site("T1", SQUARE)])
    frame.loc[0, column] = None

    fails(column, heritage=frame)


@pytest.mark.parametrize(
    "column", ["elevation_m", "slope_deg", "dist_water_m", "risk_score", "data_confidence"]
)
def test_a_nan_in_a_value_column_is_an_error(column: str) -> None:
    frame = cells_frame(flat_grid(2, 2))
    frame.loc[1, column] = np.nan

    fails(column, cells=frame)


@pytest.mark.parametrize(("column", "value"), [("risk_score", 100.5), ("environment_score", -1.0)])
def test_a_score_outside_0_to_100_is_an_error(column: str, value: float) -> None:
    fails(column, cells=cells_frame([cell(0, 0, **{column: value, "risk_level": 1})]))


@pytest.mark.parametrize(
    "column", ["risk_level", "confidence_level", "uncertainty_level", "environment_level"]
)
@pytest.mark.parametrize("value", [0, 6])
def test_a_level_outside_1_to_5_is_an_error(column: str, value: int) -> None:
    frame = cells_frame([cell(0, 0)])
    frame[column] = np.int8(value)

    fails(column, cells=frame)


def test_a_duplicated_cell_is_an_error() -> None:
    fails("중복", cells=cells_frame([cell(0, 0), cell(0, 0)]))


def test_a_cell_that_is_both_analysed_and_excluded_is_an_error() -> None:
    fails("중복", excluded=excluded_frame([water(1, 1)]))


def test_a_cell_id_that_does_not_match_its_corner_is_an_error() -> None:
    frame = cells_frame(flat_grid(2, 2))
    frame.loc[0, "cell_id"] = "100m_E999900_N999900"

    fails("cell_id", cells=frame)


def test_corners_that_are_not_multiples_of_100_are_an_error() -> None:
    frame = cells_frame(flat_grid(2, 2))
    frame.loc[0, "easting"] = BASE_E + 50

    fails("100", cells=frame)


def test_an_empty_grid_is_an_error() -> None:
    fails("격자", cells=cells_frame(flat_grid(1, 1)).iloc[0:0])


def test_an_exclusion_reason_other_than_water_is_an_error() -> None:
    fails("reason", excluded=excluded_frame([water(5, 5, reason="built")]))


def test_classes_must_have_the_three_metrics_with_five_levels_each() -> None:
    missing = make_classes()
    del missing["uncertainty"]
    short = make_classes()
    short["risk"] = short["risk"][:4]
    shuffled = make_classes()
    shuffled["confidence"] = shuffled["confidence"][::-1]

    fails("uncertainty", classes=missing)
    fails("risk", classes=short)
    fails("confidence", classes=shuffled)


def test_class_bounds_must_be_contiguous() -> None:
    classes = make_classes()
    classes["risk"][1] = classes["risk"][1].model_copy(update={"min": 40.0})

    fails("risk", classes=classes)


@pytest.mark.parametrize(
    "overrides",
    [
        {"analysis": {"analysis_id": "R1"}},
        {"limitations": "한 문장"},
        {"source_ids": [1]},
    ],
)
def test_other_arguments_of_the_wrong_kind_are_errors(overrides: dict[str, Any]) -> None:
    with pytest.raises(ZoneDataError):
        build(**overrides)


def test_a_text_column_that_is_not_text_is_an_error() -> None:
    frame = excluded_frame([water(5, 5)])
    frame["cell_id"] = [5]

    fails("cell_id", excluded=frame)
