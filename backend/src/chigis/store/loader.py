"""`data/build`의 산출물을 manifest와 맞춰 읽어 스냅샷 하나를 만든다.

- manifest에 적힌 크기와 SHA-256이 같은 바이트만 파싱한다.
- 하나라도 없거나 다르거나 서로 맞지 않으면 아무것도 내주지 않고 `DataNotReadyError`를 낸다.
- `data/raw`는 읽지 않는다.
"""

import hashlib
import tempfile
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray

from chigis.compare.params import COMPARISON_FILE
from chigis.geo.grid import GridSpec
from chigis.store.cells import (
    CellColumns,
    CellLookup,
    component_column,
    nearest_column,
    score_column,
)
from chigis.store.documents import (
    ComparisonHeader,
    FeaturesDocument,
    ManifestDocument,
    ModelComparisonDocument,
    ModelDocument,
    ValidationDocument,
)
from chigis.store.errors import DataNotReadyError
from chigis.store.heritage import HeritageIndex
from chigis.store.snapshot import TILE_MEDIA_TYPES, AnalysisSnapshot, MissingInputReason, Tile
from chigis.zone.context import CELL_COLUMNS, EXCLUDED_COLUMNS, METRIC_KEYS, ZoneContext
from chigis.zone.models import HERITAGE_TYPE_KEYS, AnalysisInfo
from chigis.zone.texts import ZONE_LIMITATIONS

_FEATURES: Final = "features.parquet"
_EXCLUDED: Final = "excluded_cells.parquet"
_RISK: Final = "risk.parquet"
_MODEL: Final = "risk_model.json"
_CONTEXT: Final = "context.gpkg"
_VALIDATION: Final = "validation.json"
_FEATURE_RECORD: Final = "features.json"
_TILES: Final = {name: f"tiles/{name}" for name in TILE_MEDIA_TYPES}
REQUIRED_OUTPUTS: Final = (
    _FEATURES,
    _EXCLUDED,
    _RISK,
    _MODEL,
    _CONTEXT,
    _FEATURE_RECORD,
    *_TILES.values(),
)
OPTIONAL_OUTPUTS: Final = (_VALIDATION,)

_ZONE_TERRAIN: Final = ("elevation_m", "slope_deg", "dist_water_m")
_SCORE_NAMES: Final = (
    "risk_score",
    "environment_score",
    "data_confidence",
    "prediction_uncertainty",
    *(score_column(kind) for kind in HERITAGE_TYPE_KEYS),
    *(nearest_column(kind) for kind in HERITAGE_TYPE_KEYS),
)
_LEVEL_NAMES: Final = ("risk_level", "environment_level", "confidence_level", "uncertainty_level")

Fingerprint = tuple[tuple[int, int] | None, ...]


def fingerprint(build_dir: Path) -> Fingerprint:
    """읽는 파일의 크기와 수정 시각. 읽기에 실패한 뒤 파일이 바뀌었는지 보는 데 쓴다."""
    result: list[tuple[int, int] | None] = []
    for name in (*REQUIRED_OUTPUTS, *OPTIONAL_OUTPUTS):
        try:
            stat = (build_dir / name).stat()
        except OSError:
            result.append(None)
        else:
            result.append((stat.st_size, stat.st_mtime_ns))
    return tuple(result)


def _parse[T](label: str, action: Callable[[], T]) -> T:
    """파일을 해석하다가 난 오류는 모두 '쓸 수 없는 결과'다."""
    try:
        return action()
    except DataNotReadyError:
        raise
    except Exception as error:
        raise DataNotReadyError(
            f"{label}을(를) 해석하지 못했습니다: {type(error).__name__}: {error}"
        ) from error


def _read_output(build_dir: Path, manifest: ManifestDocument, name: str) -> bytes:
    record = manifest.outputs.get(name)
    if record is None:
        raise DataNotReadyError(f"manifest에 없는 산출물이 필요합니다: {name}")
    try:
        data = (build_dir / name).read_bytes()
    except FileNotFoundError:
        raise DataNotReadyError(f"산출물 파일이 없습니다: {name}") from None
    except OSError as error:
        raise DataNotReadyError(
            f"산출물 파일을 읽지 못했습니다: {name}: {error}", transient=True
        ) from error
    if len(data) != record.size_bytes or hashlib.sha256(data).hexdigest() != record.sha256:
        raise DataNotReadyError(f"manifest와 내용이 다른 파일입니다: {name}")
    return data


def load_model_comparison(build_dir: Path, analysis_id: str) -> ModelComparisonDocument | None:
    """`model_comparison.json`. 없거나 다른 분석의 비교면 None.

    `chigis build` 뒤에 따로 만드는 파일이라 manifest에 없다. 읽을 수 없거나 형식이 어긋나면
    `DataNotReadyError`다.
    """
    try:
        data = (build_dir / COMPARISON_FILE).read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise DataNotReadyError(
            f"{COMPARISON_FILE}을 읽지 못했습니다: {error}", transient=True
        ) from error
    header = _parse(COMPARISON_FILE, lambda: ComparisonHeader.model_validate_json(data))
    if header.analysis_id != analysis_id:
        return None
    return _parse(COMPARISON_FILE, lambda: ModelComparisonDocument.model_validate_json(data))


def _read_table(name: str, data: bytes, columns: Sequence[str]) -> pa.Table:
    present = pq.read_schema(pa.BufferReader(data)).names
    missing = [column for column in columns if column not in present]
    if missing:
        raise DataNotReadyError(f"{name}에 필요한 열이 없습니다: {', '.join(missing)}")
    # 여러 스레드로 읽으면 할당기가 스레드마다 메모리를 붙잡아 서버가 수십 MB 더 쓴다.
    table = pq.read_table(pa.BufferReader(data), columns=list(columns), use_threads=False)
    for column in columns:
        if table.column(column).null_count:
            raise DataNotReadyError(f"{name}의 {column}에 빈 값이 있습니다.")
    return table


def _array(table: pa.Table, name: str, column: str, dtype: type[np.generic]) -> NDArray[Any]:
    values = np.asarray(table.column(column).to_numpy(), dtype=dtype)
    if np.issubdtype(values.dtype, np.floating) and not np.isfinite(values).all():
        raise DataNotReadyError(f"{name}의 {column}에 숫자가 아닌 값이 있습니다.")
    values.flags.writeable = False
    return values


def _check_model(manifest: ManifestDocument, model: ModelDocument) -> None:
    for field in ("analysis_id", "model_version", "feature_set_version", "data_status"):
        if getattr(model, field) != getattr(manifest, field):
            raise DataNotReadyError(f"{_MODEL}의 {field}가 manifest와 다릅니다.")
    if sorted(item.key for item in model.heritage_types) != sorted(HERITAGE_TYPE_KEYS):
        raise DataNotReadyError(f"{_MODEL}의 heritage_types가 네 유형이 아닙니다.")
    if sorted(item.key for item in model.metrics) != sorted(METRIC_KEYS):
        raise DataNotReadyError(f"{_MODEL}의 metrics가 세 지표가 아닙니다.")
    components = {item.key for item in model.components}
    for item in model.heritage_types:
        if not set(item.components) <= components:
            raise DataNotReadyError(f"{_MODEL}에 {item.key}의 구성 요소 설명이 없습니다.")
        factors = item.environment_factors
        if "environment" in item.components and not factors:
            raise DataNotReadyError(f"{_MODEL}에 {item.key}의 environment_factors가 없습니다.")
        if any(len(factor.bins) != len(factor.edges) + 1 for factor in factors or []):
            raise DataNotReadyError(f"{_MODEL}의 {item.key} 구간 수가 경계와 맞지 않습니다.")
    if any(len(rule.grades) != len(rule.edges) + 1 for rule in model.rule.features):
        raise DataNotReadyError(f"{_MODEL}의 입지 규칙 등급 수가 경계와 맞지 않습니다.")


def _missing_inputs(
    model: ModelDocument, record: FeaturesDocument
) -> tuple[MissingInputReason, ...]:
    """분석에 넣지 못한 입력. 키·이름·순서는 risk_model.json, 이유는 features.json의 설명이다."""
    reasons = [
        (item.name, item.description) for item in record.features if item.status == "missing"
    ]
    if sorted(key for key, _ in reasons) != sorted(item.key for item in model.missing_inputs):
        raise DataNotReadyError(
            f"{_FEATURE_RECORD}의 missing 항목이 {_MODEL}의 missing_inputs와 다릅니다."
        )
    reason_of = dict(reasons)
    return tuple(
        MissingInputReason(item.key, item.name, reason_of[item.key])
        for item in model.missing_inputs
    )


def _feature_names(model: ModelDocument) -> tuple[str, ...]:
    """응답에 값을 싣는 피처(지형, 환경 요인, 입지 규칙)와 구역 분석의 지형 열."""
    names = [
        *_ZONE_TERRAIN,
        *(item.key for item in model.terrain),
        *(
            factor.feature
            for item in model.heritage_types
            for factor in item.environment_factors or []
        ),
        *(rule.feature for rule in model.rule.features),
    ]
    return tuple(dict.fromkeys(names))


def _cell_columns(
    manifest: ManifestDocument, model: ModelDocument, files: dict[str, bytes]
) -> CellColumns:
    """`files`에서 두 표의 바이트를 꺼내 쓴다. 표로 만든 바이트는 바로 놓아 최대 메모리를 낮춘다."""
    feature_names = _feature_names(model)
    components = [
        component_column(item.key, part)
        for item in model.heritage_types
        for part in item.components
    ]
    deductions = [item.column for item in model.confidence.cell_deductions]
    score_names = tuple(dict.fromkeys((*_SCORE_NAMES, *components, *deductions)))

    features = _parse(
        _FEATURES,
        lambda: _read_table(
            _FEATURES, files.pop(_FEATURES), ("cell_id", "easting", "northing", *feature_names)
        ),
    )
    risk = _parse(
        _RISK,
        lambda: _read_table(
            _RISK, files.pop(_RISK), ("cell_id", "dominant_type", *score_names, *_LEVEL_NAMES)
        ),
    )
    counts = {
        _MODEL: model.grid.cell_count,
        _FEATURES: features.num_rows,
        _RISK: risk.num_rows,
    }
    for name, count in counts.items():
        if count != manifest.cell_count:
            raise DataNotReadyError(
                f"{name}의 격자 수({count})가 manifest({manifest.cell_count})와 다릅니다."
            )
    cell_id = features.column("cell_id").to_pylist()
    if risk.column("cell_id").to_pylist() != cell_id:
        raise DataNotReadyError(f"{_RISK}의 격자 순서가 {_FEATURES}와 다릅니다.")
    types = risk.column("dominant_type").to_pylist()
    if not set(types) <= set(HERITAGE_TYPE_KEYS):
        raise DataNotReadyError(f"{_RISK}의 dominant_type에 알 수 없는 유형이 있습니다.")
    # 격자마다 같은 글자를 따로 두지 않고 유형 코드 하나를 함께 쓴다.
    same = {key: key for key in HERITAGE_TYPE_KEYS}
    dominant_type = tuple(same[value] for value in types)
    del types

    def build() -> CellColumns:
        levels = {name: _array(risk, _RISK, name, np.int8) for name in _LEVEL_NAMES}
        if any(((values < 1) | (values > 5)).any() for values in levels.values()):
            raise DataNotReadyError(f"{_RISK}의 등급은 1–5여야 합니다.")
        return CellColumns(
            cell_id=tuple(cell_id),
            easting=_array(features, _FEATURES, "easting", np.int64),
            northing=_array(features, _FEATURES, "northing", np.int64),
            dominant_type=dominant_type,
            scores={name: _array(risk, _RISK, name, np.float32) for name in score_names},
            levels=levels,
            features={
                name: _array(features, _FEATURES, name, np.float32) for name in feature_names
            },
        )

    return _parse("격자 표", build)


def _read_heritage(data: bytes) -> gpd.GeoDataFrame:
    # GDAL은 확장자로 형식을 확인하므로, 해시를 확인한 바이트를 .gpkg 임시 파일로 옮겨 읽는다.
    with tempfile.TemporaryDirectory(prefix="chigis-") as folder:
        path = Path(folder) / _CONTEXT
        path.write_bytes(data)
        return gpd.read_file(path, layer="heritage")


def _zone_context(
    model: ModelDocument,
    analysis: AnalysisInfo,
    columns: CellColumns,
    excluded: pa.Table,
    context_data: bytes,
) -> ZoneContext:
    heritage = _parse(_CONTEXT, lambda: _read_heritage(context_data))

    def build() -> ZoneContext:
        values: Mapping[str, Any] = {
            # object로 두면 ID 글자를 복사하지 않고 격자 색인과 함께 쓴다.
            "cell_id": pd.Series(columns.cell_id, dtype=object),
            "easting": columns.easting,
            "northing": columns.northing,
            **columns.features,
            **columns.scores,
            **columns.levels,
        }
        return ZoneContext(
            cells=pd.DataFrame({name: values[name] for name in CELL_COLUMNS}),
            excluded=excluded.to_pandas(),
            heritage=heritage,
            classes={item.key: item.classes for item in model.metrics},
            analysis=analysis,
            limitations=tuple(dict.fromkeys((*model.limitations, *ZONE_LIMITATIONS))),
            source_ids=tuple(model.source_ids),
        )

    return _parse("구역 분석 자료", build)


def load_snapshot(build_dir: Path, manifest_bytes: bytes) -> AnalysisSnapshot:
    """manifest가 가리키는 산출물을 모두 읽는다. 실패하면 `DataNotReadyError`."""
    manifest = _parse("manifest.json", lambda: ManifestDocument.model_validate_json(manifest_bytes))
    names = [*REQUIRED_OUTPUTS, *(n for n in OPTIONAL_OUTPUTS if n in manifest.outputs)]
    files = {name: _read_output(build_dir, manifest, name) for name in names}

    model = _parse(_MODEL, lambda: ModelDocument.model_validate_json(files[_MODEL]))
    _check_model(manifest, model)
    feature_record = _parse(
        _FEATURE_RECORD,
        lambda: FeaturesDocument.model_validate_json(files[_FEATURE_RECORD]),
    )
    missing_inputs = _missing_inputs(model, feature_record)
    validation = None
    if _VALIDATION in files:
        validation = _parse(
            _VALIDATION, lambda: ValidationDocument.model_validate_json(files[_VALIDATION])
        )
        if validation.analysis_id != manifest.analysis_id:
            raise DataNotReadyError(f"{_VALIDATION}의 analysis_id가 manifest와 다릅니다.")

    analysis = AnalysisInfo(
        analysis_id=manifest.analysis_id,
        created_at=manifest.created_at.astimezone(UTC),
        model_version=manifest.model_version,
        feature_set_version=manifest.feature_set_version,
        data_status=manifest.data_status,
    )
    columns = _cell_columns(manifest, model, files)
    excluded = _parse(
        _EXCLUDED, lambda: _read_table(_EXCLUDED, files.pop(_EXCLUDED), EXCLUDED_COLUMNS)
    )
    context = _zone_context(model, analysis, columns, excluded, files.pop(_CONTEXT))
    cells = CellLookup(
        columns,
        grid=GridSpec(model.grid.cell_size_m),
        water_ids=excluded.column("cell_id").to_pylist(),
        components={item.key: tuple(item.components) for item in model.heritage_types},
        deductions={item.key: item.column for item in model.confidence.cell_deductions},
    )
    inputs = {
        dataset_id: None if record.retrieved_at is None else record.retrieved_at.astimezone(UTC)
        for dataset_id, record in manifest.inputs.items()
    }
    pa.default_memory_pool().release_unused()  # 읽는 데만 쓴 버퍼를 운영체제에 돌려준다.
    return AnalysisSnapshot(
        analysis=analysis,
        model=model,
        validation=validation,
        missing_inputs=missing_inputs,
        inputs=MappingProxyType(inputs),
        cells=cells,
        heritage=HeritageIndex(context.heritage),
        zone_context=context,
        tiles=MappingProxyType(
            {
                name: Tile(name, files[path], manifest.outputs[path].sha256, TILE_MEDIA_TYPES[name])
                for name, path in _TILES.items()
            }
        ),
    )
