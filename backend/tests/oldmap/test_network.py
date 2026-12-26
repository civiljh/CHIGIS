"""신경망의 계산을 손으로 센 작은 예와 견준다."""

import numpy as np
import pytest

from chigis.oldmap import network
from tests.oldmap.support import _weights

Array = np.ndarray


def arr(values: object) -> "Array[tuple[int, ...], np.dtype[np.float32]]":
    return np.asarray(values, dtype=np.float32)


def test_conv3_takes_the_neighbour_under_each_weight_with_a_zero_border() -> None:
    x = arr([[[1, 2], [3, 4]]])
    up_left = np.zeros((1, 1, 3, 3), dtype=np.float32)
    up_left[0, 0, 0, 0] = 1
    right = np.zeros((1, 1, 3, 3), dtype=np.float32)
    right[0, 0, 1, 2] = 1

    assert network.conv3(x, up_left, arr([0])).tolist() == [[[0, 0], [0, 1]]]
    assert network.conv3(x, right, arr([1])).tolist() == [[[3, 1], [5, 1]]]
    assert network.conv3(x, np.ones((1, 1, 3, 3), np.float32), arr([0])).tolist() == [
        [[10, 10], [10, 10]]
    ]


def test_conv3_sums_every_input_channel_for_every_output_channel() -> None:
    x = arr([[[1]], [[10]]])
    weight = np.zeros((2, 2, 3, 3), dtype=np.float32)
    weight[0, :, 1, 1] = (1, 2)
    weight[1, :, 1, 1] = (-1, 0)

    assert network.conv3(x, weight, arr([0, 5])).tolist() == [[[21]], [[4]]]


def test_pool_takes_the_largest_of_each_two_by_two() -> None:
    assert network.pool(arr([[[1, 5, 2, 0], [3, 4, 8, 1]]])).tolist() == [[[5, 8]]]


def test_double_is_bilinear_with_clamped_ends() -> None:
    assert network.double(arr([[[0, 4]]])).tolist() == [[[0, 1, 3, 4], [0, 1, 3, 4]]]


def test_block_has_a_rectifier_after_each_convolution() -> None:
    keep = np.zeros((1, 1, 3, 3), dtype=np.float32)
    keep[0, 0, 1, 1] = 1
    weights = {"t0_w": -keep, "t0_b": arr([0]), "t1_w": keep, "t1_b": arr([2])}

    assert network.block(arr([[[1, 2], [3, 4]]]), weights, "t").tolist() == [[[2, 2], [2, 2]]]


def test_forward_marks_the_output_cell_that_holds_a_dark_spot() -> None:
    ink = np.zeros((16, 16), dtype=np.float32)
    ink[4:7, 8:11] = 1  # 출력 칸 (1, 2)

    heat, features = network.forward(ink, _weights())

    assert heat.shape == (6, 4, 4)
    assert features.shape == (1, 4, 4)
    assert heat[0, 1, 2] == pytest.approx(1 / (1 + np.exp(-6)))
    assert np.delete(heat[0].ravel(), 6) == pytest.approx(1 / (1 + np.exp(6)))
    assert heat[1:] == pytest.approx(1 / (1 + np.exp(6)))


def test_forward_does_not_warn_when_the_exponential_overflows() -> None:
    weights = _weights() | {"o_b": arr([-1000] * 6)}

    heat, _ = network.forward(np.zeros((8, 8), np.float32), weights)

    assert not heat.any()
