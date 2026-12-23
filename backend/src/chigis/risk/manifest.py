"""`data/build/manifest.json`: 분석 결과가 완성됐다는 표시. 모든 산출물 다음에 마지막으로 쓴다.

파일에서만 읽어 만들기 때문에, 다른 단계(지도 타일 등)를 따로 실행한 뒤에도 다시 쓸 수 있다.
`outputs`의 키는 build 폴더 기준 상대 경로, `inputs`의 키는 dataset_id다.
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import pyarrow.parquet as pq

from chigis.catalog.manifest import sha256_of
from chigis.geo.build import FEATURES_FILE
from chigis.risk.errors import OutputCheckError
from chigis.risk.outputs import MODEL_FILE, RISK_FILE, VALIDATION_FILE, json_bytes, write_files

MANIFEST_FILE: Final = "manifest.json"
# 검증을 건너뛰면 validation.json은 없다.
OPTIONAL_OUTPUTS: Final = (VALIDATION_FILE,)


def remove_manifest(build_dir: Path) -> None:
    """산출물을 바꾸기 전에 지운다. 중간에 실패하면 준비되지 않은 상태로 남는다."""
    (build_dir / MANIFEST_FILE).unlink(missing_ok=True)


def _read_json(build_dir: Path, name: str) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = json.loads((build_dir / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise OutputCheckError(f"{name}을 읽을 수 없습니다: {error}") from error
    return payload


def write_manifest(
    build_dir: Path, outputs: Sequence[str], created_at: str | None = None
) -> dict[str, Any]:
    """`outputs`(build 폴더 기준 상대 경로)의 SHA-256을 기록한 manifest를 쓰고 돌려준다."""
    model = _read_json(build_dir, MODEL_FILE)
    for name in (FEATURES_FILE, RISK_FILE):
        rows = pq.ParquetFile(build_dir / name).metadata.num_rows
        if rows != model["grid"]["cell_count"]:
            raise OutputCheckError(f"{name}의 행 수가 격자 수와 다릅니다.")
    if VALIDATION_FILE in outputs:
        validation = _read_json(build_dir, VALIDATION_FILE)
        if validation.get("analysis_id") != model["analysis_id"]:
            raise OutputCheckError("validation.json이 다른 분석의 결과입니다.")
    entries: dict[str, dict[str, Any]] = {}
    for name in outputs:
        path = build_dir / name
        if not path.is_file():
            raise OutputCheckError(f"산출물이 없습니다: {name}")
        entries[name] = {"sha256": sha256_of(path), "size_bytes": path.stat().st_size}
    manifest = {
        "analysis_id": model["analysis_id"],
        "created_at": created_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_version": model["model_version"],
        "feature_set_version": model["feature_set_version"],
        "data_status": model["data_status"],
        "cell_count": model["grid"]["cell_count"],
        "inputs": model["inputs"],
        "outputs": entries,
        "limitations": model["limitations"],
    }
    write_files(build_dir, {MANIFEST_FILE: json_bytes(manifest)})
    return manifest
