"""요소 → 유형별 점수 → 종합 점수 (ADR-0004 "위험도").

- 유형별 점수 = 그 유형이 쓰는 요소 백분위의 평균 → 다시 백분위.
- 종합 점수 = 유형별 점수를 유효 유산 수(몰림 보정 가중치의 합)로 가중 평균 → 다시 백분위.
- 표본이 적은 유형은 환경 요소를 쓰지 않는다. 건수는 유산 전체로 **한 번만** 센다. 검증에서
  유산을 빼거나 불확실성 반복에서 다시 뽑아도 요소 구성은 바뀌지 않는다.

위험도, 검증의 비교 기준, 불확실성 반복, 종합 환경 유사도는 모두 `type_parts`와 `combine`을
거친다. 계산이 한 곳에 있어야 값이 서로 어긋나지 않는다.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from chigis.risk.environment import (
    FeatureTable,
    area_fractions,
    cell_bins,
    environment_percentile,
    feature_tables,
    site_bin_shares,
)
from chigis.risk.errors import RiskComputationError
from chigis.risk.heritage_types import TYPE_COMPONENTS, TYPE_ORDER, HeritageType
from chigis.risk.params import (
    ALPHA,
    COMPONENT_ORDER,
    DECAY_M,
    MIN_SAMPLE_FOR_ENVIRONMENT,
    Component,
)
from chigis.risk.percentile import percentile_rank
from chigis.risk.proximity import proximity_percentile
from chigis.risk.rules import rule_percentile
from chigis.risk.sites import SiteSet, crowding_weights

FloatArray = NDArray[np.float64]
Float32Array = NDArray[np.float32]
IntArray = NDArray[np.int64]


def usable_components(
    type_sizes: Mapping[HeritageType, int],
) -> dict[HeritageType, tuple[Component, ...]]:
    """유형별로 실제로 쓰는 요소. 유산이 `MIN_SAMPLE_FOR_ENVIRONMENT`건 미만이면 환경을 뺀다."""
    usable: dict[HeritageType, tuple[Component, ...]] = {}
    for kind in TYPE_ORDER:
        configured = TYPE_COMPONENTS[kind]
        if type_sizes[kind] < MIN_SAMPLE_FOR_ENVIRONMENT:
            configured = tuple(c for c in configured if c is not Component.ENVIRONMENT)
        usable[kind] = configured
    return usable


@dataclass(frozen=True, eq=False)
class ScoringData:
    """점수 계산에 쓰는 고정 자료. 반복 계산은 뽑힌 횟수, 감쇠 거리, α, 비중만 바꾼다.

    유산은 (유형 순서, 유산 코드)로 정렬되어 유형마다 연속한 구간(`type_slices`)이다.
    """

    bins: IntArray  # (격자 수, 환경 피처 수)
    areas: tuple[FloatArray, ...]  # 피처별 구간의 면적 비율
    shares: tuple[FloatArray, ...]  # 피처별 (유산 수, 구간 수)
    distance: Float32Array  # (유산 수, 격자 수), m
    rule: FloatArray  # 입지 규칙 백분위. 유산과 무관하다
    adjacency: FloatArray  # (유산 수, 유산 수), 500m 안의 같은 유형이면 1
    type_slices: Mapping[HeritageType, slice]
    components: Mapping[HeritageType, tuple[Component, ...]]

    @property
    def cell_count(self) -> int:
        return int(self.bins.shape[0])

    @property
    def site_count(self) -> int:
        return int(self.distance.shape[0])


def prepare_scoring_data(
    sites: SiteSet, features: Mapping[str, NDArray[np.floating]], distance: Float32Array
) -> ScoringData:
    """유산 선택 결과와 격자 피처, 거리표에서 점수 계산용 자료를 만든다."""
    bins = cell_bins(features)
    if distance.shape != (len(sites), bins.shape[0]):
        raise RiskComputationError("거리표의 모양이 (유산 수, 격자 수)와 다릅니다.")
    shares = site_bin_shares(
        bins, sites.overlap_pointer, sites.overlap_rows, sites.overlap_fractions
    )
    return ScoringData(
        bins=bins,
        areas=area_fractions(bins),
        shares=shares,
        distance=distance,
        rule=rule_percentile(features),
        adjacency=sites.adjacency,
        type_slices=dict(sites.type_slices),
        components=usable_components(sites.type_sizes()),
    )


@dataclass(frozen=True, eq=False)
class TypeParts:
    """한 유형의 요소별 백분위."""

    effective: float  # 유효 유산 수(몰림 보정 가중치의 합)
    percentiles: Mapping[Component, FloatArray]
    tables: tuple[FeatureTable, ...] | None  # 환경 요소의 구간별 표. 환경을 쓰지 않으면 None


def type_parts(
    data: ScoringData,
    multiplicity: FloatArray,
    decay_m: float = DECAY_M,
    alpha: float = ALPHA,
) -> dict[HeritageType, TypeParts]:
    """유산마다 뽑힌 횟수(빠진 유산은 0)로 유형별 요소 값을 계산한다.

    남은 유산이 하나도 없는 유형은 결과에 없다. 몰림 보정은 남은 유산만으로 다시 계산한다.
    """
    if multiplicity.shape != (data.site_count,):
        raise RiskComputationError("뽑힌 횟수의 수가 유산 수와 다릅니다.")
    weights = crowding_weights(multiplicity, data.adjacency)
    parts: dict[HeritageType, TypeParts] = {}
    for kind in TYPE_ORDER:
        span = data.type_slices[kind]
        own = weights[span]
        effective = float(own.sum())
        if effective <= 0:
            continue
        percentiles: dict[Component, FloatArray] = {}
        tables: tuple[FeatureTable, ...] | None = None
        for component in data.components[kind]:
            if component is Component.PROXIMITY:
                percentiles[component] = proximity_percentile(data.distance[span], own, decay_m)
            elif component is Component.ENVIRONMENT:
                shares = [share[span] for share in data.shares]
                tables = feature_tables(own, shares, data.areas, alpha)
                percentiles[component] = environment_percentile(data.bins, tables)
            else:
                percentiles[component] = data.rule
        parts[kind] = TypeParts(effective, percentiles, tables)
    return parts


@dataclass(frozen=True, eq=False)
class Scores:
    """유형별 점수와 종합 점수(모두 0–100 백분위)."""

    types: Mapping[HeritageType, FloatArray]
    overall: FloatArray | None  # 쓸 수 있는 유형이 하나도 없으면 None


def combine(
    parts: Mapping[HeritageType, TypeParts],
    use: Collection[Component] | None = None,
    mix: Mapping[Component, float] | None = None,
) -> Scores:
    """요소를 골라(`use`, 없으면 전부) 비중(`mix`, 없으면 같게)대로 평균해 점수를 만든다.

    비중은 고른 요소만으로 다시 1이 되게 맞춘다. 고른 요소가 없는 유형은 종합에서도 빠진다.
    """
    type_scores: dict[HeritageType, FloatArray] = {}
    weighted_sum: FloatArray | None = None
    total_weight = 0.0
    for kind in TYPE_ORDER:
        if kind not in parts:
            continue
        part = parts[kind]
        chosen = [c for c in COMPONENT_ORDER if c in part.percentiles and (use is None or c in use)]
        if not chosen:
            continue
        shares = [1.0 if mix is None else float(mix[c]) for c in chosen]
        blended = np.zeros_like(part.percentiles[chosen[0]])
        for component, share in zip(chosen, shares, strict=True):
            blended += share * part.percentiles[component]
        blended /= sum(shares)
        score = percentile_rank(blended)
        type_scores[kind] = score
        term = part.effective * score
        weighted_sum = term if weighted_sum is None else weighted_sum + term
        total_weight += part.effective
    if weighted_sum is None:
        return Scores(type_scores, None)
    return Scores(type_scores, percentile_rank(weighted_sum / total_weight))


def overall_score(scores: Scores) -> FloatArray:
    """종합 점수. 쓸 수 있는 유형이 없으면 오류로 멈춘다."""
    if scores.overall is None:
        raise RiskComputationError("점수를 만들 수 있는 유산 유형이 하나도 없습니다.")
    return scores.overall


def environment_similarity(parts: Mapping[HeritageType, TypeParts]) -> FloatArray:
    """종합 환경 유사도: 환경 요소를 쓰는 유형의 환경 백분위만 유산 수로 가중 평균한 백분위.

    검증의 "환경 유사도만" 조건과 같은 계산이다. 위험도의 일부를 떼어 본 값이며 네 번째 지표가
    아니다.
    """
    scores = combine(parts, use={Component.ENVIRONMENT})
    if scores.overall is None:
        raise RiskComputationError(
            "환경 요소를 쓰는 유산 유형이 하나도 없어 종합 환경 유사도를 만들 수 없습니다. "
            f"유형마다 유산이 {MIN_SAMPLE_FOR_ENVIRONMENT}건 이상 있어야 환경 요소를 씁니다."
        )
    return scores.overall


def dominant_types(type_scores: Mapping[HeritageType, Float32Array]) -> list[str]:
    """격자마다 점수가 가장 높은 유형 코드. 같으면 `TYPE_ORDER`에서 앞선 유형이다.

    저장하는 float32 값으로 비교해, 파일을 읽어 다시 정렬해도 같은 결과가 나오게 한다.
    """
    kinds = [kind for kind in TYPE_ORDER if kind in type_scores]
    stacked = np.stack([type_scores[kind] for kind in kinds])
    best = np.argmax(stacked, axis=0)
    codes = np.array([kind.value for kind in kinds])
    return [str(code) for code in codes[best]]
