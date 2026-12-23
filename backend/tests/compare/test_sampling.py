"""학습 자료: 입력 변환, 배경에서 빼는 격자, 유산·배경 표본."""

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.compare.errors import CompareError
from chigis.compare.params import BoostSettings, ForestSettings
from chigis.compare.sampling import (
    HeritageCells,
    Land,
    background_rows,
    boost_training,
    forest_training,
    land_of,
)

FEATURES = ("elevation_m", "slope_deg", "relief_500m", "dist_water_m")


def features(count: int) -> dict[str, NDArray[np.float32]]:
    return {
        name: np.arange(count, dtype=np.float32) + number for number, name in enumerate(FEATURES)
    }


def grid(columns: int, rows: int) -> Land:
    """원점에서 시작하는 100m 격자(행 번호 = 남쪽부터 columns개씩)."""
    easting = np.tile(np.arange(columns) * 100, rows)
    northing = np.repeat(np.arange(rows) * 100, columns)
    return land_of(easting, northing, features(columns * rows))


def test_inputs_are_raw_values_with_log1p_river_distance() -> None:
    easting = np.array([1_000, 2_000])
    northing = np.array([3_000, 4_000])
    values = features(2)

    land = land_of(easting, northing, values)

    assert land.center_x.tolist() == [1_050.0, 2_050.0]
    assert land.center_y.tolist() == [3_050.0, 4_050.0]
    for column, name in enumerate(FEATURES[:3]):
        assert land.inputs[:, column].tolist() == values[name].tolist()
    assert np.allclose(land.inputs[:, 3], np.log1p(values["dist_water_m"].astype(np.float64)))


@pytest.mark.parametrize("name", FEATURES)
def test_missing_or_empty_feature_is_an_error(name: str) -> None:
    values = features(3)
    missing = {key: value for key, value in values.items() if key != name}
    with pytest.raises(CompareError, match=name):
        land_of(np.zeros(3, dtype=np.int64), np.zeros(3, dtype=np.int64), missing)
    values[name] = values[name].copy()
    values[name][1] = np.nan
    with pytest.raises(CompareError, match=name):
        land_of(np.zeros(3, dtype=np.int64), np.zeros(3, dtype=np.int64), values)


def test_the_held_block_is_never_background() -> None:
    land = grid(120, 60)  # 블록 (0,0), (1,0), (2,0)과 (0,1) ...
    held_x, held_y = np.array([2_550.0]), np.array([2_550.0])  # 블록 (0, 0)

    rows = background_rows(land, held_x, held_y, buffer_m=0)

    inside = (land.center_x < 5_000) & (land.center_y < 5_000)
    assert set(rows.tolist()) == set(np.flatnonzero(~inside).tolist())


def test_the_buffer_is_measured_from_the_representative_point_inclusive() -> None:
    land = grid(120, 60)
    held_x, held_y = np.array([4_950.0]), np.array([2_550.0])  # 블록 (0, 0)의 동쪽 끝

    rows = set(background_rows(land, held_x, held_y, buffer_m=1_000).tolist())

    at = {
        (int(x), int(y)): row
        for row, (x, y) in enumerate(zip(land.center_x, land.center_y, strict=True))
    }
    assert at[5_950, 2_550] not in rows  # 정확히 1000m: 뺀다
    assert at[6_050, 2_550] in rows  # 1100m
    assert at[5_550, 3_550] in rows  # 빗변 약 1166m
    assert at[5_550, 3_250] not in rows  # 빗변 약 922m


def test_every_site_of_the_held_block_has_its_own_buffer() -> None:
    land = grid(120, 60)
    held_x = np.array([4_950.0, 4_950.0])
    held_y = np.array([550.0, 4_550.0])

    rows = set(background_rows(land, held_x, held_y, buffer_m=500).tolist())

    near = np.zeros(land.cell_count, dtype=bool)
    for x, y in zip(held_x, held_y, strict=True):
        near |= np.hypot(land.center_x - x, land.center_y - y) <= 500
    inside = (land.center_x < 5_000) & (land.center_y < 5_000)
    assert rows == set(np.flatnonzero(~(near | inside)).tolist())


def heritage(rows: int = 6) -> HeritageCells:
    weights = np.arange(rows, dtype=np.float64)  # 첫 격자의 가중치는 0
    return HeritageCells(np.arange(100, 100 + rows), weights, site_count=3)


def test_forest_training_draws_the_set_numbers_with_replacement() -> None:
    eligible = np.arange(10, 30)
    settings = ForestSettings(heritage_samples=500, background_samples=400)

    training = forest_training(heritage(), eligible, settings, np.random.default_rng(0))

    assert int(training.is_heritage.sum()) == 500
    assert training.background.size == 400
    assert set(training.background.tolist()) <= set(eligible.tolist())
    drawn = training.rows[training.is_heritage]
    assert set(drawn.tolist()) == {101, 102, 103, 104, 105}  # 가중치 0인 격자는 뽑지 않는다
    counts = np.bincount(drawn - 100, minlength=6)
    assert counts[5] > counts[1]  # 가중치에 비례
    assert training.weight is None


def test_boost_training_keeps_every_heritage_cell_and_balances_the_weights() -> None:
    eligible = np.arange(10, 30)
    settings = BoostSettings(background_samples=12)

    training = boost_training(heritage(), eligible, settings, np.random.default_rng(0))

    assert training.rows[training.is_heritage].tolist() == [100, 101, 102, 103, 104, 105]
    assert training.background.size == 12
    assert len(set(training.background.tolist())) == 12  # 복원 없이
    assert training.weight is not None
    assert training.weight[training.is_heritage].sum() == pytest.approx(12)
    assert training.weight[~training.is_heritage].tolist() == [1.0] * 12


def test_boost_training_uses_every_eligible_cell_when_there_are_too_few() -> None:
    eligible = np.arange(10, 15)

    training = boost_training(heritage(), eligible, BoostSettings(), np.random.default_rng(0))

    assert sorted(training.background.tolist()) == eligible.tolist()
    assert training.weight is not None
    assert training.weight[training.is_heritage].sum() == pytest.approx(5)


def test_no_background_cell_is_an_error() -> None:
    with pytest.raises(CompareError, match="배경"):
        boost_training(
            heritage(), np.empty(0, dtype=np.int64), BoostSettings(), np.random.default_rng(0)
        )
