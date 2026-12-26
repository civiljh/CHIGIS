"""입력 읽기: `data/build`의 도형과 manifest, `data/raw`의 속성과 설명문.

도형과 속성은 분석 ID를 만든 것과 같은 파일인지 manifest의 SHA-256으로 확인한다. 설명문은 분석에
쓰지 않았으므로 이 결과에 SHA-256만 적는다.
"""

import hashlib
import json
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, cast, get_args

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import ANALYSIS_EPSG
from chigis.graph.errors import GraphError
from chigis.graph.spatial import SiteShape, site_shape
from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.xml import parse_xml
from chigis.mapdata.build import CONTEXT_FILE
from chigis.mapdata.context import HERITAGE_COLUMNS, HERITAGE_LAYER
from chigis.mapdata.layers import primary_shapes
from chigis.mapdata.models import HeritageShape
from chigis.risk.manifest import MANIFEST_FILE
from chigis.risk.sites import ZONE_DESIGNATED, ZONE_KINDS
from chigis.zone.models import HeritageTypeKey

ATTRIBUTES_DATASET: Final = "khs_heritage_attributes"
ATTRIBUTES_FILE: Final = "attributes.json"

_BUILD_HINT: Final = "backend 폴더에서 `uv run chigis build`를 먼저 실행하세요."
_FETCH_HINT: Final = (
    "backend 폴더에서 `uv run chigis fetch --only khs_heritage_attributes`를 먼저 실행하세요."
)


@dataclass(frozen=True)
class Site:
    """지정유산 하나(코드 단위)."""

    code: str
    name: str
    designation: str
    type: HeritageTypeKey | None
    era: str | None
    relocated: bool
    shape: SiteShape
    marker: BaseGeometry  # 대표점을 잡는 도형: 지정구역, 없으면 보호구역(지도의 점과 같다)
    description: str  # 상세 응답의 설명문(HTML 조각)


@dataclass(frozen=True)
class Sources:
    analysis_id: str
    context_sha256: str
    attributes_sha256: str
    descriptions_sha256: str
    sites: tuple[Site, ...]  # 코드 순


def _read_bytes(path: Path, hint: str) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        raise GraphError(f"{path.name}이(가) 없습니다: {path}. {hint}") from None


def _read_json(data: bytes, name: str, hint: str) -> dict[str, Any]:
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise GraphError(f"{name}을 읽을 수 없습니다: {error}. {hint}") from error
    if not isinstance(document, dict):
        raise GraphError(f"{name}의 형식이 올바르지 않습니다. {hint}")
    return document


def _check_hash(data: bytes, recorded: object, name: str) -> str:
    digest = hashlib.sha256(data).hexdigest()
    if digest != recorded:
        raise GraphError(
            f"{name}이(가) data/build/{MANIFEST_FILE}에 적힌 것과 다릅니다. {_BUILD_HINT}"
        )
    return digest


def _text(value: object, column: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GraphError(f"{CONTEXT_FILE}의 {column}에 비어 있는 값이 있습니다. {_BUILD_HINT}")
    return value


def _optional_text(value: object, column: str) -> str | None:
    if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
        return None
    return _text(value, column)


def _read_context(data: bytes) -> list[HeritageShape]:
    # GDAL은 확장자로 형식을 확인하므로, 해시를 확인한 바이트를 임시 파일로 옮겨 읽는다.
    with tempfile.TemporaryDirectory(prefix="chigis-") as folder:
        path = Path(folder) / CONTEXT_FILE
        path.write_bytes(data)
        frame = gpd.read_file(path, layer=HERITAGE_LAYER)
    missing = [c for c in (*HERITAGE_COLUMNS, "geometry") if c not in frame.columns]
    if missing or frame.crs is None or frame.crs.to_epsg() != ANALYSIS_EPSG:
        raise GraphError(f"{CONTEXT_FILE}의 heritage 레이어 형식이 다릅니다. {_BUILD_HINT}")
    shapes = []
    for row in frame.to_dict("records"):
        geometry = row["geometry"]
        if not isinstance(geometry, Polygon | MultiPolygon) or not geometry.is_valid:
            raise GraphError(f"{CONTEXT_FILE}에 올바른 면이 아닌 도형이 있습니다. {_BUILD_HINT}")
        kind = _text(row["zone_kind"], "zone_kind")
        code = _text(row["heritage_code"], "heritage_code")
        # 코드는 설명문의 파일 이름이 되므로 숫자만 받는다.
        if kind not in ZONE_KINDS or not code.isdigit():
            raise GraphError(f"{CONTEXT_FILE}의 heritage 레이어 값이 다릅니다. {_BUILD_HINT}")
        shapes.append(
            HeritageShape(
                code=code,
                zone_kind=kind,
                geometry=geometry,
                name=_text(row["name"], "name"),
                designation=_text(row["designation_name"], "designation_name"),
                type=_optional_text(row["type"], "type"),
                era=_optional_text(row["era"], "era"),
            )
        )
    if not shapes:
        raise GraphError(f"{CONTEXT_FILE}에 지정·보호구역이 없습니다. {_BUILD_HINT}")
    return shapes


def _description(raw_dir: Path, code: str) -> str:
    path = raw_dir / "detail" / f"{code}.xml"
    data = _read_bytes(path, _FETCH_HINT)
    try:
        root = parse_xml(data, label=f"상세 응답 {path.name}")
    except InvalidDownloadError as error:
        raise GraphError(f"{error} {_FETCH_HINT}") from error
    found = root.findall(".//content")
    if len(found) != 1:
        raise GraphError(f"{path.name}의 설명문 항목이 하나가 아닙니다. {_FETCH_HINT}")
    return found[0].text or ""


def _relocated(attributes: Mapping[str, Any], code: str) -> bool:
    entry = attributes.get(code)
    value = entry.get("relocated") if isinstance(entry, dict) else None
    if not isinstance(value, bool):
        raise GraphError(f"{ATTRIBUTES_FILE}에 {code}의 속성이 없습니다. {_FETCH_HINT}")
    return value


def _heritage_type(value: str | None) -> HeritageTypeKey | None:
    if value is None:
        return None
    if value not in get_args(HeritageTypeKey):
        raise GraphError(f"{CONTEXT_FILE}에 모르는 유형이 있습니다. {_BUILD_HINT}")
    return cast(HeritageTypeKey, value)


def _sites(
    shapes: list[HeritageShape], attributes: Mapping[str, Any], raw_dir: Path
) -> tuple[Site, ...]:
    sites = []
    for primary in primary_shapes(shapes):
        rows = [s for s in shapes if s.code == primary.code]
        shape = site_shape(
            primary.code,
            [s.geometry for s in rows if s.zone_kind == ZONE_DESIGNATED],
            [s.geometry for s in rows if s.zone_kind != ZONE_DESIGNATED],
        )
        sites.append(
            Site(
                code=primary.code,
                name=primary.name,
                designation=primary.designation,
                type=_heritage_type(primary.type),
                era=primary.era,
                relocated=_relocated(attributes, primary.code),
                shape=shape,
                marker=primary.geometry,
                description=_description(raw_dir, primary.code),
            )
        )
    return tuple(sorted(sites, key=lambda s: s.code))


def _descriptions_digest(sites: tuple[Site, ...]) -> str:
    digest = hashlib.sha256()
    for site in sites:
        digest.update(f"{site.code}\n{site.description}\n".encode())
    return digest.hexdigest()


def load_sources(data_dir: Path) -> Sources:
    build_dir = data_dir / "build"
    raw_dir = data_dir / "raw" / ATTRIBUTES_DATASET
    manifest = _read_json(
        _read_bytes(build_dir / MANIFEST_FILE, _BUILD_HINT), MANIFEST_FILE, _BUILD_HINT
    )
    try:
        analysis_id = str(manifest["analysis_id"])
        context_recorded = manifest["outputs"][CONTEXT_FILE]["sha256"]
        attributes_recorded = manifest["inputs"][ATTRIBUTES_DATASET]["files"][ATTRIBUTES_FILE]
    except (KeyError, TypeError) as error:
        raise GraphError(f"{MANIFEST_FILE}의 형식이 올바르지 않습니다. {_BUILD_HINT}") from error
    context = _read_bytes(build_dir / CONTEXT_FILE, _BUILD_HINT)
    context_sha256 = _check_hash(context, context_recorded, CONTEXT_FILE)
    attribute_bytes = _read_bytes(raw_dir / ATTRIBUTES_FILE, _FETCH_HINT)
    attributes_sha256 = _check_hash(attribute_bytes, attributes_recorded, ATTRIBUTES_FILE)
    attributes = _read_json(attribute_bytes, ATTRIBUTES_FILE, _FETCH_HINT)
    sites = _sites(_read_context(context), attributes, raw_dir)
    return Sources(
        analysis_id=analysis_id,
        context_sha256=context_sha256,
        attributes_sha256=attributes_sha256,
        descriptions_sha256=_descriptions_digest(sites),
        sites=sites,
    )
