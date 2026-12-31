"""Terrarium 방식으로 담고 풀기."""

import numpy as np
import pytest

from chigis.terrain.encoding import STEP_M, decode, encode, quarters
from chigis.terrain.errors import TerrainError


@pytest.mark.parametrize(
    ("height", "rgb"),
    [
        (0.0, (128, 0, 0)),
        (-0.25, (127, 255, 192)),
        (0.5, (128, 0, 128)),
        (1234.25, (132, 210, 64)),
        (-32768.0, (0, 0, 0)),
        (32767.75, (255, 255, 192)),
    ],
)
def test_known_heights_have_known_colours(height: float, rgb: tuple[int, int, int]) -> None:
    values = quarters(np.array([[height]]))
    colours = encode(values)

    assert tuple(int(colours[band, 0, 0]) for band in range(3)) == rgb
    assert decode(colours)[0, 0] == height


def test_every_stored_height_comes_back_exactly() -> None:
    generator = np.random.default_rng(1)
    values = generator.integers(-100_000, 100_000, size=(64, 64))

    restored = decode(encode(values))

    assert np.array_equal(restored, values * STEP_M)
    assert set(np.unique(encode(values)[2])) <= {0, 64, 128, 192}


def test_heights_are_rounded_to_a_quarter_metre_with_halves_upwards() -> None:
    found = quarters(np.array([0.124, 0.125, -0.124, -0.125, 0.376]))

    assert found.tolist() == [0, 1, 0, 0, 2]


@pytest.mark.parametrize("height", [-32768.25, 32768.0])
def test_heights_that_do_not_fit_are_refused(height: float) -> None:
    with pytest.raises(TerrainError, match="범위"):
        encode(quarters(np.array([height])))


def test_heights_that_are_not_numbers_are_refused() -> None:
    with pytest.raises(TerrainError, match="숫자"):
        quarters(np.array([1.0, np.nan]))
