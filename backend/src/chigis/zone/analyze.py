"""개발 구역 분석 (ADR-0006, docs/API.md 6장). 파일, 네트워크, 시계를 직접 쓰지 않는다.

`analyze_zone`은 요청의 경위도 다각형을 검사해 5179 도형으로 바꾸고(`zone.geometry`),
`analyze_shape`가 그 도형으로 결과를 만든다. 구역의 좌표와 이름은 로그에 남기지 않으므로
이 패키지는 로그를 쓰지 않는다.

도형 하나를 재는 함수(`overlay_shape` → `measure` → `assess`, 둘레는 `surroundings_of`)는 개발
대안 분석(`chigis.alternatives`)도 함께 쓴다. 그래서 구역이 하나인 대안의 값은 구역 분석과 같다.

계산은 반올림하기 전 값으로 한다. 다만 문장의 비율·면적과 그 기준 판정, 개발 영향의 면적 계산은
화면에 함께 보이는 응답 값을 쓴다(ADR-0006).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, NamedTuple

from chigis.display import display_measure
from chigis.i18n.language import Language
from chigis.zone import errors, texts, texts_en
from chigis.zone.checks import build_checks
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import AREA_NOISE_M2, AreaShape, ZoneShape, build_zone_shape
from chigis.zone.heritage import HeritageResult, analyze_heritage
from chigis.zone.impact import ImpactResult, assess_impact
from chigis.zone.models import (
    ClassArea,
    DevelopmentConditions,
    InsideSummary,
    LonLat,
    Recommendation,
    SurroundingsSummary,
    ZoneAnalysis,
    ZoneInfo,
    ZoneRequest,
    ZoneWarning,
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


def shown_high_risk_m2(summary: InsideSummary) -> float:
    """응답에 보이는 위험도 등급표에서 '높음' 이상인 면적."""
    return _shown_area_at_least(summary.risk.classes, HIGH_LEVEL)


def wording_for(language: Language) -> ZoneTexts:
    return _WORDING[language]


@dataclass(frozen=True)
class Footprint:
    """도형 하나를 분석 격자와 수면에 겹친 결과. 면적은 반올림하기 전 값이다."""

    shape: AreaShape
    inside: CellOverlap
    excluded_m2: float
    outside_m2: float

    @property
    def analyzed_m2(self) -> float:
        return self.inside.total_m2


@dataclass(frozen=True)
class Measurement:
    """겹친 결과에서 구한 내부 요약과 지정유산."""

    footprint: Footprint
    summary: InsideSummary
    heritage: HeritageResult


@dataclass(frozen=True)
class Assessment:
    """개발 조건까지 본 것: 굴착, 의견, 주의."""

    impact: ImpactResult
    recommendation: Recommendation
    warnings: list[ZoneWarning]


def overlay_shape(shape: AreaShape, context: ZoneContext) -> Footprint:
    """분석 격자(수면 포함)와 겹치지 않으면 `zone_outside_study_area`, 수면에만 겹치면
    `zone_not_analyzable`(422)이다.
    """
    inside = context.cells.index.overlaps(shape.polygon)
    water = context.water.overlaps(shape.polygon)
    if not inside.indices.size:
        raise errors.not_analyzable() if water.indices.size else errors.outside_study_area()

    outside = shape.area_m2 - inside.total_m2 - water.total_m2
    if outside < AREA_NOISE_M2:
        outside = 0.0
    return Footprint(shape=shape, inside=inside, excluded_m2=water.total_m2, outside_m2=outside)


def zone_info(name: str, footprint: Footprint) -> ZoneInfo:
    """응답에 싣는 도형의 크기와 자리."""
    shape = footprint.shape
    lon, lat = shape.center
    return ZoneInfo(
        name=name,
        area_m2=display_measure(shape.area_m2),
        perimeter_m=display_measure(shape.perimeter_m),
        center=LonLat(lon=lon, lat=lat),
        bounds=shape.bounds,
        analyzed_area_m2=display_measure(footprint.analyzed_m2),
        excluded_area_m2=display_measure(footprint.excluded_m2),
        outside_area_m2=display_measure(footprint.outside_m2),
        cell_count=int(footprint.inside.indices.size),
    )


def measure(
    footprint: Footprint, context: ZoneContext, *, buffer_m: int, wording: ZoneTexts
) -> Measurement:
    return Measurement(
        footprint=footprint,
        summary=inside_summary(context, footprint.inside, wording),
        heritage=analyze_heritage(context.heritage, footprint.shape.polygon, buffer_m=buffer_m),
    )


def surroundings_of(
    shape: AreaShape, context: ZoneContext, *, buffer_m: int, wording: ZoneTexts
) -> SurroundingsSummary:
    """도형 바깥 `buffer_m` 띠의 요약."""
    zone = shape.polygon
    around = context.cells.index.overlaps(zone.buffer(buffer_m).difference(zone))
    return surroundings_summary(context, around, buffer_m=buffer_m, wording=wording)


def assess(
    measurement: Measurement,
    conditions: DevelopmentConditions,
    context: ZoneContext,
    wording: ZoneTexts,
) -> Assessment:
    footprint, summary, heritage = (
        measurement.footprint,
        measurement.summary,
        measurement.heritage,
    )
    matching = _condition_areas(context, footprint.inside)
    impact = assess_impact(
        conditions, land_m2=summary.area_m2, high_risk_m2=shown_high_risk_m2(summary)
    )
    recommendation = recommend(
        overlapping=heritage.overlapping,
        risk_classes=summary.risk.classes,
        analyzed_m2=footprint.analyzed_m2,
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
    )
    warnings = build_warnings(
        zone_area_m2=footprint.shape.area_m2,
        analyzed_m2=footprint.analyzed_m2,
        water_m2=footprint.excluded_m2,
        outside_m2=footprint.outside_m2,
        excess=impact.excess,
        nearest_distance_m=heritage.nearest_distance_m,
        wording=wording,
    )
    return Assessment(impact=impact, recommendation=recommendation, warnings=warnings)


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
    wording = wording_for(language)
    footprint = overlay_shape(shape, context)
    measurement = measure(footprint, context, buffer_m=buffer_m, wording=wording)
    assessment = assess(measurement, conditions, context, wording)
    heritage = measurement.heritage

    return ZoneAnalysis(
        analysis=context.analysis,
        analyzed_at=now.astimezone(UTC),
        zone=zone_info(name, footprint),
        inside=measurement.summary,
        surroundings=surroundings_of(shape, context, buffer_m=buffer_m, wording=wording),
        heritage=heritage.summary,
        terrain=terrain_summaries(context, footprint.inside, wording),
        impact=assessment.impact.summary,
        checks=build_checks(
            area_m2=shape.area_m2,
            overlapping=heritage.overlapping,
            sites=heritage.sites,
            wording=wording,
        ),
        recommendation=assessment.recommendation,
        warnings=assessment.warnings,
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
