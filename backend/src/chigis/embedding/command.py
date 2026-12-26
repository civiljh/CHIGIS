"""`python -m chigis.embedding`의 실행.

`data/build`의 결과와 받아 둔 임베딩(`aef_embeddings_2021`)을 읽어, 지금 방식이 공개한 검증 수치와
모든 자리에서 같은지 먼저 확인한 뒤에 분류기를 학습해 견주고 `data/embedding/embedding.json`과
`docs/EMBEDDING_COMPARISON.md`를 쓴다. `chigis build`와 모델 비교의 산출물은 바꾸지 않는다.
"""

import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Any, Final

from pydantic import ValidationError

from chigis.catalog.manifest import (
    MANIFEST_FILENAME,
    ManifestError,
    changed_files,
    read_manifest,
    sha256_of,
)
from chigis.catalog.store import raw_dir
from chigis.compare.command import (
    check_current,
    check_inputs,
    prepare_context,
    read_build,
    read_json,
)
from chigis.compare.errors import MissingPackagesError
from chigis.compare.evaluate import current_tasks, run_tasks
from chigis.compare.models import INSTALL_HINT
from chigis.embedding.errors import EmbeddingError
from chigis.embedding.evaluate import (
    OWN,
    RING,
    ClassifierSettings,
    Data,
    run_folds,
    standardize,
)
from chigis.embedding.features import compute_features, load_zones
from chigis.embedding.markdown import DOCUMENT_NAME as PAGE_NAME
from chigis.embedding.markdown import render_document
from chigis.embedding.payload import build_document
from chigis.embedding.result import DIRNAME, DOCUMENT_NAME, EmbeddingDocument, Source
from chigis.ingest import aef
from chigis.mapdata.build import CONTEXT_FILE
from chigis.risk.inputs import load_inputs
from chigis.risk.manifest import MANIFEST_FILE
from chigis.risk.model_card import first_difference
from chigis.risk.outputs import json_bytes, write_files

Report = Callable[[str], None]

TITLE: Final = "AlphaEarth Foundations Satellite Embedding(위성 임베딩)"
_PACKAGES: Final = ("numpy", "scipy", "scikit-learn", "rasterio", "pyproj", "shapely")
_FETCH_HINT: Final = (
    f"backend 폴더에서 `uv run chigis fetch --only {aef.AEF_ID}`를 먼저 실행하세요."
)
_RUN_HINT: Final = "backend 폴더에서 `uv run python -m chigis.embedding`을 먼저 실행하세요."
_BUILD_HINT: Final = "backend 폴더에서 `uv run chigis build`를 다시 실행하세요."
_PROGRESS_EVERY: Final = 20


def package_versions() -> dict[str, str]:
    """분류기에 필요한 scikit-learn을 가져올 수 있는지 확인하고, 결과에 영향을 주는 판을 적는다."""
    try:
        import_module("sklearn")
    except ImportError as error:
        raise MissingPackagesError(
            f"임베딩 비교에 필요한 패키지를 가져올 수 없습니다({error}). {INSTALL_HINT}"
        ) from error
    return {name: version(name) for name in _PACKAGES}


def read_source(data_dir: Path) -> tuple[Path, Source]:
    """받아 둔 임베딩 파일과 그 출처. 받은 기록(해시)과 다르면 멈춘다."""
    folder = raw_dir(data_dir, aef.AEF_ID)
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as error:
        raise EmbeddingError(
            f"임베딩의 받은 기록을 읽을 수 없습니다: {error} {_FETCH_HINT}"
        ) from error
    if manifest is None:
        raise EmbeddingError(f"받은 임베딩이 없습니다. {_FETCH_HINT}")
    digests = {entry.path: entry.sha256 for entry in manifest.files}
    if aef.OUTPUT_NAME not in digests or changed_files(manifest, folder):
        raise EmbeddingError(f"임베딩 파일이 받은 기록과 다릅니다. {_FETCH_HINT}")
    source = Source(
        dataset_id=aef.AEF_ID,
        title=TITLE,
        year=aef.YEAR,
        license=aef.LICENSE,
        attribution=[aef.ATTRIBUTION],
        source_url=aef.SOURCE_PAGE,
        resolution_m=aef.PIXEL_M,
        dimensions=aef.BAND_COUNT,
        file_sha256=digests[aef.OUTPUT_NAME],
    )
    return folder / aef.OUTPUT_NAME, source


def zone_file(build_dir: Path, manifest: Mapping[str, Any]) -> Path:
    """지정·보호구역을 읽을 `context.gpkg`. 분석의 기록과 같은 파일이어야 한다."""
    path = build_dir / CONTEXT_FILE
    recorded = manifest.get("outputs", {}).get(CONTEXT_FILE, {}).get("sha256")
    if not path.is_file() or recorded != sha256_of(path):
        raise EmbeddingError(f"{CONTEXT_FILE}이 분석의 기록과 다르거나 없습니다. {_BUILD_HINT}")
    return path


def run_embedding(
    data_dir: Path,
    jobs: int,
    report: Report,
    settings: ClassifierSettings | None = None,
) -> EmbeddingDocument:
    """입력을 읽고 비교를 실행해 결과 파일의 내용을 만든다. 아무 파일도 쓰지 않는다."""
    settings = settings or ClassifierSettings()
    versions = package_versions()
    build_dir = data_dir / "build"
    manifest, model, validation = read_build(build_dir)
    raster, source = read_source(data_dir)
    context_path = zone_file(build_dir, manifest)
    report("입력을 읽습니다.")
    inputs = load_inputs(data_dir / "raw", build_dir)
    analysis = check_inputs(inputs, manifest, model)
    context = prepare_context(inputs, jobs)
    started = time.perf_counter()
    check_current(context, run_tasks(context, current_tasks(context.block_count), jobs), validation)
    report(
        f"지금 방식의 결과가 validation.json과 모든 자리에서 같습니다"
        f"({time.perf_counter() - started:.1f}초)."
    )
    started = time.perf_counter()
    computed = compute_features(
        raster,
        load_zones(context_path),
        inputs.cell_ids,
        inputs.easting,
        inputs.northing,
        report,
    )
    report(f"특징 계산을 마쳤습니다({time.perf_counter() - started:.0f}초).")
    data = Data(context, {RING: standardize(computed.ring), OWN: standardize(computed.own)})
    started = time.perf_counter()

    def progress(done: int, total: int) -> None:
        if done % _PROGRESS_EVERY == 0 or done == total:
            report(f"블록 평가 {done}/{total} ({time.perf_counter() - started:.0f}초)")

    folds = run_folds(data, settings, jobs, progress)
    return build_document(
        analysis_id=analysis,
        created_at=datetime.now(UTC).date(),
        context=context,
        folds=folds,
        stats=computed.stats,
        source=source,
        settings=settings,
        versions=versions,
    )


def write_outputs(data_dir: Path, docs_dir: Path, document: EmbeddingDocument) -> None:
    """결과 파일과 문서를 모두 임시 파일로 쓴 뒤에 바꿔 넣는다. 실패하면 이전 것이 남는다."""
    # `write_files`는 폴더 기준 이름을 받지만, 절대 경로 이름은 그 경로 그대로 쓴다.
    page = str((docs_dir / PAGE_NAME).resolve())
    write_files(
        data_dir / DIRNAME,
        {
            DOCUMENT_NAME: json_bytes(document.model_dump(mode="json")),
            page: render_document(document).encode("utf-8"),
        },
    )


def check_document(data_dir: Path, docs_dir: Path) -> str | None:
    """다시 계산하지 않고, 결과 파일로 만든 문서가 지금 문서와 같은지 본다.

    다르면 처음 다른 줄을 알리는 문장, 같으면 None.
    """
    manifest = read_json(data_dir / "build", MANIFEST_FILE)
    path = data_dir / DIRNAME / DOCUMENT_NAME
    if not path.is_file():
        raise EmbeddingError(f"{DOCUMENT_NAME}이 없습니다: {path}. {_RUN_HINT}")
    try:
        document = EmbeddingDocument.model_validate_json(path.read_bytes())
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "(전체)"
        raise EmbeddingError(
            f"{DOCUMENT_NAME}의 형식이 올바르지 않습니다(항목: {where}). {_RUN_HINT}"
        ) from error
    if document.analysis_id != manifest.get("analysis_id"):
        raise EmbeddingError(
            f"{DOCUMENT_NAME}은 다른 분석({document.analysis_id})의 비교입니다. {_RUN_HINT}"
        )
    page = docs_dir / PAGE_NAME
    if not page.is_file():
        raise EmbeddingError(f"{page}이 없습니다. {_RUN_HINT}")
    return first_difference(page.read_text(encoding="utf-8"), render_document(document))
