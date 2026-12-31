"""`chigis build`: 격자 피처 → 위험도·신뢰도·불확실성 → 공간 블록 검증 → 지도 자료 → manifest.

- 시작할 때 도시 이름(`CHIGIS_REGION`)과 필요한 원본 파일을 모두 확인한다. 이름이 틀리거나
  파일이 없으면 아무것도 바꾸지 않고 멈춘다.
- 산출물을 바꾸기 전에 이전 manifest를 지우고, 모든 단계가 끝난 뒤에 새 manifest를 쓴다. 어느
  단계에서 실패하든 manifest가 없으므로 서버는 준비되지 않은 것으로 본다.
- 단계는 `STAGES`에 순서대로 있다. 새 단계(지도 타일 등)는 manifest 앞에 넣고 만든 파일의 build
  폴더 기준 상대 경로를 `state.outputs`에 더한다.
- `run_map_build`는 분석 결과를 다시 계산하지 않고 `MAP_STAGES`(지도 자료, manifest)만 실행한다.
"""

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from chigis import region
from chigis.catalog.manifest import sha256_of
from chigis.geo.build import EXCLUDED_FILE, FEATURES_FILE, METADATA_FILE, build_features
from chigis.mapdata.build import build_map_data
from chigis.risk.analysis import RiskOptions, RiskResult, compute_risk
from chigis.risk.document import (
    model_document,
    parameters,
    rank_correlations,
    score_columns,
)
from chigis.risk.errors import RiskComputationError, RiskInputError
from chigis.risk.inputs import load_inputs, missing_files, missing_message
from chigis.risk.manifest import MANIFEST_FILE, remove_manifest, write_manifest
from chigis.risk.outputs import (
    MODEL_FILE,
    RISK_FILE,
    VALIDATION_FILE,
    check_risk_table,
    json_bytes,
    parquet_bytes,
    risk_table,
    write_files,
)
from chigis.risk.validation import run_validation

CORRELATION_NOTE: Final = (
    "격자별 점수의 순위 상관(Spearman)이다. 신뢰도와 위험도는 둘 다 알려진 유산까지의 거리를 쓰고, "
    "유산이 평지와 시가지 주변에 몰려 있어 함께 높아지는 경향이 있다."
)

# 지도 자료만 다시 만들 때 그대로 쓰는 분석 산출물. validation.json은 검증을 했을 때만 있다.
ANALYSIS_OUTPUTS: Final = (FEATURES_FILE, EXCLUDED_FILE, METADATA_FILE, RISK_FILE, MODEL_FILE)

Report = Callable[[str], None]


@dataclass
class BuildState:
    raw_dir: Path
    build_dir: Path
    options: RiskOptions
    report: Report
    outputs: list[str] = field(default_factory=list)
    result: RiskResult | None = None
    manifest: dict[str, Any] | None = None
    created_at: str | None = None  # 없으면 manifest를 쓰는 시각


@dataclass(frozen=True)
class Stage:
    title: str
    run: Callable[[BuildState], None]


def _features(state: BuildState) -> None:
    built = build_features(state.raw_dir, state.build_dir)
    state.outputs += [FEATURES_FILE, EXCLUDED_FILE, METADATA_FILE]
    state.report(
        f"분석 격자 {built.cell_count:,}개, 수면이라 뺀 격자 {built.water_excluded_count:,}개"
    )


def _risk(state: BuildState) -> None:
    inputs = load_inputs(state.raw_dir, state.build_dir)
    result = compute_risk(inputs, parameters(state.options), state.options, state.report)
    table = risk_table(inputs.cell_ids, result)
    check_risk_table(table, inputs.cell_ids)
    write_files(
        state.build_dir,
        {
            RISK_FILE: parquet_bytes(table),
            MODEL_FILE: json_bytes(model_document(inputs, result)),
        },
    )
    state.outputs += [RISK_FILE, MODEL_FILE]
    state.result = result
    state.report(f"분석 ID {result.analysis_id}")


def _validation(state: BuildState) -> None:
    if not state.options.validate:
        # 이전 분석의 검증 결과가 새 결과처럼 보이지 않게 지운다.
        (state.build_dir / VALIDATION_FILE).unlink(missing_ok=True)
        state.report("검증을 건너뜁니다. 이전 validation.json은 지웠습니다.")
        return
    result = state.result
    if result is None:
        raise RiskComputationError("검증할 분석 결과가 없습니다.")
    document = {
        "analysis_id": result.analysis_id,
        **run_validation(result.scoring, result.selection.sites, state.report),
        "rank_correlations": rank_correlations(score_columns(result)),
        "rank_correlation_note": CORRELATION_NOTE,
    }
    write_files(state.build_dir, {VALIDATION_FILE: json_bytes(document)})
    state.outputs.append(VALIDATION_FILE)


def _maps(state: BuildState) -> None:
    state.outputs += build_map_data(state.raw_dir, state.build_dir, state.report)


def _manifest(state: BuildState) -> None:
    state.manifest = write_manifest(state.build_dir, state.outputs, state.created_at)


MAP_STAGES: Final = (
    Stage("지도 자료", _maps),
    Stage("manifest 기록", _manifest),
)
STAGES: Final = (
    Stage("격자 피처", _features),
    Stage("위험도·신뢰도·불확실성", _risk),
    Stage("공간 블록 검증", _validation),
    *MAP_STAGES,
)


def _run_stages(state: BuildState, stages: Sequence[Stage]) -> dict[str, Any]:
    for number, stage in enumerate(stages, start=1):
        label = f"[{number}/{len(stages)}] {stage.title}"
        state.report(label)
        started = time.perf_counter()
        stage.run(state)
        state.report(f"{label} 끝 ({time.perf_counter() - started:.1f}초)")
    if state.manifest is None:
        raise RiskComputationError("manifest를 쓰지 못했습니다.")
    return state.manifest


def run_build(data_dir: Path, options: RiskOptions, report: Report) -> dict[str, Any]:
    """`data_dir/raw`를 읽어 `data_dir/build`를 만들고 manifest 내용을 돌려준다."""
    # 이름이 틀린 것을 manifest를 지운 뒤에야 알면 이전 결과까지 못 쓰게 된다.
    region.current()
    raw_dir, build_dir = data_dir / "raw", data_dir / "build"
    missing = missing_files(raw_dir)
    if missing:
        raise RiskInputError(missing_message(raw_dir, missing))
    build_dir.mkdir(parents=True, exist_ok=True)
    remove_manifest(build_dir)
    return _run_stages(BuildState(raw_dir, build_dir, options, report), STAGES)


# --- 지도 자료만 다시 만들기 ----------------------------------------------------------------------


def _read_build_json(build_dir: Path, name: str) -> dict[str, Any]:
    try:
        payload = json.loads((build_dir / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RiskInputError(f"{name}을 읽을 수 없습니다: {error}") from error
    if not isinstance(payload, dict):
        raise RiskInputError(f"{name}의 형식이 올바르지 않습니다.")
    return payload


def _analysis_outputs(build_dir: Path) -> list[str]:
    """이미 만든 분석 산출물의 이름. 빠졌거나 검증 결과가 다른 분석의 것이면 멈춘다."""
    missing = [name for name in ANALYSIS_OUTPUTS if not (build_dir / name).is_file()]
    if missing:
        raise RiskInputError(
            f"분석 결과가 없습니다: {', '.join(missing)}. "
            "backend 폴더에서 `uv run chigis build`를 먼저 실행하세요."
        )
    model = _read_build_json(build_dir, MODEL_FILE)
    if not model.get("parameters", {}).get("validation", {}).get("enabled"):
        return list(ANALYSIS_OUTPUTS)
    validation = build_dir / VALIDATION_FILE
    if not validation.is_file() or (
        _read_build_json(build_dir, VALIDATION_FILE).get("analysis_id") != model.get("analysis_id")
    ):
        raise RiskInputError(
            f"{VALIDATION_FILE}이 없거나 다른 분석의 결과입니다. "
            "`uv run chigis build`로 다시 만드세요."
        )
    return [*ANALYSIS_OUTPUTS, VALIDATION_FILE]


def _kept_creation_time(build_dir: Path, names: Sequence[str]) -> str | None:
    """이전 manifest가 있으면 분석 파일이 그대로인지 확인하고, 분석을 만든 시각을 이어 쓴다."""
    if not (build_dir / MANIFEST_FILE).is_file():
        return None
    manifest = _read_build_json(build_dir, MANIFEST_FILE)
    recorded = manifest.get("outputs", {})
    changed = [
        name
        for name in names
        if recorded.get(name, {}).get("sha256") != sha256_of(build_dir / name)
    ]
    if changed:
        raise RiskInputError(
            f"분석 결과 파일이 manifest의 기록과 다릅니다: {', '.join(changed)}. "
            "`uv run chigis build`로 다시 만드세요."
        )
    created_at = manifest.get("created_at")
    return created_at if isinstance(created_at, str) else None


def run_map_build(data_dir: Path, report: Report) -> dict[str, Any]:
    """분석 결과를 다시 계산하지 않고 지도 자료와 manifest만 다시 만든다."""
    raw_dir, build_dir = data_dir / "raw", data_dir / "build"
    names = _analysis_outputs(build_dir)
    state = BuildState(
        raw_dir,
        build_dir,
        RiskOptions(),
        report,
        outputs=names,
        created_at=_kept_creation_time(build_dir, names),
    )
    return _run_stages(state, MAP_STAGES)
