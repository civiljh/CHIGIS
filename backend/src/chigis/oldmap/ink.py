"""회색 도엽 → 종이 밝기로 고른 잉크(0–1).

화소 좌표는 원본 도엽의 화소이고 정수가 화소의 가운데다(`chigis.histmap`과 같다).
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

BLOCK: Final = 64
QUANTILE: Final = 0.75
CONTRAST: Final = 0.62


def paper(gray: NDArray[np.uint8]) -> NDArray[np.float32]:
    """64화소 칸마다 밝기의 75% 값(종이의 밝기). 오른쪽·아래의 남는 화소는 세지 않는다.

    도엽 전체를 한 번에 계산하면 메모리를 많이 쓰므로 칸의 줄마다 계산한다(값은 같다).
    """
    height, width = gray.shape[0] // BLOCK, gray.shape[1] // BLOCK
    if height < 2 or width < 2:
        raise ValueError(f"그림이 너무 작습니다({gray.shape[1]}×{gray.shape[0]}).")
    light = np.empty((height, width), dtype=np.float32)
    for row in range(height):
        strip = gray[row * BLOCK : (row + 1) * BLOCK, : width * BLOCK].astype(np.float32)
        blocks = strip.reshape(BLOCK, width, BLOCK).transpose(1, 0, 2).reshape(width, -1)
        light[row] = np.quantile(blocks, QUANTILE, axis=1)
    return light


def _axis(
    start: int, count: int, full: int, cells: int
) -> tuple[NDArray[np.int64], NDArray[np.float32]]:
    """화소 start…start+count−1이 칸 배열의 어디에 놓이는가(칸의 가운데를 잇는 직선, 끝은 고정)."""
    at = np.clip((np.arange(start, start + count) + 0.5) * cells / full - 0.5, 0, cells - 1)
    low = np.minimum(at.astype(np.int64), cells - 2)
    return low, (at - low).astype(np.float32)


def ink(
    gray: NDArray[np.uint8],
    light: NDArray[np.float32],
    y0: int,
    x0: int,
    height: int,
    width: int,
) -> NDArray[np.float32]:
    """(x0, y0)에서 시작하는 `width`×`height` 조각의 잉크. 그림 밖은 0이다."""
    out = np.zeros((height, width), dtype=np.float32)
    rows, columns = gray.shape
    top, bottom = max(y0, 0), min(y0 + height, rows)
    left, right = max(x0, 0), min(x0 + width, columns)
    if top >= bottom or left >= right:
        return out
    r, fr = _axis(top, bottom - top, rows, light.shape[0])
    c, fc = _axis(left, right - left, columns, light.shape[1])
    between = light[r] * (1 - fr)[:, None] + light[r + 1] * fr[:, None]
    paper_here = between[:, c] * (1 - fc) + between[:, c + 1] * fc
    # 종이 밝기가 0인 곳은 그림에 없지만, 있으면 0/0이 되지 않게 0으로 둔다.
    with np.errstate(divide="ignore", invalid="ignore"):
        dark = np.clip((paper_here - gray[top:bottom, left:right]) / (paper_here * CONTRAST), 0, 1)
    out[top - y0 : bottom - y0, left - x0 : right - x0] = np.nan_to_num(dark, nan=0.0)
    return out
