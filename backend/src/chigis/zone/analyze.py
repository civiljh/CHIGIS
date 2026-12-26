"""개발 구역 분석 (ADR-0006, docs/API.md 6장). 파일, 네트워크, 시계를 직접 쓰지 않는다.

`analyze_zone`은 요청의 경위도 다각형을 검사해 5179 도형으로 바꾸고(`zone.geometry`),
`analyze_shape`가 그 도형으로 결과를 만든다. 구역의 좌표와 이름은 로그에 남기지 않으므로
이 패키지는 로그를 쓰지 않는다.

계산은 반올림하기 전 값으로 한다. 다만 문장의 비율·면적과 그 기준 판정, 개발 영향의 면적 계산은
화면에 함께 보이는 응답 값을 쓴다(ADR-0006).
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Final, NamedTuple

from chigis.display import display_measure
from chigis.i18n.language import Language
from chigis.zone import errors, texts, texts_en
from chigis.zone.checks import build_checks
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import AREA_NOISE_M2, ZoneShape, build_zone_shape
from chigis.zone.heritage import analyze_heritage
from chigis.zone.impact import assess_impact
from chigis.zone.models import (
    ClassArea,
    DevelopmentConditions,
    LonLat,
    ZoneAnalysis,
    ZoneInfo,
    ZoneRequest,
)
from chigis.zone.notices import build_warnings
from chigis.zone.overlay import CellOverlap
from chigis.zone.recommendation import (
    HIGH_LEVEL,
    HIGH_UNCERTAINTY_LEVEL,
    LOW_CONFIDENCE_LEVEL,
    recommend,
    weak_rows_tenths,
)
from chigis.zone.stats import inside_summary, surroundings_summary, terrain_summaries
from chigis.zone.texts import ZoneTexts

# 결과의 문장을 만드는 문구 모듈(ADR-0014)
_WORDING: Final[Mapping[Language, ZoneTexts]] = {"ko": texts, "en": texts_en}


class _ConditionAreas(NamedTuple):
    low_confidence: float  # 신뢰도 '낮음' 이하
    high_uncertainty: float  # 불확실성 '높음' 이상
    weak: float  # 신뢰도가 낮거나 불확실성이 높은 면적(겹치면 한 번만)


def _condition_areas(context: ZoneContext, inside: CellOverlap) -> _ConditionAreas:
    cells = context.cells
    rows, areas = inside.indices, inside.areas
    low = cells.confidence_level[rows] <= LOW_CONFIDENCE_LEVEL
    unsure = cells.uncertainty_level[rows] >= HIGH_UNCERTAINTY_LEVEL
    return _ConditionAreas(
        low_confidence=float(areas[low].sum()),
        high_uncertainty=float(areas[unsure].sum()),
        weak=float(areas[low | unsure].sum()),
    )


def _shown_area_at_least(classes: Sequence[ClassArea], level: int) -> float:
    """등급표에서 `level` 이상인 줄에 보이는 면적의 합. 0.1㎡ 단위의 정수로 더한다."""
    return sum(round(row.area_m2 * 10) for row in classes if row.level >= level) / 10


def analyze_shape(
    shape: ZoneShape,
    *,
    name: str,
    buffer_m: int,
    conditions: DevelopmentConditions,
    context: ZoneContext,
    now: datetime,
    language: Language = "ko",
) -> ZoneAnalysis:
    """EPSG:5179의 구역을 분석한다. `now`에는 시간대가 있어야 한다.

    분석 격자(수면 포함)와 겹치지 않으면 `zone_outside_study_area`, 수면에만 겹치면
    `zone_not_analyzable`(422)이다.
    """
    if now.tzinfo is None:
        raise ValueError("now에는 시간대가 있어야 합니다.")
    wording = _WORDING[language]
    zone = shape.polygon
    inside = context.cells.index.overlaps(zone)
    water = context.water.overlaps(zone)
    if not inside.indices.size:
        raise errors.not_analyzable() if water.indices.size else errors.outside_study_area()

    analyzed = inside.total_m2
    excluded = water.total_m2
    outside = shape.area_m2 - analyzed - excluded
    if outside < AREA_NOISE_M2:
        outside = 0.0

    around = context.cells.index.overlaps(zone.buffer(buffer_m).difference(zone))
    heritage = analyze_heritage(context.heritage, zone, buffer_m=buffer_m)
    summary = inside_summary(context, inside, wording)
    matching = _condition_areas(context, inside)
    impact = assess_impact(
        conditions,
        land_m2=summary.area_m2,
        high_risk_m2=_shown_area_at_least(summary.risk.classes, HIGH_LEVEL),
    )

    lon, lat = shape.center
    return ZoneAnalysis(
        analysis=context.analysis,
        analyzed_at=now.astimezone(UTC),
        zone=ZoneInfo(
            name=name,
            area_m2=display_measure(shape.area_m2),
            perimeter_m=display_measure(shape.perimeter_m),
            center=LonLat(lon=lon, lat=lat),
            bounds=shape.bounds,
            analyzed_area_m2=display_measure(analyzed),
            excluded_area_m2=display_measure(excluded),
            outside_area_m2=display_measure(outside),
            cell_count=int(inside.indices.size),
        ),
        inside=summary,
        surroundings=surroundings_summary(context, around, buffer_m=buffer_m, wording=wording),
        heritage=heritage.summary,
        terrain=terrain_summaries(context, inside, wording),
        impact=impact.summary,
        checks=build_checks(
            area_m2=shape.area_m2,
            overlapping=heritage.overlapping,
            sites=heritage.sites,
            wording=wording,
        ),
        recommendation=recommend(
            overlapping=heritage.overlapping,
            risk_classes=summary.risk.classes,
            analyzed_m2=analyzed,
            weak_m2=matching.weak,
            weak_rows=weak_rows_tenths(
                weak_m2=matching.weak,
                low_confidence_m2=matching.low_confidence,
                high_uncertainty_m2=matching.high_uncertainty,
                confidence=summary.confidence.classes,
                uncertainty=summary.uncertainty.classes,
            ),
            classes=context.classes,
            wording=wording,
        ),
        warnings=build_warnings(
            zone_area_m2=shape.area_m2,
            analyzed_m2=analyzed,
            water_m2=excluded,
            outside_m2=outside,
            excess=impact.excess,
            nearest_distance_m=heritage.nearest_distance_m,
            wording=wording,
        ),
        limitations=list(context.limitations),
        law_checked_on=texts.LAW_CHECKED_ON,
        source_ids=list(context.source_ids),
    )


def analyze_zone(
    request: ZoneRequest, context: ZoneContext, now: datetime, language: Language = "ko"
) -> ZoneAnalysis:
    """사용자가 보낸 구역과 조건을 분석한다. 구역에 문제가 있으면 `AppError`(422)다.

    `language`는 확인할 사항, 의견, 주의 문장과 유형·지형 이름의 언어다. 다른 값과 `limitations`는
    한국어로 만들고, 영어 응답에서는 언어 미들웨어(`chigis.i18n`)가 옮긴다.
    """
    shape = build_zone_shape(request.geometry, context.study_bounds)
    return analyze_shape(
        shape,
        name=request.name,
        buffer_m=request.buffer_m,
        conditions=request.conditions,
        context=context,
        now=now,
        language=language,
    )
