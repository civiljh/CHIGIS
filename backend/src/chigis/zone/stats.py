"""겹친 면적으로 가중한 통계 (ADR-0006 "구역 내부", "주변", "지형").

- 평균은 float64로 계산하고, 최고·최저 점수는 저장한 float32 값 그대로 버림 규칙에 넘긴다.
  float64로 바꿔 넘기면 34.999996처럼 경계 바로 아래의 값이 35.0으로 보여 등급과 어긋난다.
- 등급별 면적은 `*_level` 열을 쓴다. 유형별 등급만 점수와 위험도의 경계로 나눈다.
"""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from chigis.display import display_measure, display_measure_parts, display_score
from chigis.zone import texts
from chigis.zone.context import CellTable, ZoneContext
from chigis.zone.models import (
    HERITAGE_TYPE_KEYS,
    ClassArea,
    ClassDefinition,
    ConfidenceSummary,
    EnvironmentSummary,
    HeritageTypeKey,
    InsideSummary,
    RiskSummary,
    SurroundingsSummary,
    TerrainSummary,
    TypeSummary,
    UncertaintySummary,
)
from chigis.zone.overlay import CellOverlap
from chigis.zone.texts import ZoneTexts


def class_percents(parts: Sequence[float], total: float) -> list[float]:
    """등급별 면적이 `total`에서 차지하는 비율(%).

    합이 정확히 100.0이고 `total`이 0이면 모두 0.0이다. 문장은 이 값을 더해 말하므로 따로
    반올림하지 않고 면적과 같은 방법으로 맞춘다.
    """
    if not total:
        return [0.0] * len(parts)
    return display_measure_parts([part / total * 100 for part in parts], total=100.0)


def _class_areas(
    levels: NDArray[np.int8], areas: NDArray[np.float64], classes: Sequence[ClassDefinition]
) -> list[ClassArea]:
    parts = [float(areas[levels == item.level].sum()) for item in classes]
    # `area_m2`와 같은 합계(같은 계산)에 맞춰야 보이는 등급 면적의 합이 어긋나지 않는다.
    total = float(areas.sum())
    shown = display_measure_parts(parts, total=total)
    percents = class_percents(parts, total)
    return [
        ClassArea(level=item.level, label=item.label, area_m2=area, percent=percent)
        for item, area, percent in zip(classes, shown, percents, strict=True)
    ]


def _levels_of(scores: NDArray[np.float32], classes: Sequence[ClassDefinition]) -> NDArray[np.int8]:
    """점수를 등급으로 나눈다. 경계값(다음 등급의 min)은 위 등급이다."""
    bounds = [item.min for item in classes[1:]]
    return (np.searchsorted(bounds, scores.astype(np.float64), side="right") + 1).astype(np.int8)


def _shown_mean(scores: NDArray[np.float32], areas: NDArray[np.float64]) -> float:
    shown = display_score(float(np.average(scores.astype(np.float64), weights=areas)))
    # 버림 오차 처리 때문에 평균이 최고 점수보다 커 보이거나 최저 점수보다 작아 보이지 않게 한다.
    return min(max(shown, display_score(scores.min())), display_score(scores.max()))


def _risk(cells: CellTable, overlap: CellOverlap, context: ZoneContext) -> RiskSummary:
    rows, areas = overlap.indices, overlap.areas
    scores = cells.risk_score[rows]
    # 최고 점수가 같으면 북쪽, 그다음 서쪽 격자
    first = np.lexsort((cells.easting[rows], -cells.northing[rows], -scores))[0]
    return RiskSummary(
        mean=_shown_mean(scores, areas),
        max=display_score(scores[first]),
        max_cell_id=cells.cell_id[rows[first]],
        classes=_class_areas(cells.risk_level[rows], areas, context.classes["risk"]),
    )


def _environment(
    cells: CellTable, overlap: CellOverlap, context: ZoneContext
) -> EnvironmentSummary:
    rows, areas = overlap.indices, overlap.areas
    scores = cells.environment_score[rows]
    return EnvironmentSummary(
        mean=_shown_mean(scores, areas),
        max=display_score(scores.max()),
        classes=_class_areas(cells.environment_level[rows], areas, context.classes["risk"]),
    )


def _type(
    key: HeritageTypeKey,
    cells: CellTable,
    overlap: CellOverlap,
    context: ZoneContext,
    wording: ZoneTexts,
) -> TypeSummary:
    rows, areas = overlap.indices, overlap.areas
    scores = cells.score_by_type[key][rows]
    classes = context.classes["risk"]
    return TypeSummary(
        key=key,
        name=wording.TYPE_NAMES[key],
        mean=_shown_mean(scores, areas),
        max=display_score(scores.max()),
        classes=_class_areas(_levels_of(scores, classes), areas, classes),
    )


def _confidence(cells: CellTable, overlap: CellOverlap, context: ZoneContext) -> ConfidenceSummary:
    rows, areas = overlap.indices, overlap.areas
    scores = cells.data_confidence[rows]
    return ConfidenceSummary(
        mean=_shown_mean(scores, areas),
        min=display_score(scores.min()),
        classes=_class_areas(cells.confidence_level[rows], areas, context.classes["confidence"]),
    )


def _uncertainty(
    cells: CellTable, overlap: CellOverlap, context: ZoneContext
) -> UncertaintySummary:
    rows, areas = overlap.indices, overlap.areas
    scores = cells.prediction_uncertainty[rows]
    return UncertaintySummary(
        mean=_shown_mean(scores, areas),
        max=display_score(scores.max()),
        classes=_class_areas(cells.uncertainty_level[rows], areas, context.classes["uncertainty"]),
    )


def inside_summary(
    context: ZoneContext, overlap: CellOverlap, wording: ZoneTexts = texts
) -> InsideSummary:
    """구역과 겹친 분석 격자의 요약. 겹친 격자가 하나 이상 있어야 한다."""
    cells = context.cells
    return InsideSummary(
        area_m2=display_measure(overlap.total_m2),
        risk=_risk(cells, overlap, context),
        environment=_environment(cells, overlap, context),
        types=[_type(key, cells, overlap, context, wording) for key in HERITAGE_TYPE_KEYS],
        confidence=_confidence(cells, overlap, context),
        uncertainty=_uncertainty(cells, overlap, context),
    )


def surroundings_summary(
    context: ZoneContext, overlap: CellOverlap, *, buffer_m: int, wording: ZoneTexts = texts
) -> SurroundingsSummary:
    """구역 바깥 띠의 요약. 분석한 육지가 없으면 면적이 0이고 지표는 `None`이다."""
    if not overlap.indices.size:
        return SurroundingsSummary(
            buffer_m=buffer_m,
            area_m2=0.0,
            risk=None,
            environment=None,
            types=None,
            confidence=None,
            uncertainty=None,
        )
    inside = inside_summary(context, overlap, wording)
    return SurroundingsSummary(
        buffer_m=buffer_m,
        area_m2=inside.area_m2,
        risk=inside.risk,
        environment=inside.environment,
        types=inside.types,
        confidence=inside.confidence,
        uncertainty=inside.uncertainty,
    )


def terrain_summaries(
    context: ZoneContext, overlap: CellOverlap, wording: ZoneTexts = texts
) -> list[TerrainSummary]:
    """표고, 경사, 하천 거리의 면적 가중 평균과 범위. 겹친 격자가 하나 이상 있어야 한다."""
    cells = context.cells
    values_by_key = {
        "elevation_m": cells.elevation_m,
        "slope_deg": cells.slope_deg,
        "dist_water_m": cells.dist_water_m,
    }
    summaries = []
    for key, name, unit in wording.TERRAIN_LABELS:
        values = values_by_key[key][overlap.indices]
        low, high = float(values.min()), float(values.max())
        mean = float(np.clip(np.average(values, weights=overlap.areas), low, high))
        summaries.append(
            TerrainSummary(
                key=key,
                name=name,
                unit=unit,
                mean=display_measure(mean),
                min=display_measure(low),
                max=display_measure(high),
            )
        )
    return summaries
