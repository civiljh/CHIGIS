"""굳힌 칸 분류기. 칸마다 여섯 종류의 값을 내고 둘레 여덟 칸의 값을 섞는다.

값은 합이 1이 되게 맞춘 분류기의 출력이며 확률이나 정확도로 부르지 않는다.
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.oldmap.assets import Classifier
from chigis.oldmap.codes import CLASSES

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

# 자기 칸과 둘레 여덟 칸의 차례: 남서부터 동쪽으로, 가운데가 4.
_AROUND: Final = tuple((dn, de) for dn in (-1, 0, 1) for de in (-1, 0, 1))
_CENTER: Final = 4


def own_scores(classifier: Classifier, features: NDArray[np.float32]) -> FloatArray:
    """칸 자신의 특징만으로 낸 값 (칸, 6)."""
    standard = (features - classifier.mean) / classifier.std * classifier.weight
    standard = standard.astype(np.float32)
    logits = standard @ classifier.coef.T + classifier.intercept
    values = np.exp(logits - logits.max(axis=1, keepdims=True))
    values /= values.sum(axis=1, keepdims=True)
    weighted = values * classifier.prior**classifier.prior_power
    return np.asarray(weighted / weighted.sum(axis=1, keepdims=True), dtype=np.float64)


def neighbour_cells(easting: IntArray, northing: IntArray, inside: NDArray[np.bool_]) -> IntArray:
    """칸마다 자기와 둘레 여덟 칸의 행 번호 (칸, 9). 지도 밖이거나 육지가 아니면 −1."""
    east, north = easting // DEFAULT_CELL_SIZE, northing // DEFAULT_CELL_SIZE
    east0, north0 = east.min() - 1, north.min() - 1
    grid = np.full((int(north.max() - north0) + 2, int(east.max() - east0) + 2), -1, dtype=np.int64)
    rows = np.flatnonzero(inside)
    grid[(north - north0)[rows], (east - east0)[rows]] = rows
    return np.stack(
        [grid[(north - north0)[rows] + dn, (east - east0)[rows] + de] for dn, de in _AROUND], axis=1
    )


def smooth(
    classifier: Classifier,
    own: FloatArray,
    easting: IntArray,
    northing: IntArray,
    inside: NDArray[np.bool_],
) -> FloatArray:
    """옛 지도가 있는 칸(`inside`)에 둘레 여덟 칸의 평균을 섞는다. 나머지 행은 0이다.

    둘레에 칸이 하나도 없으면 자기 값의 (1 − 둘레 몫)만 남는다(학습할 때의 식 그대로).
    """
    rows = np.flatnonzero(inside)
    around = neighbour_cells(easting, northing, inside)
    around[:, _CENTER] = -1
    there = around >= 0
    values = np.where(there[..., None], own[np.maximum(around, 0)], 0)
    mean = (values * there[..., None]).sum(axis=1) / np.maximum(there.sum(axis=1), 1)[:, None]
    out = np.zeros((len(own), len(CLASSES)), dtype=np.float64)
    out[rows] = (1 - classifier.neighbour) * own[rows] + classifier.neighbour * mean
    return out


def classify_cells(
    classifier: Classifier,
    features: NDArray[np.float32],
    easting: IntArray,
    northing: IntArray,
    inside: NDArray[np.bool_],
) -> NDArray[np.float32]:
    """모든 행의 값 (칸, 6). 옛 지도가 없는 행은 0이다."""
    own = np.zeros((len(features), len(CLASSES)), dtype=np.float64)
    own[inside] = own_scores(classifier, features[inside])
    return smooth(classifier, own, easting, northing, inside).astype(np.float32)


def classes_and_levels(
    final: NDArray[np.float32], levels: tuple[float, float]
) -> tuple[IntArray, IntArray]:
    """칸마다 종류 번호(0–5)와 확실함 단계(1–3). 단계는 가장 큰 값을 배정밀도로 견준다."""
    low, high = levels
    top = final.astype(np.float64).max(axis=1)
    level = 1 + (top >= low).astype(np.int64) + (top >= high).astype(np.int64)
    return final.argmax(axis=1).astype(np.int64), level
