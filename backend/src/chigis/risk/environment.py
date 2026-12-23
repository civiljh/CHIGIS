"""환경 유사도 (ADR-0004): 같은 유형 유산이 많이 놓인 지형 조건과 비슷한 정도.

표고·경사·주변 저지대와의 높이 차·하천 거리를 구간으로 나눈다(경계값은 위쪽 구간). 구간 k의 값은

    ln( ((n_k + α·p_k) ÷ (Σn + α)) ÷ p_k )

이다. `p_k`는 시 육지 격자 가운데 그 구간의 면적 비율, `n_k`는 가중치를 반영한 유산 비율의 합
(유산 하나의 가중치 1을 그 유산이 겹친 격자의 비율대로 나눠 구간에 더한다), `α`는 가상 표본 건수다.
네 피처의 값을 평균한 뒤 백분위로 바꾼다.

구간이 달라도 값이 수학적으로 같은 격자가 많다(유산이 없는 구간의 값은 모두 `ln(α ÷ (Σn + α))`다).
백분위는 동점에 평균 순위를 쓰므로, 반올림 오차(1ulp)로 동점이 갈리면 순위가 크게 달라진다. 그래서
구간 값은 유산이 없는 구간이 비트까지 같아지는 형태로 계산하고, 네 값은 크기순으로 정렬해 더한다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from chigis.risk.errors import RiskInputError
from chigis.risk.params import ENVIRONMENT_FEATURES, EnvironmentFeature
from chigis.risk.percentile import percentile_rank

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


def assign_bins(values: NDArray[np.floating], edges: Sequence[float]) -> IntArray:
    """값이 속한 구간 번호(0부터). 경계값은 위쪽 구간에 속한다."""
    return np.asarray(
        np.searchsorted(np.asarray(edges, dtype=np.float64), values, side="right"), dtype=np.int64
    )


def cell_bins(features: Mapping[str, NDArray[np.floating]]) -> IntArray:
    """격자마다 환경 피처 4개의 구간 번호. 열 순서는 `ENVIRONMENT_FEATURES`와 같다."""
    columns: list[IntArray] = []
    for feature in ENVIRONMENT_FEATURES:
        if feature.name not in features:
            raise RiskInputError(f"피처 표에 {feature.name} 열이 없습니다.")
        values = np.asarray(features[feature.name], dtype=np.float64)
        if not np.isfinite(values).all():
            raise RiskInputError(f"{feature.name}에 빈 값이나 무한대가 있습니다.")
        columns.append(assign_bins(values, feature.edges))
    return np.stack(columns, axis=1)


def area_fractions(bins: IntArray) -> tuple[FloatArray, ...]:
    """피처마다 구간별 면적 비율 `p_k`(시 육지 격자 가운데 그 구간에 있는 격자의 비율)."""
    cell_count = bins.shape[0]
    return tuple(
        np.bincount(bins[:, number], minlength=feature.bin_count) / cell_count
        for number, feature in enumerate(ENVIRONMENT_FEATURES)
    )


def site_bin_shares(
    bins: IntArray,
    pointer: IntArray,
    rows: IntArray,
    fractions: FloatArray,
) -> tuple[FloatArray, ...]:
    """유산마다 피처별로 겹친 격자의 비율을 구간에 나눠 더한 값. 모양은 (유산 수, 구간 수)이다."""
    site_count = pointer.size - 1
    site_of_entry = np.repeat(np.arange(site_count, dtype=np.int64), np.diff(pointer))
    shares: list[FloatArray] = []
    for number, feature in enumerate(ENVIRONMENT_FEATURES):
        key = site_of_entry * feature.bin_count + bins[rows, number]
        flat = np.bincount(key, weights=fractions, minlength=site_count * feature.bin_count)
        shares.append(flat.reshape(site_count, feature.bin_count))
    return tuple(shares)


@dataclass(frozen=True, eq=False)
class FeatureTable:
    """피처 하나의 구간별 면적 비율·유산 비율·값. 면적이 없는 구간의 값은 NaN이다."""

    feature: EnvironmentFeature
    area_fraction: FloatArray
    site_weight: FloatArray
    site_fraction: FloatArray
    value: FloatArray


def bin_values(
    site_weight: FloatArray, total_weight: float, area_fraction: FloatArray, alpha: float
) -> FloatArray:
    """구간별 `ln( ((n_k + α·p_k) ÷ (Σn + α)) ÷ p_k )`. 면적이 0인 구간은 NaN(쓰이지 않는다).

    같은 식을 `ln((n_k ÷ p_k + α) ÷ (Σn + α))`로 계산해, 유산이 없는 구간의 값이 면적과 무관하게
    같아지게 한다.
    """
    value = np.full(area_fraction.shape, np.nan, dtype=np.float64)
    present = area_fraction > 0
    density = site_weight[present] / area_fraction[present]
    value[present] = np.log((density + alpha) / (total_weight + alpha))
    return value


def feature_tables(
    site_weights: FloatArray,
    shares: Sequence[FloatArray],
    areas: Sequence[FloatArray],
    alpha: float,
) -> tuple[FeatureTable, ...]:
    """한 유형의 피처별 표. `site_weights`는 그 유형 유산의 몰림 보정 가중치다."""
    total = float(site_weights.sum())
    tables: list[FeatureTable] = []
    for feature, share, area in zip(ENVIRONMENT_FEATURES, shares, areas, strict=True):
        # 합 대신 가중 합을 직접 더한다(행렬곱을 쓰지 않아 어떤 환경에서도 같은 값이 나온다).
        weight = (site_weights[:, None] * share).sum(axis=0)
        fraction = weight / total if total > 0 else np.zeros_like(weight)
        tables.append(
            FeatureTable(feature, area, weight, fraction, bin_values(weight, total, area, alpha))
        )
    return tuple(tables)


def environment_raw(bins: IntArray, tables: Sequence[FeatureTable]) -> FloatArray:
    """격자마다 네 피처의 구간 값을 평균한다. 같은 값 묶음이면 평균도 비트까지 같다."""
    values = np.stack([table.value[bins[:, number]] for number, table in enumerate(tables)], axis=1)
    values.sort(axis=1)
    total = np.zeros(bins.shape[0], dtype=np.float64)
    for column in range(values.shape[1]):
        total += values[:, column]
    return total / len(tables)


def environment_percentile(bins: IntArray, tables: Sequence[FeatureTable]) -> FloatArray:
    """환경 유사도 요소 값(0–100 백분위)."""
    return percentile_rank(environment_raw(bins, tables))
