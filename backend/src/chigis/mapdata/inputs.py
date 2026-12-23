"""지도 자료의 입력: 분석 결과(build)와 원자료(raw).

지도와 목록이 분석 결과와 어긋나지 않도록, 원자료가 위험도를 산출할 때 읽은 것과 같은 파일인지,
격자 표와 위험도 결과가 같은 분석의 것인지 확인하면서 읽는다.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from chigis.catalog.manifest import sha256_of
from chigis.geo.build import EXCLUDED_FILE, FEATURES_FILE, verify_outputs
from chigis.geo.vectors import BOUNDARY_LAYER, WATERWAYS_LAYER, read_boundary, read_waterways
from chigis.mapdata.models import HeritageShape, Waterway
from chigis.risk.analysis import analysis_id
from chigis.risk.errors import RiskInputError
from chigis.risk.heritage_types import clean_text
from chigis.risk.inputs import (
    ATTRIBUTES,
    CITY_BOUNDARY,
    HERITAGE_BOUNDARY,
    WATERWAYS,
    RawFile,
    analysis_hashes,
    missing_message,
)
from chigis.risk.outputs import MODEL_FILE, RISK_FILE, check_risk_table
from chigis.risk.sites import BOUNDARY_LAYER as HERITAGE_LAYER
from chigis.risk.sites import HeritageData, HeritageRecord, load_heritage

IntArray = NDArray[np.int64]

MAP_RAW_FILES: Final = (HERITAGE_BOUNDARY, ATTRIBUTES, CITY_BOUNDARY, WATERWAYS)
REBUILD_HINT: Final = "backend 폴더에서 `uv run chigis build`로 처음부터 다시 만드세요."


@dataclass(frozen=True, eq=False)
class MapInputs:
    table: pa.Table  # risk.parquet. 행 순서는 easting·northing과 같다.
    easting: IntArray
    northing: IntArray
    excluded_easting: IntArray
    excluded_northing: IntArray
    excluded_reasons: list[str]
    city: BaseGeometry
    city_name: str
    waterways: tuple[Waterway, ...]
    shapes: tuple[HeritageShape, ...]


def _read_model(build_dir: Path) -> dict[str, Any]:
    path = build_dir / MODEL_FILE
    try:
        model = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RiskInputError(f"{MODEL_FILE}을 읽을 수 없습니다: {error}") from error
    needed = {"analysis_id", "grid", "inputs", "parameters", "sites"}
    if not isinstance(model, dict) or not needed <= model.keys():
        raise RiskInputError(f"{MODEL_FILE}의 형식이 올바르지 않습니다. {REBUILD_HINT}")
    return model


def _check_raw(raw_dir: Path, model: dict[str, Any]) -> None:
    """읽을 원자료가 있고 분석에 쓴 것과 같은 파일(SHA-256)인지 확인한다."""
    missing: Sequence[RawFile] = [f for f in MAP_RAW_FILES if not f.path(raw_dir).is_file()]
    if missing:
        raise RiskInputError(missing_message(raw_dir, missing))
    stale = []
    for item in MAP_RAW_FILES:
        recorded = model["inputs"].get(item.dataset_id, {}).get("files", {}).get(item.name)
        if recorded != sha256_of(item.path(raw_dir)):
            stale.append(item.key)
    if stale:
        raise RiskInputError(
            f"위험도를 산출한 뒤 입력 파일이 바뀌었습니다: {', '.join(stale)}. {REBUILD_HINT}"
        )


def _check_same_analysis(
    model: dict[str, Any], metadata: dict[str, Any], heritage: HeritageData, city: BaseGeometry
) -> None:
    """격자 표와 원자료의 내용으로 계산한 분석 ID가 risk_model.json의 것과 같아야 한다.

    수계는 분석 ID에 직접 들어가지 않고 하천 거리를 담은 격자 표를 통해서만 반영된다. 파일이
    그대로인지는 `_check_raw`가 확인한다.
    """
    hashes = analysis_hashes(
        metadata["outputs"]["features"]["sha256"],
        metadata["outputs"]["excluded_cells"]["sha256"],
        heritage,
        city,
    )
    if analysis_id(hashes, model["parameters"]) != model["analysis_id"]:
        raise RiskInputError(f"격자 표와 위험도 결과가 서로 다른 분석의 것입니다. {REBUILD_HINT}")


def _read_cells(build_dir: Path, model: dict[str, Any]) -> tuple[pa.Table, IntArray, IntArray]:
    """위험도 표와 격자의 왼쪽 아래 좌표. 격자 순서와 수가 맞아야 한다."""
    features = pq.read_table(build_dir / FEATURES_FILE, columns=["cell_id", "easting", "northing"])
    try:
        table = pq.read_table(build_dir / RISK_FILE)
    except (OSError, pa.ArrowException) as error:
        raise RiskInputError(f"{RISK_FILE}을 읽을 수 없습니다: {error}") from error
    if table.num_rows != model["grid"].get("cell_count"):
        raise RiskInputError(f"{RISK_FILE}의 행 수가 격자 수와 다릅니다. {REBUILD_HINT}")
    check_risk_table(table, features.column("cell_id").to_pylist())
    return (
        table,
        np.asarray(features.column("easting").to_numpy(), dtype=np.int64),
        np.asarray(features.column("northing").to_numpy(), dtype=np.int64),
    )


def _read_excluded(build_dir: Path) -> tuple[IntArray, IntArray, list[str]]:
    table = pq.read_table(build_dir / EXCLUDED_FILE, columns=["easting", "northing", "reason"])
    return (
        np.asarray(table.column("easting").to_numpy(), dtype=np.int64),
        np.asarray(table.column("northing").to_numpy(), dtype=np.int64),
        table.column("reason").to_pylist(),
    )


def _text(value: object) -> str | None:
    return clean_text(value) if isinstance(value, str) else None


def _read_city(path: Path) -> tuple[BaseGeometry, str]:
    geometry = read_boundary(path)
    frame = gpd.read_file(path, layer=BOUNDARY_LAYER)
    name = _text(frame["name"].iloc[0]) if "name" in frame.columns else None
    if name is None:
        raise RiskInputError(f"행정경계 자료에 이름(name)이 없습니다: {path}")
    return geometry, name


def _read_waterways(path: Path) -> tuple[Waterway, ...]:
    read_waterways(path)  # 좌표계·kind·도형 종류를 분석과 같은 규칙으로 확인한다.
    frame = gpd.read_file(path, layer=WATERWAYS_LAYER)
    names = frame["name"] if "name" in frame.columns else [None] * len(frame)
    return tuple(
        Waterway(kind, _text(name), geometry)
        for kind, name, geometry in zip(frame["kind"], names, frame.geometry, strict=True)
    )


def _read_shapes(
    raw_dir: Path, model: dict[str, Any], records: Sequence[HeritageRecord]
) -> tuple[HeritageShape, ...]:
    """지정·보호구역마다 하나. 이름·시대는 분석과 같은 읽기 규칙, 유형은 분석 결과를 따른다."""
    by_code = {record.code: record for record in records}
    types = {site["code"]: site["type"] for site in model["sites"]}
    frame = gpd.read_file(HERITAGE_BOUNDARY.path(raw_dir), layer=HERITAGE_LAYER)
    shapes = []
    for code, zone_kind, geometry in zip(
        frame["heritage_code"].astype(str), frame["zone_kind"], frame.geometry, strict=True
    ):
        record = by_code[code]
        if not isinstance(geometry, Polygon | MultiPolygon):
            raise RiskInputError(f"유산 {code}의 구역 도형이 면이 아닙니다: {geometry.geom_type}")
        if code not in types:
            raise RiskInputError(f"위험도 분석에 없는 유산 코드입니다: {code}. {REBUILD_HINT}")
        if record.name is None or record.designation_name is None:
            raise RiskInputError(f"유산 {code}의 이름이나 지정 종목이 없습니다.")
        shapes.append(
            HeritageShape(
                code,
                zone_kind,
                geometry,
                record.name,
                record.designation_name,
                types[code],
                record.era,
            )
        )
    return tuple(shapes)


def load_map_inputs(raw_dir: Path, build_dir: Path) -> MapInputs:
    """입력이 서로 같은 분석의 것인지 확인하고 읽는다."""
    metadata = verify_outputs(build_dir)
    model = _read_model(build_dir)
    _check_raw(raw_dir, model)
    heritage = load_heritage(HERITAGE_BOUNDARY.path(raw_dir), ATTRIBUTES.path(raw_dir))
    city, city_name = _read_city(CITY_BOUNDARY.path(raw_dir))
    _check_same_analysis(model, metadata, heritage, city)
    table, easting, northing = _read_cells(build_dir, model)
    excluded_easting, excluded_northing, reasons = _read_excluded(build_dir)
    return MapInputs(
        table=table,
        easting=easting,
        northing=northing,
        excluded_easting=excluded_easting,
        excluded_northing=excluded_northing,
        excluded_reasons=reasons,
        city=city,
        city_name=city_name,
        waterways=_read_waterways(WATERWAYS.path(raw_dir)),
        shapes=_read_shapes(raw_dir, model, heritage.records),
    )
