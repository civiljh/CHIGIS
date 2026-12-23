"""입력에서 격자별 위험도·신뢰도·불확실성을 한 번에 계산한다 (ADR-0004)."""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from chigis.risk.confidence import Confidence, check_deductions, compute_confidence
from chigis.risk.errors import RiskInputError
from chigis.risk.heritage_types import TYPE_NAMES, TYPE_ORDER, HeritageType
from chigis.risk.inputs import RiskInputs
from chigis.risk.levels import to_stored_score
from chigis.risk.params import (
    ANALYSIS_ID_HEX_LENGTH,
    ANALYSIS_ID_PREFIX,
    CELL_SIZE_M,
    MAX_JOBS,
    MODEL_VERSION,
    UNCERTAINTY_RUNS,
    Component,
)
from chigis.risk.proximity import nearest_site, site_distance_matrix
from chigis.risk.score import (
    ScoringData,
    TypeParts,
    combine,
    dominant_types,
    environment_similarity,
    overall_score,
    prepare_scoring_data,
    type_parts,
)
from chigis.risk.sites import CellIndex, SiteSelection, select_sites
from chigis.risk.uncertainty import prediction_uncertainty

Float32Array = NDArray[np.float32]
Progress = Callable[[str], None]


@dataclass(frozen=True)
class RiskOptions:
    uncertainty_runs: int = UNCERTAINTY_RUNS
    validate: bool = True
    jobs: int = MAX_JOBS  # 결과에 영향이 없어 분석 ID에 넣지 않는다


@dataclass(frozen=True, eq=False)
class RiskResult:
    """계산 결과. 점수는 저장하는 형식(float32)이다."""

    analysis_id: str
    parameters: dict[str, Any]
    selection: SiteSelection
    scoring: ScoringData
    parts: Mapping[HeritageType, TypeParts]
    risk: Float32Array
    type_scores: Mapping[HeritageType, Float32Array]
    component_scores: Mapping[tuple[HeritageType, Component], Float32Array]
    environment: Float32Array
    confidence: Confidence
    uncertainty: Float32Array
    nearest_m: Float32Array  # 분석에 쓴 유산까지의 거리(구역 안이면 0)
    nearest_codes: list[str]
    nearest_by_type: Mapping[HeritageType, Float32Array]
    dominant: list[str]


def analysis_id(hashes: Mapping[str, str], parameters: Mapping[str, Any]) -> str:
    """분석에 쓰는 내용의 해시(`inputs.analysis_hashes`) + 모든 매개변수 + 모델 버전의 해시.

    같으면 결과도 같다.
    """
    payload = {"model_version": MODEL_VERSION, "inputs": dict(hashes), "parameters": parameters}
    text = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return ANALYSIS_ID_PREFIX + digest[:ANALYSIS_ID_HEX_LENGTH]


def compute_risk(
    inputs: RiskInputs,
    parameters: dict[str, Any],
    options: RiskOptions,
    progress: Progress | None = None,
) -> RiskResult:
    def tell(message: str) -> None:
        if progress is not None:
            progress(message)

    index = CellIndex(inputs.easting, inputs.northing)
    selection = select_sites(inputs.heritage, index)
    sites = selection.sites
    empty = [TYPE_NAMES[kind] for kind, count in sites.type_sizes().items() if count == 0]
    if empty:
        raise RiskInputError(
            f"분석에 쓸 유산이 하나도 없는 유형이 있어 유형별 점수를 만들 수 없습니다: "
            f"{', '.join(empty)}"
        )
    tell(f"유산 {len(selection.records)}건 가운데 {len(sites)}건을 씁니다.")

    half = CELL_SIZE_M / 2
    distance = site_distance_matrix(
        sites.geometries,
        inputs.easting.astype(np.float64) + half,
        inputs.northing.astype(np.float64) + half,
        jobs=options.jobs,
    )
    tell("유산까지의 거리를 구했습니다.")
    scoring = prepare_scoring_data(sites, inputs.features, distance)
    parts = type_parts(scoring, np.ones(len(sites)))
    scores = combine(parts)
    types = {kind: to_stored_score(values) for kind, values in scores.types.items()}
    components = {
        (kind, component): to_stored_score(values)
        for kind, part in parts.items()
        for component, values in part.percentiles.items()
    }
    nearest_m, nearest_index = nearest_site(distance)
    codes = np.array(sites.codes, dtype=object)
    confidence = compute_confidence(
        inputs.features["tree_fraction"], inputs.features["built_fraction"], nearest_m
    )
    check_deductions(confidence)
    tell("위험도와 신뢰도를 구했습니다. 불확실성을 계산합니다.")

    step = max(1, options.uncertainty_runs // 5)
    reported = [0]

    def repeated(done: int) -> None:
        if done >= reported[0] + step or done == options.uncertainty_runs:
            reported[0] = done
            tell(f"불확실성 {done:,}/{options.uncertainty_runs:,}회")

    uncertainty = prediction_uncertainty(
        scoring, runs=options.uncertainty_runs, jobs=options.jobs, progress=repeated
    )
    return RiskResult(
        analysis_id=analysis_id(inputs.hashes, parameters),
        parameters=parameters,
        selection=selection,
        scoring=scoring,
        parts=parts,
        risk=to_stored_score(overall_score(scores)),
        type_scores=types,
        component_scores=components,
        environment=to_stored_score(environment_similarity(parts)),
        confidence=confidence,
        uncertainty=uncertainty,
        nearest_m=nearest_m,
        nearest_codes=[str(code) for code in codes[nearest_index]],
        nearest_by_type={
            kind: np.asarray(distance[scoring.type_slices[kind]].min(axis=0), dtype=np.float32)
            for kind in TYPE_ORDER
        },
        dominant=dominant_types(types),
    )
