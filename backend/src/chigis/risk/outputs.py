"""`risk.parquet`·`risk_model.json`·`validation.json` 저장.

임시 파일에 쓰고 저장 전 검사를 통과한 뒤에만 이름을 바꾼다. 여러 파일은 모두 임시 파일을 만든
다음에 바꾼다. 마지막에 쓰는 manifest가 없으면 결과를 쓰지 않는 것으로 본다(`manifest` 모듈).
"""

import json
import os
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from chigis.risk.analysis import RiskResult
from chigis.risk.confidence import Confidence, check_deductions
from chigis.risk.errors import OutputCheckError
from chigis.risk.heritage_types import TYPE_ORDER, HeritageType
from chigis.risk.levels import CONFIDENCE, METRICS, RISK, UNCERTAINTY, levels_of
from chigis.risk.params import COMPONENT_ORDER, Component

RISK_FILE: Final = "risk.parquet"
MODEL_FILE: Final = "risk_model.json"
VALIDATION_FILE: Final = "validation.json"
COMPONENT_PREFIXES: Final = {
    Component.ENVIRONMENT: "env",
    Component.PROXIMITY: "prox",
    Component.RULE: "rule",
}
ENVIRONMENT_COLUMNS: Final = ("environment_score", "environment_level")


def score_column(kind: HeritageType) -> str:
    return f"score_{kind.value}"


def component_column(kind: HeritageType, component: Component) -> str:
    return f"{COMPONENT_PREFIXES[component]}_{kind.value}"


def nearest_column(kind: HeritageType) -> str:
    return f"nearest_{kind.value}_m"


def _level_columns() -> dict[str, tuple[str, tuple[float, ...]]]:
    """등급 열 → (점수 열, 경계). 환경 유사도는 위험도의 경계를 쓴다."""
    columns: dict[str, tuple[str, tuple[float, ...]]] = {
        metric.level_column: (metric.column, metric.bounds) for metric in METRICS
    }
    columns[ENVIRONMENT_COLUMNS[1]] = (ENVIRONMENT_COLUMNS[0], RISK.bounds)
    return columns


def risk_table(cell_ids: list[str], result: RiskResult) -> pa.Table:
    """격자별 결과 표. 행 순서는 features.parquet와 같다."""

    def floats(values: Any) -> pa.Array:
        return pa.array(np.asarray(values, dtype=np.float32), type=pa.float32())

    def levels(values: np.ndarray, bounds: tuple[float, ...]) -> pa.Array:
        return pa.array(levels_of(values, bounds), type=pa.int8())

    columns: dict[str, pa.Array] = {
        "cell_id": pa.array(cell_ids, type=pa.string()),
        RISK.column: floats(result.risk),
        RISK.level_column: levels(result.risk, RISK.bounds),
        "dominant_type": pa.array(result.dominant, type=pa.string()),
    }
    for kind in TYPE_ORDER:
        columns[score_column(kind)] = floats(result.type_scores[kind])
    for component in COMPONENT_ORDER:
        for kind in TYPE_ORDER:
            if (kind, component) in result.component_scores:
                values = result.component_scores[(kind, component)]
                columns[component_column(kind, component)] = floats(values)
    confidence = result.confidence
    columns[CONFIDENCE.column] = floats(confidence.score)
    columns[CONFIDENCE.level_column] = levels(confidence.score, CONFIDENCE.bounds)
    columns["deduct_tree"] = floats(confidence.tree)
    columns["deduct_built"] = floats(confidence.built)
    columns["deduct_distance"] = floats(confidence.distance)
    columns[UNCERTAINTY.column] = floats(result.uncertainty)
    columns[UNCERTAINTY.level_column] = levels(result.uncertainty, UNCERTAINTY.bounds)
    columns[ENVIRONMENT_COLUMNS[0]] = floats(result.environment)
    columns[ENVIRONMENT_COLUMNS[1]] = levels(result.environment, RISK.bounds)
    columns["in_designated"] = pa.array(result.selection.in_designated, type=pa.bool_())
    columns["in_protection"] = pa.array(result.selection.in_protection, type=pa.bool_())
    columns["nearest_site_m"] = floats(result.nearest_m)
    columns["nearest_site_code"] = pa.array(result.nearest_codes, type=pa.string())
    for kind in TYPE_ORDER:
        columns[nearest_column(kind)] = floats(result.nearest_by_type[kind])
    return pa.table(columns)


def check_risk_table(table: pa.Table, cell_ids: list[str]) -> None:
    """저장 전 검사. 하나라도 어긋나면 OutputCheckError."""
    if table.column("cell_id").to_pylist() != cell_ids:
        raise OutputCheckError("risk.parquet의 격자 순서가 features.parquet와 다릅니다.")
    for name in table.column_names:
        if table.column(name).null_count:
            raise OutputCheckError(f"risk.parquet의 {name}에 빈 값이 있습니다.")

    def values(name: str) -> np.ndarray:
        return np.asarray(table.column(name).to_numpy(zero_copy_only=False))

    for field in table.schema:
        if not pa.types.is_floating(field.type):
            continue
        column = values(field.name)
        if not np.isfinite(column).all() or column.min(initial=0.0) < 0:
            raise OutputCheckError(
                f"risk.parquet의 {field.name}에 음수나 숫자가 아닌 값이 있습니다."
            )
        if not field.name.endswith("_m") and column.max(initial=0.0) > 100:
            raise OutputCheckError(f"risk.parquet의 {field.name}에 100을 넘는 값이 있습니다.")
    for level_column, (scored, bounds) in _level_columns().items():
        if not np.array_equal(values(level_column), levels_of(values(scored), bounds)):
            raise OutputCheckError(f"risk.parquet의 {level_column}이 {scored}의 등급과 다릅니다.")
    nearest = np.stack([values(nearest_column(kind)) for kind in TYPE_ORDER]).min(axis=0)
    if not np.array_equal(nearest, values("nearest_site_m")):
        raise OutputCheckError("nearest_site_m이 유형별 가장 가까운 거리의 최솟값과 다릅니다.")
    check_deductions(
        Confidence(
            score=values(CONFIDENCE.column),
            tree=values("deduct_tree"),
            built=values("deduct_built"),
            distance=values("deduct_distance"),
        )
    )


def parquet_bytes(table: pa.Table) -> bytes:
    """parquet로 직렬화하고, 다시 읽은 내용이 같은지 확인한다."""
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    data: bytes = sink.getvalue().to_pybytes()
    if not pq.read_table(pa.BufferReader(data)).equals(table):
        raise OutputCheckError("parquet로 쓴 내용이 검사한 표와 다릅니다.")
    return data


def json_bytes(payload: Mapping[str, Any]) -> bytes:
    """UTF-8 JSON. NaN·무한대가 있으면 오류다."""
    text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def write_files(folder: Path, files: Mapping[str, bytes]) -> None:
    """모든 파일을 임시 이름으로 쓴 뒤 차례로 이름을 바꾼다. 남는 임시 파일은 지운다."""
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    staged: list[tuple[Path, Path]] = []
    try:
        for name, data in files.items():
            final = folder / name
            temp = final.with_name(f".{final.name}.{token}.tmp")
            staged.append((temp, final))
            with temp.open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        for temp, final in staged:
            os.replace(temp, final)
    finally:
        for temp, _ in staged:
            temp.unlink(missing_ok=True)
