"""위험도 산출의 입력: 격자 피처, 지정유산 경계·속성, 시 경계.

분석 ID에는 파일 바이트가 아니라 분석에 쓰는 내용을 넣는다(`analysis_hashes`). GeoPackage는 저장
시각을 파일에 남기므로 값이 모두 같아도 다시 만들면 바이트가 달라지기 때문이다. manifest와
risk_model.json의 `inputs`에는 출처를 확인할 수 있게 원본 파일의 SHA-256을 남긴다. 수집일은
`raw/<id>/manifest.json`의 `retrieved_at`만 쓰며 없으면 `null`이다(파일 수정 시각은 받은 시각이
아니다).
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, fields, is_dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pyarrow.parquet as pq
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.catalog.manifest import MANIFEST_FILENAME, ManifestError, read_manifest, sha256_of
from chigis.geo.build import EXCLUDED_FILE, FEATURES_FILE, verify_outputs
from chigis.geo.features import DEM_DATASET, LANDCOVER_DATASET, OSM_DATASET
from chigis.geo.vectors import read_boundary
from chigis.ingest.khs_attributes import ATTRIBUTES_ID
from chigis.ingest.khs_attributes import OUTPUT_NAME as ATTRIBUTES_NAME
from chigis.ingest.khs_boundary import BOUNDARY_ID
from chigis.ingest.khs_boundary import OUTPUT_NAME as HERITAGE_BOUNDARY_NAME
from chigis.risk.errors import RiskInputError
from chigis.risk.sites import HeritageData, load_heritage

IntArray = NDArray[np.int64]
FloatArray = NDArray[np.float64]

# features.parquet에서 읽는 열. 환경·규칙은 지형 4개, 신뢰도는 토지피복 비율 2개를 쓴다.
FEATURE_COLUMNS: Final = (
    "elevation_m",
    "slope_deg",
    "relief_500m",
    "dist_water_m",
    "tree_fraction",
    "built_fraction",
)


@dataclass(frozen=True)
class RawFile:
    dataset_id: str
    name: str

    @property
    def key(self) -> str:
        return f"{self.dataset_id}/{self.name}"

    def path(self, raw_dir: Path) -> Path:
        return raw_dir / self.dataset_id / self.name


HERITAGE_BOUNDARY: Final = RawFile(BOUNDARY_ID, HERITAGE_BOUNDARY_NAME)
ATTRIBUTES: Final = RawFile(ATTRIBUTES_ID, ATTRIBUTES_NAME)
CITY_BOUNDARY: Final = RawFile(OSM_DATASET, "boundary.gpkg")
WATERWAYS: Final = RawFile(OSM_DATASET, "waterways.gpkg")
DEM: Final = RawFile(DEM_DATASET, "dem.tif")
LANDCOVER: Final = RawFile(LANDCOVER_DATASET, "landcover.tif")
# 격자 피처 산출이 읽는 파일. features.json의 `input_sha256`과 같아야 한다.
FEATURE_INPUTS: Final = (CITY_BOUNDARY, WATERWAYS, DEM, LANDCOVER)
# `chigis build` 전체에 필요한 파일
RAW_FILES: Final = (HERITAGE_BOUNDARY, ATTRIBUTES, *FEATURE_INPUTS)
SOURCE_IDS: Final = tuple(dict.fromkeys(item.dataset_id for item in RAW_FILES))
# `analysis_hashes`에서 원자료 내용의 해시를 담는 이름(두 표는 파일 이름을 쓴다)
HERITAGE_CONTENT: Final = "heritage_content"
CITY_BOUNDARY_CONTENT: Final = "city_boundary_content"


def missing_files(raw_dir: Path) -> list[RawFile]:
    return [item for item in RAW_FILES if not item.path(raw_dir).is_file()]


def missing_message(raw_dir: Path, missing: Sequence[RawFile]) -> str:
    """없는 파일과 만드는 방법."""
    listing = "\n".join(f"- {item.path(raw_dir)}" for item in missing)
    ids = " ".join(dict.fromkeys(item.dataset_id for item in missing))
    return (
        f"입력 파일이 없습니다:\n{listing}\n"
        f"backend 폴더에서 `uv run chigis fetch --only {ids}`를 실행해 받으세요."
    )


@dataclass(frozen=True, eq=False)
class RiskInputs:
    cell_ids: list[str]
    easting: IntArray
    northing: IntArray
    features: dict[str, NDArray[np.floating]]
    heritage: HeritageData
    city_boundary: BaseGeometry
    feature_set_version: str
    excluded_count: int
    hashes: dict[str, str]  # 분석 ID에 넣는 값(`analysis_hashes`)
    datasets: dict[str, dict[str, Any]]  # dataset_id → {retrieved_at, files}


def _encode(value: object) -> object:
    """JSON이 모르는 값. 기록은 모든 항목을, 도형은 2차원 WKB(바이트 순서 고정)를 넣는다.

    좌표는 반올림하지 않는다. 모르는 종류의 값은 빠뜨리지 않고 오류를 낸다.
    """
    if isinstance(value, BaseGeometry):
        return shapely.to_wkb(value, hex=True, output_dimension=2, byte_order=1)
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    raise TypeError(f"분석 ID에 넣는 방법을 모르는 값입니다: {type(value).__name__}")


def _canonical(value: object) -> str:
    return json.dumps(
        value,
        default=_encode,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _heritage_digest(heritage: HeritageData) -> str:
    content: dict[str, object] = {}
    for field in fields(heritage):
        value = getattr(heritage, field.name)
        # 유산 기록과 구역 도형의 묶음은 파일의 행 순서와 무관해야 하므로 정렬한다.
        content[field.name] = sorted(map(_canonical, value)) if isinstance(value, tuple) else value
    return _digest(_canonical(content))


def analysis_hashes(
    features_sha256: str,
    excluded_sha256: str,
    heritage: HeritageData,
    city_boundary: BaseGeometry,
) -> dict[str, str]:
    """분석 ID에 넣는 네 값. 파일을 읽지 않는다. 분석 결과를 다시 확인하는 쪽도 이 함수를 쓴다.

    두 표는 파일의 SHA-256이다(내용이 같으면 바이트도 같다). 유산과 시 경계는 저장 시각 같은
    분석과 무관한 것이 섞이지 않게 분석이 읽은 값으로 해시를 만든다.
    """
    return {
        FEATURES_FILE: features_sha256,
        EXCLUDED_FILE: excluded_sha256,
        HERITAGE_CONTENT: _heritage_digest(heritage),
        CITY_BOUNDARY_CONTENT: _digest(_canonical(city_boundary)),
    }


def _retrieved_at(raw_dir: Path, dataset_id: str) -> str | None:
    path = raw_dir / dataset_id / MANIFEST_FILENAME
    try:
        manifest = read_manifest(path)
    except ManifestError as error:
        raise RiskInputError(f"수집 기록을 읽을 수 없습니다: {path} ({error})") from error
    if manifest is None:
        return None
    return manifest.retrieved_at.strftime("%Y-%m-%dT%H:%M:%SZ")


def _datasets(raw_dir: Path, raw_hashes: dict[str, str]) -> dict[str, dict[str, Any]]:
    datasets: dict[str, dict[str, Any]] = {}
    for item in RAW_FILES:
        entry = datasets.setdefault(
            item.dataset_id,
            {"retrieved_at": _retrieved_at(raw_dir, item.dataset_id), "files": {}},
        )
        entry["files"][item.name] = raw_hashes[item.key]
    return datasets


def load_inputs(raw_dir: Path, build_dir: Path) -> RiskInputs:
    """입력을 읽고 서로 맞는지 확인한다.

    격자 표가 features.json의 기록과 다르거나, 격자를 만든 뒤 원본 파일이 바뀌었으면 멈춘다.
    """
    metadata = verify_outputs(build_dir)
    missing = missing_files(raw_dir)
    if missing:
        raise RiskInputError(missing_message(raw_dir, missing))
    raw_hashes = {item.key: sha256_of(item.path(raw_dir)) for item in RAW_FILES}
    recorded = metadata.get("input_sha256", {})
    stale = [item.key for item in FEATURE_INPUTS if recorded.get(item.key) != raw_hashes[item.key]]
    if stale:
        raise RiskInputError(
            f"격자 피처를 만든 뒤 입력 파일이 바뀌었습니다: {', '.join(stale)}. "
            "`uv run chigis build`로 처음부터 다시 만드세요."
        )
    table = pq.read_table(build_dir / FEATURES_FILE)
    lacking = [
        name
        for name in ("cell_id", "easting", "northing", *FEATURE_COLUMNS)
        if name not in table.column_names
    ]
    if lacking:
        raise RiskInputError(f"{FEATURES_FILE}에 열이 없습니다: {', '.join(lacking)}")
    heritage = load_heritage(HERITAGE_BOUNDARY.path(raw_dir), ATTRIBUTES.path(raw_dir))
    city_boundary = read_boundary(CITY_BOUNDARY.path(raw_dir))
    hashes = analysis_hashes(
        metadata["outputs"]["features"]["sha256"],
        metadata["outputs"]["excluded_cells"]["sha256"],
        heritage,
        city_boundary,
    )
    return RiskInputs(
        cell_ids=table.column("cell_id").to_pylist(),
        easting=np.asarray(table.column("easting").to_numpy(), dtype=np.int64),
        northing=np.asarray(table.column("northing").to_numpy(), dtype=np.int64),
        features={name: np.asarray(table.column(name).to_numpy()) for name in FEATURE_COLUMNS},
        heritage=heritage,
        city_boundary=city_boundary,
        feature_set_version=str(metadata["feature_set_version"]),
        excluded_count=int(metadata["water_excluded_count"]),
        hashes=hashes,
        datasets=_datasets(raw_dir, raw_hashes),
    )
