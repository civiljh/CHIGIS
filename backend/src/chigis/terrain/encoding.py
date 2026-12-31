"""Terrarium 방식(색 세 개에 높이를 담는 공개 방식): 높이 = R·256 + G + B/256 − 32768 (m).

높이는 0.25m(1/4m) 단위의 정수로 바꿔 담는다. 담고 푸는 동안 실수 오차가 생기지 않고 B는
0·64·128·192만 된다.
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.terrain.errors import TerrainError

_PER_METRE: Final = 4
STEP_M: Final = 1 / _PER_METRE
_OFFSET_M: Final = 32768
_RANGE_M: Final = 65536
"""R·256 + G가 담을 수 있는 높이의 폭(m)."""


def quarters(heights: NDArray[np.float64]) -> NDArray[np.int64]:
    """높이(m)를 0.25m 단위의 정수로 반올림한다(0.125m는 위로)."""
    if not np.isfinite(heights).all():
        raise TerrainError("높이에 숫자가 아닌 값이 있습니다.")
    return np.floor(heights * _PER_METRE + 0.5).astype(np.int64)


def encode(values: NDArray[np.int64]) -> NDArray[np.uint8]:
    """0.25m 단위의 높이를 (3, 행, 열)의 R, G, B로 담는다."""
    shifted = values + _OFFSET_M * _PER_METRE
    if shifted.size and (shifted.min() < 0 or shifted.max() >= _RANGE_M * _PER_METRE):
        raise TerrainError("높이가 Terrarium 방식이 담을 수 있는 범위를 벗어났습니다.")
    whole, fraction = np.divmod(shifted, _PER_METRE)
    red, green = np.divmod(whole, 256)
    blue = fraction * (256 // _PER_METRE)
    return np.stack([red, green, blue]).astype(np.uint8)


def decode(rgb: NDArray[np.uint8]) -> NDArray[np.float64]:
    """(3, 행, 열)의 R, G, B를 높이(m)로 푼다. 값이 정확한 float64다."""
    red, green, blue = (rgb[band].astype(np.float64) for band in range(3))
    return np.asarray(red * 256.0 + green + blue / 256.0 - _OFFSET_M, dtype=np.float64)
