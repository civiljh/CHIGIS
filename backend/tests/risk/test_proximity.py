"""근접도: 거리표 모양 (유산 수, 격자 수), 지수 합(손계산), 가장 가까운 유산."""

import math

import numpy as np
import pytest
from shapely.geometry import box

from chigis.risk.errors import RiskComputationError
from chigis.risk.proximity import (
    CHUNK_CELLS,
    nearest_site,
    proximity_percentile,
    proximity_raw,
    site_distance_matrix,
)


def test_distance_matrix_has_one_row_per_site_and_is_zero_inside() -> None:
    squares = [box(0, 0, 100, 100), box(1000, 0, 1100, 100)]
    easting = np.array([50.0, 250.0, 1050.0])
    northing = np.array([50.0, 50.0, 50.0])

    matrix = site_distance_matrix(squares, easting, northing)

    assert matrix.dtype == np.float32
    assert matrix.shape == (2, 3)
    assert matrix[0].tolist() == pytest.approx([0.0, 150.0, 950.0])
    assert matrix[1].tolist() == pytest.approx([950.0, 750.0, 0.0])


def test_distance_to_a_corner_is_diagonal() -> None:
    matrix = site_distance_matrix([box(0, 0, 100, 100)], np.array([103.0]), np.array([104.0]))

    assert matrix[0, 0] == pytest.approx(5.0)


def test_threads_do_not_change_the_distances() -> None:
    squares = [box(i * 37, i * 11, i * 37 + 20, i * 11 + 20) for i in range(9)]
    easting = np.linspace(0, 500, 101)
    northing = np.linspace(0, 120, 101)

    single = site_distance_matrix(squares, easting, northing, jobs=1)
    threaded = site_distance_matrix(squares, easting, northing, jobs=4)

    assert np.array_equal(single, threaded)


def test_proximity_is_a_weighted_sum_of_exponential_decay() -> None:
    distance = np.array([[0.0, 2000.0], [4000.0, 0.0]], dtype=np.float32)

    raw = proximity_raw(distance, np.array([1.0, 0.5]), decay_m=2000.0)

    assert raw[0] == pytest.approx(1.0 + 0.5 * math.exp(-2.0))
    assert raw[1] == pytest.approx(math.exp(-1.0) + 0.5)


def test_sites_with_zero_weight_add_nothing() -> None:
    distance = np.array([[0.0, 100.0], [0.0, 0.0]], dtype=np.float32)

    raw = proximity_raw(distance, np.array([1.0, 0.0]), decay_m=1000.0)

    assert raw.tolist() == pytest.approx([1.0, math.exp(-0.1)])
    assert proximity_raw(distance, np.zeros(2), decay_m=1000.0).tolist() == [0.0, 0.0]


def test_chunking_does_not_change_the_result() -> None:
    cells = CHUNK_CELLS * 2 + 5
    rng = np.random.default_rng(1)
    distance = (rng.random((3, cells)) * 5000).astype(np.float32)
    weights = np.array([0.5, 1.0, 0.25])

    raw = proximity_raw(distance, weights, decay_m=2000.0)

    direct = np.zeros(cells)
    for site in range(3):
        direct += weights[site] * np.exp(-distance[site].astype(np.float64) / 2000.0)
    assert raw == pytest.approx(direct, rel=1e-12)


def test_proximity_rejects_mismatched_weights_and_non_positive_decay() -> None:
    distance = np.zeros((2, 3), dtype=np.float32)

    with pytest.raises(RiskComputationError, match="가중치 수"):
        proximity_raw(distance, np.ones(3), decay_m=1000.0)
    with pytest.raises(RiskComputationError, match="감쇠 거리"):
        proximity_raw(distance, np.ones(2), decay_m=0.0)


def test_nearest_site_ties_go_to_the_lower_index() -> None:
    distance = np.array([[5.0, 3.0, 0.0], [5.0, 1.0, 2.0]], dtype=np.float32)

    meters, index = nearest_site(distance)

    assert meters.dtype == np.float32
    assert meters.tolist() == [5.0, 1.0, 0.0]
    assert index.tolist() == [0, 1, 0]


def test_nearer_cells_get_a_higher_percentile() -> None:
    distance = np.array([[0.0, 500.0, 3000.0]], dtype=np.float32)

    result = proximity_percentile(distance, np.ones(1), decay_m=2000.0)

    assert result.tolist() == pytest.approx([100.0, 200 / 3, 100 / 3])
