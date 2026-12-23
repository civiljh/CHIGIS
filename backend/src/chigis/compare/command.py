"""`chigis compare-models`의 실행.

`data/build`의 결과와 `data/raw`를 읽어, 지금 방식이 공개한 검증 수치와 모든 자리에서 같은지 먼저
확인한 뒤에 모델을 학습해 견주고, `data/build/model_comparison.json`과
`docs/MODEL_COMPARISON.md`를 쓴다. `chigis build`의 산출물은 바꾸지 않는다.
"""

import json
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np

from chigis.catalog.manifest import sha256_of
from chigis.compare.errors import CompareError
from chigis.compare.evaluate import (
    METHODS,
    Context,
    Fold,
    current_tasks,
    estimate_for,
    model_tasks,
    run_tasks,
)
from chigis.compare.markdown import render_document
from chigis.compare.models import require_packages
from chigis.compare.params import (
    COMPARISON_FILE,
    DOCUMENT_NAME,
    ModelKey,
    Plan,
)
from chigis.compare.payload import Payload, build_payload
from chigis.compare.sampling import land_of
from chigis.risk.analysis import RiskOptions, analysis_id
from chigis.risk.document import parameters
from chigis.risk.inputs import RiskInputs, load_inputs
from chigis.risk.manifest import MANIFEST_FILE
from chigis.risk.model_card import first_difference
from chigis.risk.outputs import MODEL_FILE, VALIDATION_FILE, json_bytes, write_files
from chigis.risk.params import CELL_SIZE_M, VALIDATION_BUFFERS_M
from chigis.risk.proximity import site_distance_matrix
from chigis.risk.score import prepare_scoring_data
from chigis.risk.sites import CellIndex, select_sites
from chigis.risk.validation import block_index, captured_list

# 지시서가 정한 설정. 시험에서만 작은 설정으로 바꾼다.
PLAN: Plan = Plan()

Report = Callable[[str], None]

_BUILD_HINT: Final = "backend 폴더에서 `uv run chigis build`를 먼저 실행하세요."
_COMPARE_HINT: Final = "backend 폴더에서 `uv run chigis compare-models`를 먼저 실행하세요."
# 모델 일감이 이만큼 끝날 때마다 진행 상황을 알린다.
_PROGRESS_EVERY: Final = 25


def _read_json(build_dir: Path, name: str, hint: str = _BUILD_HINT) -> dict[str, Any]:
    path = build_dir / name
    if not path.is_file():
        raise CompareError(f"{name}이 없습니다: {path}. {hint}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CompareError(f"{name}을 읽을 수 없습니다: {error}") from error
    if not isinstance(document, dict):
        raise CompareError(f"{name}의 형식이 올바르지 않습니다.")
    return document


def _read_build(build_dir: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """manifest, risk_model, validation. 한 번의 분석에서 나온 것인지 확인한다."""
    manifest = _read_json(build_dir, MANIFEST_FILE)
    if not (build_dir / VALIDATION_FILE).is_file():
        raise CompareError(
            f"{VALIDATION_FILE}이 없습니다. 견줄 검증 수치가 있어야 하므로 `--skip-validation` "
            f"없이 만드세요. {_BUILD_HINT}"
        )
    model = _read_json(build_dir, MODEL_FILE)
    validation = _read_json(build_dir, VALIDATION_FILE)
    ids = {manifest.get("analysis_id"), model.get("analysis_id"), validation.get("analysis_id")}
    recorded = manifest.get("outputs", {})
    changed = [
        name
        for name in (MODEL_FILE, VALIDATION_FILE)
        if recorded.get(name, {}).get("sha256") != sha256_of(build_dir / name)
    ]
    if len(ids) != 1 or changed:
        raise CompareError(f"data/build의 파일이 서로 맞지 않습니다. {_BUILD_HINT}")
    return manifest, model, validation


def _check_inputs(inputs: RiskInputs, manifest: Mapping[str, Any], model: Mapping[str, Any]) -> str:
    """지금 자료로 계산한 분석 ID가 `data/build`의 것과 같은지 확인하고 ID를 돌려준다."""
    try:
        runs = int(model["parameters"]["uncertainty"]["runs"])
    except (KeyError, TypeError, ValueError) as error:
        raise CompareError(f"{MODEL_FILE}의 형식이 올바르지 않습니다. {_BUILD_HINT}") from error
    now = analysis_id(inputs.hashes, parameters(RiskOptions(uncertainty_runs=runs)))
    built = str(manifest["analysis_id"])
    if now != built:
        raise CompareError(
            f"data/build의 분석({built})이 지금 자료와 코드로 계산한 분석({now})과 다릅니다. "
            f"{_BUILD_HINT}"
        )
    return built


def prepare_context(inputs: RiskInputs, jobs: int) -> Context:
    """`chigis build`의 위험도 계산과 같은 방식으로 점수 계산 자료를 만든다."""
    index = CellIndex(inputs.easting, inputs.northing)
    sites = select_sites(inputs.heritage, index).sites
    half = CELL_SIZE_M / 2
    distance = site_distance_matrix(
        sites.geometries,
        inputs.easting.astype(np.float64) + half,
        inputs.northing.astype(np.float64) + half,
        jobs=jobs,
    )
    return Context(
        data=prepare_scoring_data(sites, inputs.features, distance),
        sites=sites,
        land=land_of(inputs.easting, inputs.northing, inputs.features),
        blocks=block_index(sites.rep_x, sites.rep_y),
    )


def check_current(context: Context, folds: Sequence[Fold], validation: Mapping[str, Any]) -> None:
    """지금 방식의 값이 공개한 `validation.json`과 모든 자리에서 같은지 확인한다.

    비교 틀이 맞는지 확인하는 장치다. 다르면 모델의 결과를 해석하지 않고 멈춘다.
    """
    try:
        published = {entry["buffer_m"]: entry for entry in validation["by_distance"]}
        published_counts = (validation["site_count"], validation["block_count"])
    except (KeyError, TypeError) as error:
        raise CompareError(
            f"{VALIDATION_FILE}의 형식이 올바르지 않습니다. {_BUILD_HINT}"
        ) from error
    different = [
        f"완충 {buffer_m}m {method}"
        for buffer_m in VALIDATION_BUFFERS_M
        for method in METHODS
        if published.get(buffer_m, {}).get(method)
        != captured_list(estimate_for(folds, context, buffer_m, ModelKey.CURRENT, method))
    ]
    counts = (len(context.sites), context.block_count)
    if set(published) != set(VALIDATION_BUFFERS_M) or counts != published_counts:
        different.append("완충 목록 또는 유산·블록 수")
    if different:
        raise CompareError(
            f"지금 방식의 결과가 {VALIDATION_FILE}과 다릅니다({', '.join(different[:4])}). "
            f"비교 틀이 맞지 않으므로 멈춥니다. {_BUILD_HINT}"
        )


def run_comparison(data_dir: Path, jobs: int, report: Report) -> Payload:
    """입력을 읽고 비교를 실행해 결과 파일의 내용을 만든다. 아무 파일도 쓰지 않는다."""
    versions = require_packages()
    build_dir = data_dir / "build"
    manifest, model, validation = _read_build(build_dir)
    report("입력을 읽습니다.")
    inputs = load_inputs(data_dir / "raw", build_dir)
    analysis = _check_inputs(inputs, manifest, model)
    context = prepare_context(inputs, jobs)
    started = time.perf_counter()
    current = run_tasks(context, current_tasks(context.block_count), jobs)
    check_current(context, current, validation)
    report(
        f"지금 방식의 결과가 {VALIDATION_FILE}과 모든 자리에서 같습니다"
        f"({time.perf_counter() - started:.1f}초)."
    )

    tasks = model_tasks(context.block_count, PLAN)
    started = time.perf_counter()

    def progress(done: int) -> None:
        if done % _PROGRESS_EVERY == 0 or done == len(tasks):
            report(f"모델 학습 {done}/{len(tasks)} ({time.perf_counter() - started:.0f}초)")

    models = run_tasks(context, tasks, jobs, progress)
    return build_payload(
        analysis_id=analysis,
        created_at=datetime.now(UTC).strftime("%Y-%m-%d"),
        context=context,
        folds=[*current, *models],
        plan=PLAN,
        versions=versions,
    )


def write_outputs(data_dir: Path, docs_dir: Path, document: Payload) -> None:
    """결과 파일과 문서를 모두 임시 파일로 쓴 뒤에 바꿔 넣는다. 실패하면 이전 것이 남는다."""
    # `write_files`는 폴더 기준 이름을 받지만, 절대 경로 이름은 그 경로 그대로 쓴다.
    document_path = str((docs_dir / DOCUMENT_NAME).resolve())
    write_files(
        data_dir / "build",
        {
            COMPARISON_FILE: json_bytes(document),
            document_path: render_document(document).encode("utf-8"),
        },
    )


def compare_models(data_dir: Path, docs_dir: Path, jobs: int, report: Report) -> Payload:
    document = run_comparison(data_dir, jobs, report)
    write_outputs(data_dir, docs_dir, document)
    return document


def check_document(data_dir: Path, docs_dir: Path) -> str | None:
    """다시 계산하지 않고, 결과 파일로 만든 문서가 지금 문서와 같은지 본다.

    다르면 처음 다른 줄을 알리는 문장, 같으면 None.
    """
    build_dir = data_dir / "build"
    manifest = _read_json(build_dir, MANIFEST_FILE)
    document = _read_json(build_dir, COMPARISON_FILE, _COMPARE_HINT)
    if document.get("analysis_id") != manifest.get("analysis_id"):
        raise CompareError(
            f"{COMPARISON_FILE}은 다른 분석({document.get('analysis_id')})의 비교입니다. "
            "`uv run chigis compare-models`를 다시 실행하세요."
        )
    path = docs_dir / DOCUMENT_NAME
    if not path.is_file():
        raise CompareError(f"{path}이 없습니다. `chigis compare-models`로 만드세요.")
    try:
        expected = render_document(document)
    except (AttributeError, IndexError, KeyError, StopIteration, TypeError, ValueError) as error:
        raise CompareError(
            f"{COMPARISON_FILE}의 형식이 올바르지 않습니다({type(error).__name__}: {error})."
        ) from error
    return first_difference(path.read_text(encoding="utf-8"), expected)
