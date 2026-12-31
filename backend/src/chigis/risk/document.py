"""`risk_model.json`의 내용. 서버는 이 파일과 risk.parquet만으로 API.md 3·4장의 응답을 만든다.

격자마다 다른 값은 parquet에 있고, 모든 격자에 같은 것(이름, 등급 경계, 구간 표, 감점 규칙, 유산
분류, 한계 문구)은 여기에 있다. 숫자가 아닌 값(NaN)은 `null`로 적는다.
"""

from collections.abc import Mapping
from typing import Any, Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.geo.crs import ANALYSIS_CRS, analysis_to_lonlat_array
from chigis.geo.features import FEATURE_DEFINITIONS, FeatureStatus
from chigis.risk.analysis import RiskOptions, RiskResult
from chigis.risk.environment import FeatureTable
from chigis.risk.heritage_types import TYPE_COMPONENTS, TYPE_NAMES, TYPE_ORDER
from chigis.risk.inputs import SOURCE_IDS, RiskInputs
from chigis.risk.levels import METRICS, RISK, classes, levels_of
from chigis.risk.params import (
    ALPHA,
    ALPHA_RANGE,
    APART_DISTANCE_M,
    BLOCK_SIZE_M,
    BOOTSTRAP_RUNS,
    BUILT_LABEL,
    BUILT_POINTS_AT_FULL,
    CELL_SIZE_M,
    CITY_DEDUCTIONS,
    CLUSTER_RADIUS_M,
    COMPONENT_DESCRIPTIONS,
    COMPONENT_NAMES,
    COMPONENT_ORDER,
    CONFIDENCE_START,
    DATA_STATUS,
    DECAY_M,
    DECAY_RANGE_M,
    DETAILED_BUFFERS_M,
    DIRICHLET_CONCENTRATION,
    DISTANCE_FREE_M,
    DISTANCE_FULL_M,
    DISTANCE_LABEL,
    DISTANCE_POINTS_AT_FULL,
    ENVIRONMENT_FEATURES,
    FAR_DISTANCES_M,
    INTERVAL_PERCENT,
    MIN_SAMPLE_FOR_ENVIRONMENT,
    MODEL_VERSION,
    RANDOM_SEED,
    REPRESENTATIVE_BUFFER_M,
    REPRESENTATIVE_YEAR,
    RULE_FEATURES,
    RULE_SOURCE_CITATION,
    RULE_SOURCE_TITLE,
    RULE_SOURCE_URL,
    SPREAD_HIGH_PERCENT,
    SPREAD_LOW_PERCENT,
    TOP_AREA_PERCENTS,
    TREE_LABEL,
    TREE_POINTS_AT_FULL,
    VALIDATION_BUFFERS_M,
    YEAR_CUTOFFS,
    Component,
)
from chigis.risk.percentile import percentile_rank
from chigis.risk.sites import (
    EXCLUSION_TEXT,
    ExcludedReason,
    classification_table,
    crowding_weights,
)

ENVIRONMENT_NAME: Final = "종합 환경 유사도"
ENVIRONMENT_DESCRIPTION: Final = (
    "위험도 가운데 지형 조건만 따로 본 상대 순위다. 알려진 유산과의 거리는 쓰지 않는다. "
    "알려진 유산에서 먼 곳을 볼 때 위험도와 함께 본다. 네 번째 지표가 아니다."
)
# 격자 상세에 지형으로 보여 주는 피처(환경 요소가 쓰는 네 개)
TERRAIN_NAMES: Final = {feature.name: feature.label for feature in ENVIRONMENT_FEATURES}
MISSING_INPUT_NAMES: Final = {
    "geology": "지질",
    "soil": "토양",
    "historical_waterways": "과거 수계",
    "historic_roads": "옛길",
    "historical_maps": "과거 지도",
    "survey_history": "지표·발굴조사 이력",
}
KNOWN_SITE_NOTE: Final = (
    "계산에 쓴 유산이 지금 어느 등급에 있는지 보여 줄 뿐이며 검증이 아니다(같은 유산으로 계산했다)."
)
# 화면과 보고서에 그대로 보이는 한계 문구. `{city}` 자리에는 지금 도시의 이름이 들어간다.
LIMITATIONS: Final = (
    "위험도는 {city} 안에서의 상대 순위이며 유적 발견 확률이나 정확도가 아니다.",
    "점수가 낮다고 유적이 없다는 뜻은 아니다. 조사되지 않았거나 근거 자료가 부족할 수 있다.",
    "위험도의 높은 등급은 대부분 알려진 유산과의 거리에서 나온다. 알려진 유산에서 3km 넘게 "
    "떨어진 곳에서는 위험도가 낮게 나올 수 있으므로 환경 유사도를 함께 확인해야 한다.",
    "근거로 쓴 유산은 모두 이미 지정된 것이라 탑·왕릉·사찰에 치우치며 땅속 생활유적을 대표하지 "
    "않는다.",
    "지표·발굴조사 이력과 지질·토양 자료가 없고, 과거 지도와 옛길은 계산에 반영하지 않았다.",
    "표고 자료는 약 30m 해상도이고 나무와 건물 높이를 포함한다. 격자 100m는 계산 단위이며 위치 "
    "정확도를 뜻하지 않는다.",
    "입지 규칙은 이웃한 울산의 선사 생활유적 연구에서 가져온 것으로 신라 유산에 맞춘 규칙이 "
    "아니며, 지정유산으로는 효과를 확인하지 못했다.",
    "검증은 구조를 고를 때 쓴 지정유산으로 한 것이라 독립된 검증이 아니며, 지정되지 않은 유적을 "
    "얼마나 잘 찾는지는 알 수 없다.",
    "예측 불확실성은 모형의 가정을 바꿨을 때 순위가 흔들리는 폭만 나타낸다. 자료에 없는 유산 "
    "때문에 생기는 불확실성은 담지 못한다.",
    "데이터 신뢰도와 위험도는 둘 다 알려진 유산까지의 거리를 쓰므로 함께 높아지는 경향이 있다.",
    "조사 우선순위를 돕는 참고 자료다. 인허가·보존·법적 판단은 관계 기관과 전문가가 한다.",
)
_QUANTILES: Final = (0, 5, 25, 50, 75, 95, 100)


def parameters(options: RiskOptions) -> dict[str, Any]:
    """결과에 영향을 주는 모든 매개변수. 분석 ID와 risk_model.json이 같은 것을 쓴다."""
    return {
        "cell_size_m": CELL_SIZE_M,
        "cluster_radius_m": CLUSTER_RADIUS_M,
        "decay_m": DECAY_M,
        "alpha": ALPHA,
        "min_sample_for_environment": MIN_SAMPLE_FOR_ENVIRONMENT,
        "environment_features": [
            {"feature": f.name, "edges": list(f.edges)} for f in ENVIRONMENT_FEATURES
        ],
        "rule_features": [
            {"feature": f.name, "edges": list(f.edges), "grades": list(f.grades)}
            for f in RULE_FEATURES
        ],
        "type_components": {
            kind.value: [c.value for c in TYPE_COMPONENTS[kind]] for kind in TYPE_ORDER
        },
        "confidence": {
            "start": CONFIDENCE_START,
            "city_deductions": {key: points for key, _, points in CITY_DEDUCTIONS},
            "tree_points_at_full": TREE_POINTS_AT_FULL,
            "built_points_at_full": BUILT_POINTS_AT_FULL,
            "distance_free_m": DISTANCE_FREE_M,
            "distance_full_m": DISTANCE_FULL_M,
            "distance_points_at_full": DISTANCE_POINTS_AT_FULL,
        },
        "level_bounds": {metric.key: list(metric.bounds) for metric in METRICS},
        "uncertainty": {
            "runs": options.uncertainty_runs,
            "seed": RANDOM_SEED,
            "dirichlet_concentration": list(DIRICHLET_CONCENTRATION),
            "decay_range_m": list(DECAY_RANGE_M),
            "alpha_range": list(ALPHA_RANGE),
            "spread_percentiles": [SPREAD_LOW_PERCENT, SPREAD_HIGH_PERCENT],
        },
        "validation": {
            "enabled": options.validate,
            "block_size_m": BLOCK_SIZE_M,
            "buffers_m": list(VALIDATION_BUFFERS_M),
            "detailed_buffers_m": list(DETAILED_BUFFERS_M),
            "representative_buffer_m": REPRESENTATIVE_BUFFER_M,
            "top_area_percents": list(TOP_AREA_PERCENTS),
            "bootstrap_runs": BOOTSTRAP_RUNS,
            "interval_percent": INTERVAL_PERCENT,
            "seed": RANDOM_SEED,
            "year_cutoffs": list(YEAR_CUTOFFS),
            "representative_year": REPRESENTATIVE_YEAR,
            "apart_distance_m": APART_DISTANCE_M,
        },
    }


def _number(value: float, digits: int = 6) -> float | None:
    number = float(value)
    return round(number, digits) + 0.0 if np.isfinite(number) else None


def _study_area(boundary: BaseGeometry, cell_count: int) -> dict[str, Any]:
    coordinates = shapely.get_coordinates(boundary)
    lon, lat = analysis_to_lonlat_array(coordinates[:, 0], coordinates[:, 1])
    bounds = [lon.min(), lat.min(), lon.max(), lat.max()]
    return {
        "name": region.current().names.ko,
        "bounds": [_number(v) for v in bounds],
        "land_area_m2": cell_count * CELL_SIZE_M**2,
    }


def _source_of(feature: str) -> str | None:
    return next(d.source_dataset for d in FEATURE_DEFINITIONS if d.name == feature)


def _bins(edges: tuple[float, ...]) -> list[tuple[float | None, float | None]]:
    """구간의 (아래 경계, 위 경계). 아래 경계는 구간에 포함하고 위 경계는 포함하지 않는다."""
    lower: list[float | None] = [None, *edges]
    upper: list[float | None] = [*edges, None]
    return list(zip(lower, upper, strict=True))


def _environment_factor(table: FeatureTable) -> dict[str, Any]:
    feature = table.feature
    return {
        "feature": feature.name,
        "name": feature.label,
        "unit": feature.unit,
        "source_id": _source_of(feature.name),
        "edges": list(feature.edges),
        "boundary": "upper",  # 값이 경계 이상이면 위 구간
        "bins": [
            {
                "range_min": low,
                "range_max": high,
                "area_percent": _number(100 * table.area_fraction[number]),
                "site_percent": _number(100 * table.site_fraction[number]),
                "value": _number(table.value[number]),
            }
            for number, (low, high) in enumerate(_bins(feature.edges))
        ],
    }


def _heritage_types(result: RiskResult) -> list[dict[str, Any]]:
    sizes = result.selection.sites.type_sizes()
    total = sum(part.effective for part in result.parts.values())
    types: list[dict[str, Any]] = []
    for kind in TYPE_ORDER:
        part = result.parts[kind]
        types.append(
            {
                "key": kind.value,
                "name": TYPE_NAMES[kind],
                "site_count": sizes[kind],
                "effective_site_count": _number(part.effective),
                "weight": _number(part.effective / total),
                "components": [c.value for c in result.scoring.components[kind]],
                "small_sample": sizes[kind] < MIN_SAMPLE_FOR_ENVIRONMENT,
                "decay_m": DECAY_M,
                "environment_factors": None
                if part.tables is None
                else [_environment_factor(table) for table in part.tables],
            }
        )
    return types


def _rule(result: RiskResult) -> dict[str, Any]:
    return {
        "types": [
            kind.value for kind in TYPE_ORDER if Component.RULE in result.scoring.components[kind]
        ],
        "description": COMPONENT_DESCRIPTIONS[Component.RULE],
        "boundary": "upper",
        "boundary_note": (
            "값이 경계 이상이면 위 구간이다(반올림하기 전 값으로 나눈다). 연구의 경사 등급 빈틈"
            "(5.7–5.8°)은 5.75°로 채웠다."
        ),
        "score": "세 등급의 합에서 3을 빼고 12로 나눈 값의 백분위",
        "features": [
            {
                "feature": f.name,
                "name": f.label,
                "unit": f.unit,
                "source_id": _source_of(f.name),
                "edges": list(f.edges),
                "grades": list(f.grades),
                "bins": [
                    {"range_min": low, "range_max": high, "grade": grade}
                    for (low, high), grade in zip(_bins(f.edges), f.grades, strict=True)
                ],
            }
            for f in RULE_FEATURES
        ],
        "source": {
            "title": RULE_SOURCE_TITLE,
            "url": RULE_SOURCE_URL,
            "citation": RULE_SOURCE_CITATION,
        },
    }


def _confidence() -> dict[str, Any]:
    cell = (
        ("tree", TREE_LABEL, "deduct_tree", TREE_POINTS_AT_FULL, "산림(수목) 비율 × 20"),
        ("built", BUILT_LABEL, "deduct_built", BUILT_POINTS_AT_FULL, "시가지 비율 × 10"),
        (
            "distance",
            DISTANCE_LABEL,
            "deduct_distance",
            DISTANCE_POINTS_AT_FULL,
            "분석에 쓴 유산까지 1km 이내 0점, 5km 이상 20점, 그 사이는 거리에 비례",
        ),
    )
    return {
        "start": CONFIDENCE_START,
        "note": (
            "감점 폭은 측정값이 아니라 공개한 판단 규칙이다. 격자별 감점은 0.1점 단위로 "
            "반올림한 뒤 뺀다."
        ),
        "city_deductions": [
            {"key": key, "label": label, "points": points, "scope": "city"}
            for key, label, points in CITY_DEDUCTIONS
        ],
        "cell_deductions": [
            {
                "key": key,
                "label": label,
                "scope": "cell",
                "column": column,
                "max_points": points,
                "rule": rule,
            }
            for key, label, column, points, rule in cell
        ],
    }


def _environment(result: RiskResult) -> dict[str, Any]:
    return {
        "key": "environment",
        "name": ENVIRONMENT_NAME,
        "description": ENVIRONMENT_DESCRIPTION,
        "is_metric": False,
        "column": "environment_score",
        "level_column": "environment_level",
        "classes": classes(RISK),
        "types": [
            kind.value
            for kind in TYPE_ORDER
            if Component.ENVIRONMENT in result.scoring.components[kind]
        ],
    }


def _terrain() -> list[dict[str, Any]]:
    return [
        {
            "key": d.name,
            "name": TERRAIN_NAMES[d.name],
            "unit": d.unit,
            "source_id": d.source_dataset,
            "description": d.description,
        }
        for d in FEATURE_DEFINITIONS
        if d.name in TERRAIN_NAMES
    ]


def _missing_inputs() -> list[dict[str, str]]:
    return [
        {"key": d.name, "name": MISSING_INPUT_NAMES[d.name]}
        for d in FEATURE_DEFINITIONS
        if d.status is FeatureStatus.MISSING
    ]


def _sites(result: RiskResult) -> list[dict[str, Any]]:
    used = result.selection.sites
    weights = dict(
        zip(used.codes, crowding_weights(np.ones(len(used)), used.adjacency), strict=True)
    )
    return [
        {
            "code": record.code,
            "type": None if record.type is None else record.type.value,
            "weight": _number(weights[record.code]) if record.code in weights else None,
            "used": record.code in weights,
            "excluded_reason": None
            if record.excluded_reason is None
            else record.excluded_reason.value,
            "designated_year": record.designated_year,
        }
        for record in sorted(result.selection.records, key=lambda r: r.code)
    ]


def _exclusions(result: RiskResult) -> list[dict[str, Any]]:
    counts = result.selection.excluded_counts()
    return [
        {
            "reason": reason.value,
            "text": EXCLUSION_TEXT[reason],
            "count": counts.get(reason.value, 0),
        }
        for reason in ExcludedReason
    ]


# --- 요약 통계 ----------------------------------------------------------------------------------


def rank_correlations(columns: Mapping[str, NDArray[np.float32]]) -> list[dict[str, Any]]:
    """지표 사이의 순위 상관(Spearman). `columns`는 지표 키 → 점수."""
    pairs = (
        ("risk", "confidence"),
        ("risk", "uncertainty"),
        ("confidence", "uncertainty"),
        ("risk", "environment"),
    )
    ranks = {key: percentile_rank(values) for key, values in columns.items()}
    result: list[dict[str, Any]] = []
    for first, second in pairs:
        a, b = ranks[first], ranks[second]
        constant = np.ptp(a) == 0 or np.ptp(b) == 0
        value = None if constant else _number(np.corrcoef(a, b)[0, 1], 4)
        result.append({"a": first, "b": second, "spearman": value})
    return result


def score_columns(result: RiskResult) -> dict[str, NDArray[np.float32]]:
    return {
        "risk": result.risk,
        "confidence": result.confidence.score,
        "uncertainty": result.uncertainty,
        "environment": result.environment,
    }


def _distribution(scores: NDArray[np.float32], bounds: tuple[float, ...]) -> dict[str, Any]:
    levels = levels_of(scores, bounds)
    shares = np.bincount(levels - 1, minlength=5) / levels.size
    quantiles = np.percentile(scores.astype(np.float64), _QUANTILES)
    return {
        "quantiles": {f"p{q}": _number(v, 4) for q, v in zip(_QUANTILES, quantiles, strict=True)},
        "level_percent": [_number(100 * share, 4) for share in shares],
    }


def _known_site_levels(result: RiskResult) -> list[float | None]:
    """분석에 쓴 유산(한 건 1)이 위험도 등급별로 놓인 비율."""
    sites = result.selection.sites
    levels = levels_of(result.risk, RISK.bounds)
    shares = np.zeros(5)
    for site in range(len(sites)):
        cells, fractions = sites.site_overlap(site)
        shares += np.bincount(levels[cells] - 1, weights=fractions, minlength=5)
    return [_number(100 * share, 4) for share in shares / len(sites)]


def summary(result: RiskResult) -> dict[str, Any]:
    bounds = {metric.key: metric.bounds for metric in METRICS} | {"environment": RISK.bounds}
    return {
        **{
            key: _distribution(values, bounds[key]) for key, values in score_columns(result).items()
        },
        "known_site_level_percent": {
            "note": KNOWN_SITE_NOTE,
            "values": _known_site_levels(result),
        },
        "far_from_sites": [
            {
                "distance_m": distance,
                "cell_percent": _number(100 * np.mean(result.nearest_m > distance), 4),
            }
            for distance in FAR_DISTANCES_M
        ],
    }


def model_document(inputs: RiskInputs, result: RiskResult) -> dict[str, Any]:
    cell_count = len(inputs.cell_ids)
    city = region.current().names.ko
    return {
        "analysis_id": result.analysis_id,
        "model_version": MODEL_VERSION,
        "feature_set_version": inputs.feature_set_version,
        "data_status": DATA_STATUS,
        "study_area": _study_area(inputs.city_boundary, cell_count),
        "grid": {"cell_size_m": CELL_SIZE_M, "crs": ANALYSIS_CRS, "cell_count": cell_count},
        "metrics": [
            {
                "key": metric.key,
                "name": metric.name,
                "description": metric.description,
                "column": metric.column,
                "level_column": metric.level_column,
                "classes": classes(metric),
            }
            for metric in METRICS
        ],
        "environment": _environment(result),
        "components": [
            {
                "key": component.value,
                "name": COMPONENT_NAMES[component],
                "description": COMPONENT_DESCRIPTIONS[component],
            }
            for component in COMPONENT_ORDER
        ],
        "heritage_types": _heritage_types(result),
        "dominant_type_note": (
            "dominant_type은 유형별 점수가 가장 높은 유형이다. 같으면 "
            + ", ".join(kind.value for kind in TYPE_ORDER)
            + " 순서에서 앞선 유형이다."
        ),
        "rule": _rule(result),
        "confidence": _confidence(),
        "terrain": _terrain(),
        "missing_inputs": _missing_inputs(),
        "sites": _sites(result),
        "exclusions": _exclusions(result),
        "classification": classification_table(result.selection.records),
        "summary": summary(result),
        "rank_correlations": rank_correlations(score_columns(result)),
        "limitations": [sentence.replace("{city}", city) for sentence in LIMITATIONS],
        "source_ids": list(SOURCE_IDS),
        "inputs": inputs.datasets,
        "parameters": result.parameters,
    }
