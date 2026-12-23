"""분석 격자 하나의 상세 응답을 만든다(docs/API.md 4장). 파일이나 시계를 쓰지 않는다.

점수는 `display_score`로 버리고 거리·비율·피처 값은 `display_measure`로 반올림한다. 등급과
구간은 반올림하기 전 저장된 값(float32)으로 정한다. 경계값은 위 구간에 속한다.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np

from chigis.api.cell_schemas import (
    CellHeritageOut,
    CellResponse,
    CellWarningOut,
    ComponentOut,
    ConfidenceOut,
    DeductionOut,
    EnvironmentComponentOut,
    FactorOut,
    GradeOut,
    HeritageOut,
    MissingInputOut,
    NearestHeritageOut,
    PointOut,
    PolygonOut,
    ProximityComponentOut,
    RiskOut,
    RuleComponentOut,
    RuleSourceOut,
    ScoreOut,
    TerrainOut,
    TypeOut,
)
from chigis.display import display_measure, display_score
from chigis.geo.crs import analysis_to_lonlat_array
from chigis.store import AnalysisSnapshot, CellHeritage, CellRecord, HeritageMatch
from chigis.store.documents import HeritageTypeInfo, ModelDocument
from chigis.zone.context import MetricKey
from chigis.zone.geometry import COORDINATE_DECIMALS
from chigis.zone.models import HERITAGE_TYPE_KEYS, ClassDefinition, HeritageTypeKey
from chigis.zone.notices import FAR_FROM_SITES_M

FAR_FROM_KNOWN_SITES_MESSAGE: Final = (
    "3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 이런 곳에서는 "
    "낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 확인하세요."
)


def _classes(model: ModelDocument, key: MetricKey) -> list[ClassDefinition]:
    return next(metric.classes for metric in model.metrics if metric.key == key)


def _labelled(score: np.float32, level: int, classes: Sequence[ClassDefinition]) -> ScoreOut:
    return ScoreOut(score=display_score(score), level=level, label=classes[level - 1].label)


def _bin_index(value: np.float32, edges: Sequence[float]) -> int:
    """값이 속한 구간 번호(0부터). 분석과 같이 경계값은 위쪽 구간이다."""
    return int(np.searchsorted(np.asarray(edges, dtype=np.float64), np.float64(value), "right"))


def _optional_percent(value: float | None) -> float | None:
    return None if value is None else display_measure(value)


def _factors(cell: CellRecord, item: HeritageTypeInfo) -> list[FactorOut]:
    result = []
    for factor in item.environment_factors or []:
        value = cell.features[factor.feature]
        chosen = factor.bins[_bin_index(value, factor.edges)]
        result.append(
            FactorOut(
                feature=factor.feature,
                name=factor.name,
                value=display_measure(float(value)),
                unit=factor.unit,
                range_min=chosen.range_min,
                range_max=chosen.range_max,
                site_percent=_optional_percent(chosen.site_percent),
                area_percent=_optional_percent(chosen.area_percent),
            )
        )
    return result


def _grades(cell: CellRecord, model: ModelDocument) -> list[GradeOut]:
    result = []
    for rule in model.rule.features:
        value = cell.features[rule.feature]
        result.append(
            GradeOut(
                feature=rule.feature,
                name=rule.name,
                value=display_measure(float(value)),
                unit=rule.unit,
                grade=rule.grades[_bin_index(value, rule.edges)],
            )
        )
    return result


def _components(
    cell: CellRecord, model: ModelDocument, item: HeritageTypeInfo
) -> list[ComponentOut]:
    names = {component.key: component.name for component in model.components}
    result: list[ComponentOut] = []
    for part in item.components:  # 모델이 쓰는 요소만 싣는다
        score = display_score(cell.component_scores[(item.key, part)])
        if part == "environment":
            result.append(
                EnvironmentComponentOut(
                    key=part, name=names[part], score=score, factors=_factors(cell, item)
                )
            )
        elif part == "proximity":
            result.append(
                ProximityComponentOut(
                    key=part,
                    name=names[part],
                    score=score,
                    nearest_site_m=display_measure(float(cell.nearest_m[item.key])),
                    decay_m=item.decay_m,
                )
            )
        else:
            source = model.rule.source
            result.append(
                RuleComponentOut(
                    key=part,
                    name=names[part],
                    score=score,
                    grades=_grades(cell, model),
                    source=RuleSourceOut(title=source.title, url=source.url),
                )
            )
    return result


def type_order(cell: CellRecord) -> list[HeritageTypeKey]:
    """저장한 원점수가 높은 순서. 같으면 유형 순서(분석의 dominant_type과 같은 규칙)."""
    return sorted(HERITAGE_TYPE_KEYS, key=lambda kind: -float(cell.type_scores[kind]))


def _types(cell: CellRecord, model: ModelDocument) -> list[TypeOut]:
    classes = _classes(model, "risk")
    boundaries = [definition.min for definition in classes[1:]]
    info = {item.key: item for item in model.heritage_types}
    result = []
    for kind in type_order(cell):
        item = info[kind]
        score = cell.type_scores[kind]
        level = _bin_index(score, boundaries) + 1
        result.append(
            TypeOut(
                key=kind,
                name=item.name,
                score=display_score(score),
                level=level,
                label=classes[level - 1].label,
                site_count=item.site_count,
                small_sample=item.small_sample,
                components=_components(cell, model, item),
            )
        )
    return result


def deduction_items(cell: CellRecord, model: ModelDocument) -> list[DeductionOut]:
    """시 전체 감점 다음에 격자별 감점. 합은 `100 − 신뢰도`와 같다."""
    city = [
        DeductionOut(key=d.key, label=d.label, points=d.points, scope="city")
        for d in model.confidence.city_deductions
    ]
    # 저장한 감점은 0.1 단위라 가장 가까운 0.1로 되돌리면 합이 100 − 신뢰도와 정확히 같다.
    per_cell = [
        DeductionOut(
            key=d.key,
            label=d.label,
            points=round(float(cell.deductions[d.key]) * 10) / 10,
            scope="cell",
        )
        for d in model.confidence.cell_deductions
    ]
    return city + per_cell


def _heritage_item(match: HeritageMatch) -> HeritageOut:
    return HeritageOut(
        code=match.code,
        name=match.name,
        designation=match.designation,
        zone=match.zone,
        type=match.type,
        era=match.era,
    )


def _heritage(found: CellHeritage) -> CellHeritageOut:
    nearest = None
    if found.nearest is not None:
        match = found.nearest.match
        nearest = NearestHeritageOut(
            **_heritage_item(match).model_dump(),
            distance_m=display_measure(found.nearest.distance_m),
        )
    return CellHeritageOut(overlaps=[_heritage_item(m) for m in found.overlaps], nearest=nearest)


def _warnings(found: CellHeritage) -> list[CellWarningOut]:
    # 반올림하기 전 거리로 판단한다. 구역이 하나도 없어도 가까운 유산이 없는 것이다.
    if found.nearest is not None and found.nearest.distance_m <= FAR_FROM_SITES_M:
        return []
    return [CellWarningOut(code="far_from_known_sites", message=FAR_FROM_KNOWN_SITES_MESSAGE)]


def _geometry(cell: CellRecord) -> tuple[PointOut, PolygonOut]:
    """격자 중심과 반시계 방향으로 닫힌 네 모서리(경도, 위도)."""
    west, south, east, north = cell.polygon.bounds
    easting = [west, east, east, west, west, cell.center.x]
    northing = [south, south, north, north, south, cell.center.y]
    lon, lat = analysis_to_lonlat_array(np.array(easting), np.array(northing))
    points = [
        (round(float(x), COORDINATE_DECIMALS), round(float(y), COORDINATE_DECIMALS))
        for x, y in zip(lon, lat, strict=True)
    ]
    center = PointOut(lon=points[-1][0], lat=points[-1][1])
    return center, PolygonOut(type="Polygon", coordinates=[points[:-1]])


def build_cell_response(snapshot: AnalysisSnapshot, cell: CellRecord) -> CellResponse:
    model = snapshot.model
    found = snapshot.heritage_around(cell)
    center, polygon = _geometry(cell)
    risk = _labelled(cell.risk_score, cell.risk_level, _classes(model, "risk"))
    confidence = _labelled(
        cell.confidence_score, cell.confidence_level, _classes(model, "confidence")
    )
    return CellResponse(
        cell_id=cell.cell_id,
        analysis=snapshot.analysis,
        center=center,
        polygon=polygon,
        risk=RiskOut(**risk.model_dump(), dominant_type=cell.dominant_type),
        # 환경 유사도는 네 번째 지표가 아니어서 위험도의 등급 이름과 경계를 쓴다.
        environment=_labelled(
            cell.environment_score, cell.environment_level, _classes(model, "risk")
        ),
        confidence=ConfidenceOut(
            **confidence.model_dump(), deductions=deduction_items(cell, model)
        ),
        uncertainty=_labelled(
            cell.uncertainty_score, cell.uncertainty_level, _classes(model, "uncertainty")
        ),
        types=_types(cell, model),
        terrain=[
            TerrainOut(
                key=item.key,
                name=item.name,
                value=display_measure(float(cell.features[item.key])),
                unit=item.unit,
                source_id=item.source_id,
            )
            for item in model.terrain
        ],
        missing_inputs=[MissingInputOut(key=m.key, name=m.name) for m in model.missing_inputs],
        heritage=_heritage(found),
        warnings=_warnings(found),
        limitations=list(model.limitations),
        source_ids=list(model.source_ids),
    )
