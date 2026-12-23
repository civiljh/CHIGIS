"""학습 자료: 유형별 유산 격자(가중치)와 배경 격자.

- 유산 격자: 그 유형의 **남은** 유산이 겹친 격자. 가중치는 `몰림 보정 가중치 × 겹친 비율`로, 지금
  환경 유사도와 같다. 여러 유산이 같은 격자에 겹치면 줄이 따로 남는다.
- 배경 격자: 경주시 육지 격자에서 고르게 뽑는다. 다만 빼 놓은 블록 안의 격자와, 빼 놓은 유산(그
  블록의 유산)의 대표점에서 완충 거리 안(포함)에 중심이 있는 격자는 뺀다. 그 격자를 배경으로
  가르치면 시험할 자리를 낮게 외우게 된다. 완충이 0이면 블록만 뺀다. 배경은 유산이 없다는 뜻이
  아니며, 배경에도 알려졌거나 알려지지 않은 유산이 있을 수 있다.

넓은 유산의 구역 가운데 빼 놓은 블록과 완충 밖에 있는 격자는 배경으로 뽑힐 수 있다(지시서의
제외 규칙은 대표점을 기준으로 한다).
"""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from chigis.compare.errors import CompareError
from chigis.compare.params import (
    INPUT_FEATURES,
    LOG_FEATURES,
    BoostSettings,
    ForestSettings,
)
from chigis.risk.heritage_types import HeritageType
from chigis.risk.params import BLOCK_SIZE_M, CELL_SIZE_M
from chigis.risk.score import ScoringData
from chigis.risk.sites import SiteSet, crowding_weights

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]


@dataclass(frozen=True, eq=False)
class Land:
    """모델을 학습하고 값을 구하는 육지 격자. 행 순서는 점수 계산의 격자 순서와 같다."""

    center_x: FloatArray
    center_y: FloatArray
    inputs: FloatArray  # (격자 수, 입력 피처 수)

    @property
    def cell_count(self) -> int:
        return int(self.center_x.size)


def land_of(
    easting: IntArray, northing: IntArray, features: Mapping[str, NDArray[np.floating]]
) -> Land:
    """격자 모서리 좌표와 피처로 학습 입력을 만든다. 하천 거리는 log1p를 넣는다."""
    columns: list[FloatArray] = []
    for name in INPUT_FEATURES:
        if name not in features:
            raise CompareError(f"피처 표에 {name} 열이 없습니다.")
        values = np.asarray(features[name], dtype=np.float64)
        if name in LOG_FEATURES:
            values = np.log1p(values)
        if not np.isfinite(values).all():
            raise CompareError(f"{name}에 빈 값이나 무한대가 있습니다.")
        columns.append(values)
    half = CELL_SIZE_M / 2
    return Land(
        center_x=np.asarray(easting, dtype=np.float64) + half,
        center_y=np.asarray(northing, dtype=np.float64) + half,
        inputs=np.stack(columns, axis=1),
    )


def background_rows(land: Land, held_x: FloatArray, held_y: FloatArray, buffer_m: int) -> IntArray:
    """배경을 뽑을 수 있는 격자의 행 번호. `held_x`, `held_y`는 빼 놓은 블록 유산의 대표점이다."""
    block_x = np.floor(land.center_x / BLOCK_SIZE_M)
    block_y = np.floor(land.center_y / BLOCK_SIZE_M)
    excluded = np.zeros(land.cell_count, dtype=np.bool_)
    for x, y in zip(held_x, held_y, strict=True):
        excluded |= (block_x == np.floor(x / BLOCK_SIZE_M)) & (
            block_y == np.floor(y / BLOCK_SIZE_M)
        )
        if buffer_m > 0:
            excluded |= np.hypot(land.center_x - x, land.center_y - y) <= buffer_m
    return np.asarray(np.flatnonzero(~excluded), dtype=np.int64)


@dataclass(frozen=True, eq=False)
class HeritageCells:
    """유형 하나의 남은 유산이 겹친 격자."""

    rows: IntArray
    weights: FloatArray
    site_count: int


def heritage_cells(
    data: ScoringData, sites: SiteSet, multiplicity: FloatArray, kind: HeritageType
) -> HeritageCells | None:
    """남은 유산(`multiplicity > 0`)의 격자와 가중치. 남은 유산이 없으면 None."""
    weights = crowding_weights(multiplicity, data.adjacency)
    span = data.type_slices[kind]
    remaining = [site for site in range(span.start, span.stop) if weights[site] > 0]
    if not remaining:
        return None
    rows: list[IntArray] = []
    values: list[FloatArray] = []
    for site in remaining:
        cells, fractions = sites.site_overlap(site)
        rows.append(cells)
        values.append(weights[site] * fractions)
    return HeritageCells(np.concatenate(rows), np.concatenate(values), len(remaining))


@dataclass(frozen=True, eq=False)
class Training:
    """모델 하나를 학습하는 자료. 같은 격자가 여러 번 나올 수 있다(복원 추출)."""

    rows: IntArray
    is_heritage: BoolArray
    weight: FloatArray | None  # 없으면 모든 줄의 가중치가 같다

    @property
    def background(self) -> IntArray:
        """배경으로 뽑힌 격자의 행 번호."""
        return np.asarray(self.rows[~self.is_heritage], dtype=np.int64)


def _marked(heritage: IntArray, background: IntArray, weight: FloatArray | None) -> Training:
    if background.size == 0:
        raise CompareError("배경으로 뽑을 격자가 없습니다.")
    rows = np.concatenate([heritage, background])
    is_heritage = np.zeros(rows.size, dtype=np.bool_)
    is_heritage[: heritage.size] = True
    return Training(rows, is_heritage, weight)


def forest_training(
    heritage: HeritageCells,
    eligible: IntArray,
    settings: ForestSettings,
    generator: np.random.Generator,
) -> Training:
    """유산 격자를 가중치에 비례해, 배경을 고르게, 정한 수만큼 복원 추출한다."""
    share = heritage.weights / heritage.weights.sum()
    drawn = generator.choice(
        heritage.rows.size, size=settings.heritage_samples, replace=True, p=share
    )
    background = generator.choice(eligible, size=settings.background_samples, replace=True)
    return _marked(heritage.rows[drawn], background, None)


def boost_training(
    heritage: HeritageCells,
    eligible: IntArray,
    settings: BoostSettings,
    generator: np.random.Generator,
) -> Training:
    """유산 격자를 모두 쓰고 가중치 합을 배경 수에 맞춘다. 배경은 복원 없이 뽑는다."""
    count = min(settings.background_samples, eligible.size)
    background = generator.choice(eligible, size=count, replace=False)
    weight = np.concatenate(
        [heritage.weights * (count / heritage.weights.sum()), np.ones(count, dtype=np.float64)]
    )
    return _marked(heritage.rows, background, weight)
