"""맞춘 창을 자동 기준점으로 바꾼다.

문서에 실리는 값(화소 소수 1자리, 경위도 소수 7자리)으로 반올림한 것이 이후의 모든 계산의 입력이다.
그래야 `POST /fit`에 자동 기준점을 그대로 보냈을 때 문서의 표와 같은 값이 나온다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.georef import corners
from chigis.georef.match import Reason, Window, rejection_reasons
from chigis.georef.settings import GeorefSettings
from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]

PIXEL_DECIMALS: Final = 1
LONLAT_DECIMALS: Final = 7
CONTRAST_DECIMALS: Final = 2


@dataclass(frozen=True, eq=False)
class ControlPoints:
    """한 도엽의 자동 기준점. 버린 것도 모두 있다(순서는 행, 열)."""

    sheet_id: str
    ids: tuple[str, ...]
    pixels: FloatArray
    old: FloatArray
    """지금 방식으로 놓인 자리(경위도)."""
    target: FloatArray
    """맞춰 찾은 자리(경위도)."""
    contrast: FloatArray
    reasons: tuple[Reason | None, ...]

    @property
    def used(self) -> NDArray[np.bool_]:
        return np.array([reason is None for reason in self.reasons], dtype=bool)


def snap_pixels(pixels: FloatArray) -> FloatArray:
    """교차검증의 블록과 거리를 가르는 화소는 늘 소수 1자리로 맞춘다.

    경위도를 거쳐 되돌린 화소의 작은 오차 때문에 딱 800화소 떨어진 점의 처리가 갈리지 않게 한다.
    """
    return np.round(pixels, PIXEL_DECIMALS)


def control_points(
    sheet: Sheet, order: int, windows: Sequence[Window], settings: GeorefSettings
) -> ControlPoints:
    """`order`는 도엽의 차례(1부터)다. ID는 `차례-행-열`."""
    centers = np.array([(w.x, w.y) for w in windows], dtype=np.float64).reshape(-1, 2)
    moved = centers + np.array([(w.dx, w.dy) for w in windows], dtype=np.float64).reshape(-1, 2)
    pixels = snap_pixels(centers)
    return ControlPoints(
        sheet_id=sheet.sheet_id,
        ids=tuple(f"{order}-{w.row:02d}-{w.col:02d}" for w in windows),
        pixels=pixels,
        old=np.round(corners.to_lonlat(sheet, pixels), LONLAT_DECIMALS),
        target=np.round(corners.to_lonlat(sheet, moved), LONLAT_DECIMALS),
        contrast=np.round(np.array([w.contrast for w in windows]), CONTRAST_DECIMALS),
        reasons=tuple(rejection_reasons(windows, settings)),
    )
