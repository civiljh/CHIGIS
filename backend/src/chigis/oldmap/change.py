"""지금의 땅(토지피복에서 가장 넓은 것)과, 옛 쓰임과 견준 변화의 종류."""

from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.oldmap.codes import CLASSES, COVERS, ClassId, CoverId

IntArray = NDArray[np.int64]

NOW_COLUMNS: Final = ("tree_fraction", "crop_fraction", "built_fraction", "water_fraction")

SAME: Final = 0
TO_FOREST: Final = 1
TO_BUILT: Final = 2
TO_CROPLAND: Final = 3
TO_OTHER: Final = 4

# 옛 쓰임마다 '그대로'로 보는 지금의 땅. 논·밭·뜰→농경지, 마을→시가지, 모래·물가→물이나 그 밖.
_KEPT: Final[dict[ClassId, tuple[CoverId, ...]]] = {
    "paddy": ("cropland",),
    "dry": ("cropland",),
    "village": ("built",),
    "forest": ("forest",),
    "waste": ("other",),
    "sand": ("water", "other"),
}
_BECAME: Final[dict[CoverId, int]] = {
    "forest": TO_FOREST,
    "cropland": TO_CROPLAND,
    "built": TO_BUILT,
    "water": TO_OTHER,
    "other": TO_OTHER,
}
CHANGE_TABLE: Final = np.array(
    [[SAME if cover in _KEPT[old] else _BECAME[cover] for cover in COVERS] for old in CLASSES],
    dtype=np.int64,
)
"""(옛 쓰임, 지금의 땅) → 변화의 종류 0–4."""


def now_covers(fractions: NDArray[np.float32]) -> IntArray:
    """`NOW_COLUMNS` 차례의 비율 → 가장 넓은 것의 번호(`COVERS` 차례). 남은 몫은 그 밖이다.

    같으면 앞의 것이다. 비율을 잰 것과 같이 단정밀도로 계산한다.
    """
    values = fractions.astype(np.float32)
    return np.column_stack([values, 1 - values.sum(axis=1)]).argmax(axis=1).astype(np.int64)


def change_codes(old: IntArray, now: IntArray) -> IntArray:
    return CHANGE_TABLE[old, now]
