"""도엽 한 장을 조각마다 읽는다: 기호의 자리와, 칸마다의 중간 특징·결.

조각은 1,024화소이고 둘레 96화소는 버린다. 칸의 특징은 칸 가운데 화소가 든 조각의 안쪽에서 읽는다.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage

from chigis.oldmap.assets import Weights
from chigis.oldmap.codes import KINDS
from chigis.oldmap.ink import ink, paper
from chigis.oldmap.network import STRIDE, forward

PEAK_MIN: Final = 0.1
_PEAK_PX: Final = 5
"""봉우리를 고르는 둘레(출력 격자)."""
# 중간 특징을 재는 둘레의 반지름(출력 격자): 가까이와 넓게.
_NEAR, _WIDE = 4, 10
# 결: (바탕, 둘레 화소, 배율). 바탕은 ink(잉크), solid(5화소 최솟값: 굵은 선), dark(진한 곳).
_GRAIN: Final = (("solid", 31, 10), ("ink", 31, 3), ("solid", 81, 10), ("dark", 81, 3))
_MIN_MARGIN: Final = 44
"""중간 특징의 넓은 둘레가 조각 밖으로 나가지 않는 가장 작은 둘레."""

FloatArray = NDArray[np.float64]
Array = NDArray[np.float32]
Progress = Callable[[int, int], None]


@dataclass(frozen=True)
class ReadSettings:
    tile: int = 1024
    margin: int = 96

    def __post_init__(self) -> None:
        # 조각의 시작이 8의 배수여야 2×2로 줄이는 자리가 어느 조각에서나 같다.
        if self.tile % 8 or self.margin % 8 or self.margin < _MIN_MARGIN:
            raise ValueError("조각과 둘레는 8의 배수이고 둘레는 44 이상이어야 합니다.")
        if self.tile <= 2 * self.margin:
            raise ValueError("조각이 둘레보다 커야 합니다.")

    @property
    def step(self) -> int:
        return self.tile - 2 * self.margin


@dataclass(frozen=True, eq=False)
class SheetRead:
    found: FloatArray
    """찾은 기호마다 (종류 번호, x, y, 값)."""
    middle: Array
    """(칸, 4 × 중간 특징 수): 가까이의 평균, 넓게의 평균, 가까이의 최댓값, 넓게의 최댓값."""
    grain: Array
    """(칸, 4)."""


def _middle(features: Array, local: FloatArray) -> Array:
    at = np.rint((local - 1.5) / STRIDE).astype(np.int64)
    channels = features.shape[0]
    out = np.zeros((len(local), 4 * channels), dtype=np.float32)
    for row, (x, y) in enumerate(at):
        near, wide = (
            features[:, y - r : y + r + 1, x - r : x + r + 1].reshape(channels, -1)
            for r in (_NEAR, _WIDE)
        )
        out[row] = np.concatenate([near.mean(1), wide.mean(1), near.max(1), wide.max(1)])
    return out


def _grain(dark_ink: Array, local: FloatArray) -> Array:
    layers = {
        "ink": dark_ink,
        "solid": ndimage.minimum_filter(dark_ink, 5),
        "dark": (dark_ink > 0.5).astype(np.float32),
    }
    q = np.rint(local).astype(np.int64)
    out = np.zeros((len(local), len(_GRAIN)), dtype=np.float32)
    for column, (name, size, scale) in enumerate(_GRAIN):
        out[:, column] = ndimage.uniform_filter(layers[name], size)[q[:, 1], q[:, 0]] * scale
    return out


def peaks(heat: Array) -> FloatArray:
    """5×5에서 가장 크고 0.1 넘는 봉우리 → (종류, x, y, 값). 이웃 값으로 자리를 옮긴다."""
    largest = np.stack([ndimage.maximum_filter(h, _PEAK_PX, mode="constant", cval=0) for h in heat])
    kind, y, x = np.nonzero((heat == largest) & (heat > PEAK_MIN))
    value = heat[kind, y, x]
    padded = np.pad(heat, ((0, 0), (1, 1), (1, 1)))
    left, right = padded[kind, y + 1, x], padded[kind, y + 1, x + 2]
    up, down = padded[kind, y, x + 1], padded[kind, y + 2, x + 1]
    column = (x + (right - left) / (right + left + value)) * STRIDE + 1.5
    line = (y + (down - up) / (down + up + value)) * STRIDE + 1.5
    return np.column_stack([kind, column, line, value]).astype(np.float64)


def read_sheet(
    gray: NDArray[np.uint8],
    weights: Weights,
    pixels: FloatArray,
    settings: ReadSettings,
    progress: Progress = lambda done, total: None,
) -> SheetRead:
    """도엽 한 장. `pixels`는 이 도엽에 있는 칸 가운데의 화소 (N, 2)다."""
    height, width = gray.shape
    inside = (pixels >= 0).all() and (pixels < (width, height)).all()
    if len(pixels) and not inside:
        raise ValueError("칸의 화소가 그림 밖에 있습니다.")
    light = paper(gray)
    step, margin = settings.step, settings.margin
    channels = weights["u1_b"].size
    heat = np.zeros((len(KINDS), height // STRIDE + 1, width // STRIDE + 1), dtype=np.float32)
    middle = np.zeros((len(pixels), 4 * channels), dtype=np.float32)
    grain = np.zeros((len(pixels), len(_GRAIN)), dtype=np.float32)
    owner = np.floor(pixels / step).astype(np.int64)
    tiles = [
        (ty, tx) for ty in range((height - 1) // step + 1) for tx in range((width - 1) // step + 1)
    ]
    for number, (ty, tx) in enumerate(tiles, start=1):
        y0, x0 = ty * step - margin, tx * step - margin
        part = ink(gray, light, y0, x0, settings.tile, settings.tile)
        if part.any():
            values, features = forward(part, weights)
            skip, size = margin // STRIDE, step // STRIDE
            target = heat[:, ty * size : ty * size + size, tx * size : tx * size + size]
            target[:] = values[:, skip : skip + target.shape[1], skip : skip + target.shape[2]]
            here = np.flatnonzero((owner[:, 0] == tx) & (owner[:, 1] == ty))
            if len(here):
                local = pixels[here] - (x0, y0)
                middle[here] = _middle(features, local)
                grain[here] = _grain(part, local)
        progress(number, len(tiles))
    return SheetRead(peaks(heat), middle, grain)
