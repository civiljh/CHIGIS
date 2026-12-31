"""개발 대안 분석 (ADR-0019). 파일, 네트워크, 시계를 직접 쓰지 않는다.

구역마다 검사해 EPSG:5179 도형으로 바꾸고 따로 잰 뒤, 그 도형들을 합친 모양 하나로 내부·주변·
유산·지형·확인 사항·주의를 계산한다. 재는 일은 구역 분석과 같은 함수(`zone.analyze`)로 하며,
구역이 하나면 합치지 않고 그 구역의 결과를 그대로 쓴다. 굴착 면적과 의견은 구역마다의 결과를
모은다. 구역의 좌표와 이름은 로그에 남기지 않으므로 이 패키지는 로그를 쓰지 않는다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon

from chigis.alternatives import errors, texts, texts_en
from chigis.alternatives.models import (
    AlternativeAnalysis,
    AlternativeImpact,
    AlternativeInfo,
    AlternativeOpinion,
    AlternativeRequest,
    AlternativeWarning,
    AlternativeZoneRequest,
    AlternativeZoneSummary,
)
from chigis.alternatives.texts import AlternativeTexts
from chigis.display import display_measure
from chigis.errors import AppError
from chigis.i18n.language import Language
from chigis.zone.analyze import (
    Assessment,
    Footprint,
    Measurement,
    assess,
    measure,
    overlay_shape,
    shown_high_risk_m2,
    surroundings_of,
    wording_for,
    zone_info,
)
from chigis.zone.checks import AREA_THRESHOLD_M2, build_checks
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import (
    AREA_NOISE_M2,
    MAX_AREA_M2,
    MAX_BOUNDARY_DEG,
    MAX_VERTICES,
    AreaShape,
    ZoneShape,
    build_zone_shape,
    shape_of,
)
from chigis.zone.heritage import HeritageResult
from chigis.zone.impact import avoidable_by_layout
from chigis.zone.models import (
    DevelopmentConditions,
    ExcavationRange,
    PolygonGeometry,
    ZoneCheck,
)
from chigis.zone.notices import build_warnings
from chigis.zone.recommendation import PRIORITY, high_risk_percent
from chigis.zone.stats import terrain_summaries
from chigis.zone.texts import LAW_CHECKED_ON

# 구역마다 따로 투영하므로, 변을 맞댄 두 구역을 합치면 0.1mm 안팎의 틈이 남아 둘레가 부풀 수 있다.
# 합친 뒤 이만큼(m) 넓혔다가 같은 만큼 줄인다. 그래서 1cm보다 좁은 틈은 메운 것으로 본다.
SEAM_M: Final = 0.005
# 손으로 그린 구역 10개는 겹쳐도 수천 점이고, 2만 점의 닫기는 0.2초쯤이다. 넘으면 거절한다.
MAX_MERGED_POINTS: Final = 20_000
# 겹친 면적(0.1㎡ 단위)이 이보다 넓으면 알린다.
_OVERLAP_NOTICE_TENTHS: Final = 10

_WORDING: Final[Mapping[Language, AlternativeTexts]] = {"ko": texts, "en": texts_en}


@dataclass(frozen=True)
class ZoneInput:
    """EPSG:5179로 바꾼 구역 하나와 그 개발 조건."""

    name: str
    shape: ZoneShape
    conditions: DevelopmentConditions


@dataclass(frozen=True)
class _Placed:
    """분석 격자에 겹친 구역 하나."""

    name: str
    conditions: DevelopmentConditions
    footprint: Footprint


@dataclass(frozen=True)
class _Zone:
    """구역 하나를 구역 분석과 똑같이 잰 결과."""

    name: str
    measurement: Measurement
    assessment: Assessment


def _tenths(value: float) -> int:
    """응답에 보이는 값(소수 첫째 자리)을 0.1 단위의 정수로."""
    return round(value * 10)


def _boundary_totals(geometry: PolygonGeometry) -> tuple[int, float]:
    """요청의 좌표 그대로 센 꼭짓점 수와 선의 길이(도). 도형을 만들지 않는다."""
    vertices, length = 0, 0.0
    for ring in geometry.coordinates:
        vertices += max(len(ring) - 1, 0)
        if len(ring) > 1:
            steps = np.diff(np.asarray(ring, dtype=np.float64), axis=0)
            length += float(np.hypot(steps[:, 0], steps[:, 1]).sum())
    return vertices, length


def _check_totals(zones: Sequence[AlternativeZoneRequest]) -> None:
    """대안 전체의 꼭짓점 수와 선의 길이를 좌표를 바꾸거나 합치기 전에 본다.

    구역 하나만으로 한도를 넘으면 그 구역의 검사가 낼 오류(`zone_index`)가 더 알기 쉬우므로
    거기서 멈춘다. 그 앞까지의 합은 한도 안이다.
    """
    vertices, length = 0, 0.0
    for zone in zones:
        own_vertices, own_length = _boundary_totals(zone.geometry)
        if own_vertices > MAX_VERTICES or own_length > MAX_BOUNDARY_DEG:
            return
        vertices += own_vertices
        length += own_length
        if vertices > MAX_VERTICES or length > MAX_BOUNDARY_DEG:
            raise errors.too_complex()


def _merge(shapes: Sequence[AreaShape]) -> AreaShape:
    """구역들을 합친 모양. 하나면 그 도형을 그대로 쓴다."""
    if len(shapes) == 1:
        return shapes[0]
    union = shapely.union_all([shape.polygon for shape in shapes])
    if shapely.get_num_coordinates(union) > MAX_MERGED_POINTS:
        raise errors.too_fragmented()
    merged = union.buffer(SEAM_M, join_style="mitre").buffer(-SEAM_M, join_style="mitre")
    if not isinstance(merged, Polygon | MultiPolygon):
        raise TypeError("구역을 합친 모양이 면이 아닙니다.")
    west, south, east, north = zip(*(shape.bounds for shape in shapes), strict=True)
    return shape_of(merged, (min(west), min(south), max(east), max(north)))


def _overlay(index: int, shape: ZoneShape, context: ZoneContext) -> Footprint:
    try:
        return overlay_shape(shape, context)
    except AppError as error:
        raise errors.of_zone(error, index) from error


def _zone_summary(index: int, zone: _Zone) -> AlternativeZoneSummary:
    summary = zone.measurement.summary
    info = zone_info(zone.name, zone.measurement.footprint)
    return AlternativeZoneSummary(
        index=index,
        name=zone.name,
        area_m2=info.area_m2,
        analyzed_area_m2=info.analyzed_area_m2,
        risk_mean=summary.risk.mean,
        risk_max=summary.risk.max,
        high_risk_percent=high_risk_percent(summary.risk.classes),
        confidence_mean=summary.confidence.mean,
        uncertainty_mean=summary.uncertainty.mean,
        heritage_overlap_count=len(zone.measurement.heritage.overlapping),
        recommendation=zone.assessment.recommendation,
        impact=zone.assessment.impact.summary,
        warnings=zone.assessment.warnings,
    )


def _impact(zones: Sequence[_Zone], *, land_m2: float, high_risk_m2: float) -> AlternativeImpact:
    """구역마다의 굴착 결과를 모은다(ADR-0019 결정 2).

    `land_m2`와 `high_risk_m2`는 합친 모양의 분석한 육지와 '높음' 이상 면적이다. 모두 응답에
    보이는 값으로 계산한다.
    """
    parts = [zone.assessment.impact.summary for zone in zones]
    land, high = _tenths(land_m2), _tenths(high_risk_m2)
    excavation = min(sum(_tenths(p.excavation_area_m2) for p in parts), land)
    # 겹쳐서 두 번 넘게 센 육지. 구역마다 '높음'에서 반드시 파는 면적도 이만큼까지 겹칠 수 있다.
    doubled = max(0, sum(_tenths(z.measurement.summary.area_m2) for z in zones) - land)
    minimums = [_tenths(p.excavation_in_high_risk_m2.min) for p in parts]
    maximum = min(sum(_tenths(p.excavation_in_high_risk_m2.max) for p in parts), high, excavation)
    minimum = min(max(*minimums, sum(minimums) - doubled, 0), maximum)
    volumes = [p.excavation_volume_m3 for p in parts if p.excavation_volume_m3 is not None]
    return AlternativeImpact(
        excavation_area_m2=excavation / 10,
        zones_assumed=sum(p.excavation_area_assumed for p in parts),
        excavation_volume_m3=sum(_tenths(v) for v in volumes) / 10 if volumes else None,
        zones_without_depth=len(parts) - len(volumes),
        high_risk_area_m2=high / 10,
        excavation_in_high_risk_m2=ExcavationRange(min=minimum / 10, max=maximum / 10),
        avoidable_by_layout=avoidable_by_layout(high / 10, minimum / 10),
    )


def _opinion(zones: Sequence[_Zone]) -> AlternativeOpinion:
    """구역마다의 의견 가운데 가장 앞선 것(ADR-0019 결정 3). 합친 비율로 새로 정하지 않는다."""
    keys = [zone.assessment.recommendation.key for zone in zones]
    key = next(key for key in PRIORITY if key in keys)
    indexes = [index for index, own in enumerate(keys) if own == key]
    return AlternativeOpinion(
        key=key, text=zones[indexes[0]].assessment.recommendation.text, zone_indexes=indexes
    )


def _checks(
    area_m2: float,
    zone_areas: Sequence[float],
    heritage: HeritageResult,
    language: Language,
) -> list[ZoneCheck]:
    """합친 면적과 유산의 확인 사항. 구역이 둘 이상이면 면적 기준의 설명만 대안용으로 바꾼다."""
    checks = build_checks(
        area_m2=area_m2,
        overlapping=heritage.overlapping,
        sites=heritage.sites,
        wording=wording_for(language),
    )
    if len(zone_areas) == 1:
        return checks
    return [
        check.model_copy(
            update={
                "detail": _WORDING[language].merged_area_threshold_detail(
                    area_m2,
                    zone_count=len(zone_areas),
                    may_apply=check.status == "may_apply",
                    each_below=all(area < AREA_THRESHOLD_M2 for area in zone_areas),
                )
            }
        )
        if check.key == "area_threshold"
        else check
        for check in checks
    ]


def _warnings(
    alternative: AlternativeInfo,
    footprint: Footprint,
    *,
    nearest_distance_m: float | None,
    zones_without_depth: int,
    language: Language,
) -> list[AlternativeWarning]:
    """합친 모양의 주의와 대안에만 있는 주의 두 가지(`excavation_exceeds_zone`은 구역마다만)."""
    wording = _WORDING[language]
    several = alternative.zone_count > 1
    shared = [
        AlternativeWarning.model_validate(warning.model_dump())
        for warning in build_warnings(
            zone_area_m2=alternative.area_m2,
            analyzed_m2=footprint.analyzed_m2,
            water_m2=footprint.excluded_m2,
            outside_m2=footprint.outside_m2,
            excess=None,
            nearest_distance_m=nearest_distance_m,
            wording=wording if several else wording_for(language),
        )
    ]
    own: list[AlternativeWarning] = []
    if _tenths(alternative.overlap_area_m2) > _OVERLAP_NOTICE_TENTHS:
        message = wording.warning_zones_overlap(alternative.overlap_area_m2)
        own.append(AlternativeWarning(code="zones_overlap", message=message))
    if 0 < zones_without_depth < alternative.zone_count:
        message = wording.warning_depth_missing(zones_without_depth)
        own.append(AlternativeWarning(code="depth_missing", message=message))
    # 순서: 면적·수면·범위 밖, 겹침, 깊이, 알려진 유산과의 거리
    far = "far_from_known_sites"
    return [
        *(warning for warning in shared if warning.code != far),
        *own,
        *(warning for warning in shared if warning.code == far),
    ]


def _analyze(
    name: str,
    placed: Sequence[_Placed],
    *,
    buffer_m: int,
    context: ZoneContext,
    now: datetime,
    language: Language,
) -> AlternativeAnalysis:
    merged = _merge([item.footprint.shape for item in placed])
    if merged.area_m2 > MAX_AREA_M2 + AREA_NOISE_M2:
        raise errors.too_large()

    wording = wording_for(language)
    zones: list[_Zone] = []
    for item in placed:
        measurement = measure(item.footprint, context, buffer_m=buffer_m, wording=wording)
        assessment = assess(measurement, item.conditions, context, wording)
        zones.append(_Zone(item.name, measurement, assessment))
    if len(zones) == 1:
        whole = zones[0].measurement
    else:
        footprint = overlay_shape(merged, context)
        whole = measure(footprint, context, buffer_m=buffer_m, wording=wording)

    info = zone_info(name, whole.footprint)
    zone_areas = [display_measure(item.footprint.shape.area_m2) for item in placed]
    total = sum(_tenths(area) for area in zone_areas)
    # 구역 면적의 합은 보이는 값끼리 더한다. 겹치지 않았는데 반올림 때문에 합친 면적과 0.1㎡씩
    # 어긋나지 않게 맞추고, 겹친 면적이 음수가 되지 않게 한다.
    overlapped = sum(item.footprint.shape.area_m2 for item in placed) - merged.area_m2
    area = total if overlapped <= AREA_NOISE_M2 else min(_tenths(info.area_m2), total)
    alternative = AlternativeInfo(
        name=name,
        zone_count=len(zones),
        area_m2=area / 10,
        sum_area_m2=total / 10,
        overlap_area_m2=(total - area) / 10,
        perimeter_m=info.perimeter_m,
        center=info.center,
        bounds=info.bounds,
        analyzed_area_m2=info.analyzed_area_m2,
        excluded_area_m2=info.excluded_area_m2,
        outside_area_m2=info.outside_area_m2,
        cell_count=info.cell_count,
    )
    impact = _impact(
        zones,
        land_m2=whole.summary.area_m2,
        high_risk_m2=shown_high_risk_m2(whole.summary),
    )

    return AlternativeAnalysis(
        analysis=context.analysis,
        analyzed_at=now.astimezone(UTC),
        alternative=alternative,
        inside=whole.summary,
        surroundings=surroundings_of(merged, context, buffer_m=buffer_m, wording=wording),
        heritage=whole.heritage.summary,
        terrain=terrain_summaries(context, whole.footprint.inside, wording),
        impact=impact,
        opinion=_opinion(zones),
        checks=_checks(alternative.area_m2, zone_areas, whole.heritage, language),
        zones=[_zone_summary(index, zone) for index, zone in enumerate(zones)],
        warnings=_warnings(
            alternative,
            whole.footprint,
            nearest_distance_m=whole.heritage.nearest_distance_m,
            zones_without_depth=impact.zones_without_depth,
            language=language,
        ),
        limitations=list(context.limitations),
        law_checked_on=LAW_CHECKED_ON,
        source_ids=list(context.source_ids),
    )


def analyze_shapes(
    zones: Sequence[ZoneInput],
    *,
    name: str,
    buffer_m: int,
    context: ZoneContext,
    now: datetime,
    language: Language = "ko",
) -> AlternativeAnalysis:
    """EPSG:5179의 구역들로 대안을 분석한다. `now`에는 시간대가 있어야 한다.

    구역 하나가 분석 격자 밖이거나 수면에만 있으면 구역 분석의 오류에 `zone_index`를 더해 낸다.
    """
    if now.tzinfo is None:
        raise ValueError("now에는 시간대가 있어야 합니다.")
    placed = [
        _Placed(zone.name, zone.conditions, _overlay(index, zone.shape, context))
        for index, zone in enumerate(zones)
    ]
    return _analyze(name, placed, buffer_m=buffer_m, context=context, now=now, language=language)


def analyze_alternative(
    request: AlternativeRequest,
    context: ZoneContext,
    now: datetime,
    language: Language = "ko",
) -> AlternativeAnalysis:
    """요청(경위도 다각형)으로 대안을 분석한다. 문제가 있으면 `AppError`(422).

    대안 전체의 꼭짓점·길이 한도를 먼저 보고, 구역마다 순서대로 검사해 앞선 구역의 오류를 낸다.
    """
    if now.tzinfo is None:
        raise ValueError("now에는 시간대가 있어야 합니다.")
    _check_totals(request.zones)
    placed: list[_Placed] = []
    for index, zone in enumerate(request.zones):
        try:
            shape = build_zone_shape(zone.geometry, context.study_bounds)
        except AppError as error:
            raise errors.of_zone(error, index) from error
        placed.append(_Placed(zone.name, zone.conditions, _overlay(index, shape, context)))
    return _analyze(
        request.name,
        placed,
        buffer_m=request.buffer_m,
        context=context,
        now=now,
        language=language,
    )
