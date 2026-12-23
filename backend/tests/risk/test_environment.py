"""환경 유사도: 구간 나누기, 면적 비율, 유산 비율, 구간 값(손계산)."""

import math
from itertools import combinations, permutations

import numpy as np
import pytest

from chigis.risk.environment import (
    FeatureTable,
    area_fractions,
    assign_bins,
    bin_values,
    cell_bins,
    environment_percentile,
    environment_raw,
    feature_tables,
    site_bin_shares,
)
from chigis.risk.errors import RiskInputError
from chigis.risk.params import ENVIRONMENT_FEATURES


def features(
    elevation: list[float], slope: list[float], relief: list[float], water: list[float]
) -> dict[str, np.ndarray]:
    return {
        "elevation_m": np.array(elevation, dtype=np.float32),
        "slope_deg": np.array(slope, dtype=np.float32),
        "relief_500m": np.array(relief, dtype=np.float32),
        "dist_water_m": np.array(water, dtype=np.float32),
    }


def test_boundary_values_belong_to_the_upper_bin() -> None:
    values = np.array([0.0, 49.9, 50.0, 50.1, 79.9, 80.0, 400.0, 900.0])
    edges = ENVIRONMENT_FEATURES[0].edges

    assert assign_bins(values, edges).tolist() == [0, 0, 1, 1, 1, 2, 6, 6]


def test_edges_are_the_ones_in_the_design_table() -> None:
    assert [f.name for f in ENVIRONMENT_FEATURES] == [
        "elevation_m",
        "slope_deg",
        "relief_500m",
        "dist_water_m",
    ]
    assert [f.edges for f in ENVIRONMENT_FEATURES] == [
        (50.0, 80.0, 120.0, 180.0, 250.0, 400.0),
        (3.0, 6.0, 10.0, 15.0, 20.0, 25.0),
        (5.0, 15.0, 30.0, 60.0, 100.0, 150.0),
        (100.0, 200.0, 400.0, 700.0, 1100.0, 1600.0),
    ]
    assert [f.bin_count for f in ENVIRONMENT_FEATURES] == [7, 7, 7, 7]


def test_cell_bins_have_one_column_per_feature() -> None:
    bins = cell_bins(features([10, 55], [3, 30], [5, 4], [99, 100]))

    # 칸 0: 표고 10→0, 경사 3→1, 높이 차 5→1, 하천 99→0
    # 칸 1: 표고 55→1, 경사 30→6, 높이 차 4→0, 하천 100→1
    assert bins.tolist() == [[0, 1, 1, 0], [1, 6, 0, 1]]


def test_missing_or_non_finite_features_stop_the_calculation() -> None:
    incomplete = features([1.0], [1.0], [1.0], [1.0])
    del incomplete["relief_500m"]
    with pytest.raises(RiskInputError, match="relief_500m"):
        cell_bins(incomplete)

    broken = features([1.0, np.nan], [1.0, 1.0], [1.0, 1.0], [1.0, 1.0])
    with pytest.raises(RiskInputError, match="elevation_m"):
        cell_bins(broken)


def test_area_fractions_are_shares_of_cells_per_bin() -> None:
    bins = cell_bins(features([10, 10, 10, 60], [1, 4, 4, 4], [0, 0, 0, 0], [50, 50, 500, 500]))

    elevation, slope, relief, water = area_fractions(bins)

    assert elevation.tolist() == [0.75, 0.25, 0, 0, 0, 0, 0]
    assert slope.tolist() == [0.25, 0.75, 0, 0, 0, 0, 0]
    assert relief.tolist() == [1.0, 0, 0, 0, 0, 0, 0]
    assert water.tolist() == [0.5, 0, 0, 0.5, 0, 0, 0]


def test_site_shares_split_the_weight_of_one_site_over_its_cells() -> None:
    # 칸 0, 1, 2의 표고 구간은 0, 1, 1 (나머지 피처는 모두 구간 0)
    bins = cell_bins(features([10, 60, 70], [0, 0, 0], [0, 0, 0], [0, 0, 0]))
    pointer = np.array([0, 2, 3], dtype=np.int64)  # 유산 0은 칸 두 개, 유산 1은 칸 하나
    rows = np.array([0, 1, 2], dtype=np.int64)
    fractions = np.array([0.25, 0.75, 1.0])

    elevation = site_bin_shares(bins, pointer, rows, fractions)[0]

    assert elevation.shape == (2, 7)
    assert elevation[0].tolist() == [0.25, 0.75, 0, 0, 0, 0, 0]
    assert elevation[1].tolist() == [0, 1.0, 0, 0, 0, 0, 0]
    assert elevation.sum(axis=1).tolist() == [1.0, 1.0]


def test_bin_value_formula_with_virtual_sample() -> None:
    area = np.array([0.25, 0.75, 0.0])
    weight = np.array([1.0, 0.0, 0.0])

    value = bin_values(weight, 1.0, area, alpha=5.0)

    # 구간 0: ((1 + 5×0.25) ÷ (1 + 5)) ÷ 0.25 = 0.375 ÷ 0.25 = 1.5
    # 구간 1: ((0 + 5×0.75) ÷ 6) ÷ 0.75 = 0.625 ÷ 0.75 = 5/6
    assert value[0] == pytest.approx(math.log(1.5))
    assert value[1] == pytest.approx(math.log(5 / 6))
    assert math.isnan(value[2])


def test_without_sites_every_bin_value_is_zero() -> None:
    value = bin_values(np.zeros(2), 0.0, np.array([0.4, 0.6]), alpha=5.0)

    assert value.tolist() == pytest.approx([0.0, 0.0])


def test_feature_tables_weight_the_site_shares_with_crowding_weights() -> None:
    bins = cell_bins(features([10, 60], [0, 0], [0, 0], [0, 0]))
    pointer = np.array([0, 1, 2], dtype=np.int64)
    shares = site_bin_shares(bins, pointer, np.array([0, 1]), np.array([1.0, 1.0]))
    weights = np.array([0.5, 1.0])

    table = feature_tables(weights, shares, area_fractions(bins), alpha=2.0)[0]

    assert table.site_weight.tolist() == [0.5, 1.0, 0, 0, 0, 0, 0]
    assert table.site_fraction[:2].tolist() == pytest.approx([1 / 3, 2 / 3])
    # ((0.5 + 2×0.5) ÷ (1.5 + 2)) ÷ 0.5 = (1.5 ÷ 3.5) ÷ 0.5 = 6/7
    assert table.value[0] == pytest.approx(math.log(6 / 7))
    # ((1.0 + 1.0) ÷ 3.5) ÷ 0.5 = 8/7
    assert table.value[1] == pytest.approx(math.log(8 / 7))


def test_environment_raw_is_the_mean_of_the_four_feature_values() -> None:
    # 유산은 칸 0에만 있다. 칸 0은 표고·하천이 낮은 구간, 칸 1은 둘 다 높은 구간.
    bins = cell_bins(features([10, 500], [0, 0], [0, 0], [50, 2000]))
    pointer = np.array([0, 1], dtype=np.int64)
    shares = site_bin_shares(bins, pointer, np.array([0]), np.array([1.0]))
    tables = feature_tables(np.ones(1), shares, area_fractions(bins), alpha=5.0)

    raw = environment_raw(bins, tables)

    present = math.log(((1 + 5 * 0.5) / 6) / 0.5)  # 면적 절반, 유산 전부
    absent = math.log(((5 * 0.5) / 6) / 0.5)  # 면적 절반, 유산 없음
    everywhere = math.log(((1 + 5) / 6) / 1.0)  # 면적 전부(경사·높이 차)
    assert raw[0] == pytest.approx((present + 2 * everywhere + present) / 4)
    assert raw[1] == pytest.approx((absent + 2 * everywhere + absent) / 4)
    assert environment_percentile(bins, tables).tolist() == [100.0, 50.0]


def test_mathematically_equal_cells_are_exact_ties() -> None:
    # 유산은 표고 구간 0에만 있다. 표고 구간 4(격자의 10%)와 5(30%)는 모두 유산이 없어
    # 구간 값이 수학적으로 같다(ln(α ÷ (Σn + α))). 반올림 오차로 순위가 갈리면 안 된다.
    elevation = [10.0] * 6 + [200.0] + [300.0] * 3
    zeros = [0.0] * 10
    bins = cell_bins(features(elevation, zeros, zeros, zeros))
    pointer = np.array([0, 1], dtype=np.int64)
    shares = site_bin_shares(bins, pointer, np.array([0]), np.array([1.0]))
    tables = feature_tables(np.ones(1), shares, area_fractions(bins), alpha=5.0)

    raw = environment_raw(bins, tables)

    assert np.unique(raw[6:]).size == 1
    assert np.unique(environment_percentile(bins, tables)[6:]).size == 1


def test_permuted_bin_values_give_the_same_average() -> None:
    # 두 격자가 같은 네 값을 다른 피처에서 가지면 평균도 비트까지 같아야 한다.
    table_values = np.array([0.1, 0.2, 0.3, 0.7, 1e-3, -2.5, 0.4])
    tables = [
        FeatureTable(feature, table_values, table_values, table_values, table_values)
        for feature in ENVIRONMENT_FEATURES
    ]
    orders = np.array(list(permutations(range(4))), dtype=np.int64)

    for combination in combinations(range(7), 4):
        bins = np.array(combination, dtype=np.int64)[orders]
        assert np.unique(environment_raw(bins, tables)).size == 1
