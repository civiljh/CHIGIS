"""칸의 특징: 신경망의 중간 특징 256 + 기호 25 + 결 4 + 지형 6. 차례는 분류기를 학습할 때와 같다."""

from collections.abc import Mapping
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.spatial import cKDTree

from chigis.oldmap.codes import KINDS, PLANTS, SymbolId

# 종류마다 문턱값. 시험 창과 겹치지 않는 검증 창에서 골랐고, 라벨이 없던 활엽수·삼각점은 0.5다.
THRESHOLDS: Final[dict[SymbolId, float]] = {
    "paddy": 0.55,
    "waste": 0.5,
    "pine": 0.15,
    "conifer": 0.25,
    "broadleaf": 0.5,
    "trig": 0.5,
}
TERRAIN_COLUMNS: Final = (
    "elevation_m",
    "slope_deg",
    "relief_500m",
    "tpi_500m",
    "dist_water_m",
    "dist_river_m",
)
_LOGGED: Final = (0, 4, 5)
"""표고와 두 물까지의 거리는 log1p를 취한다."""
_NEAR_PX: Final = (40, 15)
_COUNT_PX: Final = (40, 90, 180)

FloatArray = NDArray[np.float64]


def at_threshold(found: FloatArray, limits: Mapping[SymbolId, float]) -> NDArray[np.bool_]:
    """찾은 기호(행: 종류 번호, x, y, 확률)마다 문턱값을 넘는지."""
    least = np.array([limits[kind] for kind in KINDS], dtype=np.float64)
    return np.asarray(found[:, 3] >= least[found[:, 0].astype(np.int64)], dtype=bool)


def symbol_features(
    found: FloatArray, limits: Mapping[SymbolId, float], pixels: FloatArray
) -> NDArray[np.float32]:
    """식생 기호마다 다섯 값: 가까움 둘(40·15화소)과 40·90·180화소 안의 수.

    `found`와 `pixels`는 같은 도엽의 것이다. 도곽 밖 여백에서 찾은 것도 학습할 때처럼 함께 센다.
    """
    out = np.zeros((len(pixels), 5 * len(PLANTS)), dtype=np.float32)
    for column, kind in enumerate(PLANTS):
        rows = found[(found[:, 0] == KINDS.index(kind)) & (found[:, 3] >= limits[kind])]
        if not len(rows):
            continue
        tree = cKDTree(rows[:, 1:3])
        distance, _ = tree.query(pixels)
        base = 5 * column
        out[:, base] = np.exp(-distance / _NEAR_PX[0])
        out[:, base + 1] = np.exp(-distance / _NEAR_PX[1])
        for offset, radius in enumerate(_COUNT_PX):
            count = tree.query_ball_point(pixels, radius, return_length=True)
            out[:, base + 2 + offset] = np.log1p(count)
    return out


def middle_features(middle: NDArray[np.float32]) -> NDArray[np.float32]:
    """중간 특징의 log1p. 학습할 때처럼 반정밀도를 한 번 거친다."""
    stored = middle.astype(np.float16).astype(np.float32)
    return np.asarray(np.log1p(np.maximum(stored, 0)), dtype=np.float32)


def terrain_features(values: NDArray[np.float32]) -> NDArray[np.float32]:
    """`TERRAIN_COLUMNS` 차례의 표 → 빈 값은 0, 표고와 물까지의 거리는 log1p."""
    out = np.where(np.isfinite(values), values, 0).astype(np.float32)
    logged = list(_LOGGED)
    out[:, logged] = np.log1p(np.maximum(out[:, logged], 0))
    return out


def feature_matrix(
    middle: NDArray[np.float32],
    symbols: NDArray[np.float32],
    grain: NDArray[np.float32],
    terrain: NDArray[np.float32],
) -> NDArray[np.float32]:
    """(칸, 특징). `middle`은 `middle_features`를 거친 것이다."""
    return np.hstack([middle, symbols, grain, terrain]).astype(np.float32)
