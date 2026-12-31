"""국가유산 지정구역·보호구역 경계(`khs_designated_boundary`).

국가유산청 지리정보 사이트의 시·군·구 다운로드(ZIP, 셰이프파일 6개 레이어, CP949)를 받아
`data/raw/khs_designated_boundary/boundary.gpkg`로 만든다. 받은 ZIP은 `source.zip`으로 남긴다.
"""

import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal
from urllib.parse import quote, urlencode

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import has_failure, run_boundary_checks
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import InvalidDownloadError, QualityFailedError
from chigis.ingest.files import (
    DownloadRecord,
    append_download_log,
    describe_output_file,
    describe_source_file,
    extract_zip,
    load_download_log,
    part_gpkg_path,
    remove_part_files,
    write_manifest,
)
from chigis.ingest.http import PendingDownload

BOUNDARY_ID: Final = "khs_designated_boundary"
SOURCE_NAME: Final = "source.zip"
OUTPUT_NAME: Final = "boundary.gpkg"
OUTPUT_LAYER: Final = "boundary"

DOWNLOAD_ENDPOINT: Final = "https://gis-heritage.go.kr/board/heritageDownload/downloadFilesAll2.do"
ZIP_MAX_BYTES: Final = 50 * 1024 * 1024
ZIP_ENCODING: Final = "cp949"

SHAPEFILE_SUFFIXES: Final = frozenset({".shp", ".shx", ".dbf", ".prj", ".cpg"})
REQUIRED_SUFFIXES: Final = (".shp", ".shx", ".dbf")
# .cpg가 있으면 CP949로 읽는 가정과 맞아야 한다. 다른 인코딩이면 글자가 조용히 깨진다.
CP949_NAMES: Final = frozenset({"cp949", "ms949", "euc-kr", "euckr", "949", "uhc"})

ZoneKind = Literal["designated", "protection"]


@dataclass(frozen=True)
class LayerSpec:
    name: str
    zone_kind: ZoneKind


LAYERS: Final = (
    LayerSpec("국가지정유산", "designated"),
    LayerSpec("시도지정유산", "designated"),
    LayerSpec("국가등록문화유산", "designated"),
    LayerSpec("시도등록문화유산", "designated"),
    LayerSpec("국가지정유산보호구역", "protection"),
    LayerSpec("시도지정유산보호구역", "protection"),
)

SOURCE_COLUMNS: Final = {
    "유산코드": "heritage_code",
    "종목코드": "designation_code",
    "종목명": "designation_name",
    "국가유산명": "name",
    "면적": "area_attr_m2",
}
OUTPUT_COLUMNS: Final = (
    "heritage_code",
    "designation_code",
    "designation_name",
    "name",
    "area_attr_m2",
    "zone_kind",
    "source_layer",
)


def search_params_text() -> str:
    """사이트가 '자료다운로드 현황'에 보여 주는 검색 조건 문구.

    두 칸 띄우고 슬래시가 붙는 것까지 같다.
    """
    names = region.current().names
    return f"소재지:{names.province_ko}>{names.ko}  / "


def request_url(tab: str = "1") -> str:
    """다운로드 요청 주소. `tab`은 사이트의 자료 종류다(1: 지정·보호구역, 2: 현상변경 허용기준).
    검색 조건 문구는 사이트 스크립트처럼 두 번 URL 인코딩한다."""
    query = urlencode(
        {
            "searchKeyword": "",
            "sidoList": "",
            "sggList": region.current().khs.region_code,
            "jjgbList": "",
            "jjgbList2": "",
            "tab": tab,
        }
    )
    search_params = quote(quote(search_params_text(), safe=""), safe="")
    return f"{DOWNLOAD_ENDPOINT}?{query}&searchParams={search_params}"


@dataclass(frozen=True)
class BoundaryBuild:
    frame: Any  # GeoDataFrame. 좌표계 검사를 통과했을 때만 EPSG:5179가 지정되어 있다.
    layer_crs: dict[str, str | None]
    layer_counts: dict[str, int]
    source_geometry_types: dict[str, int]


def crs_label(crs: Any) -> str | None:
    if crs is None:
        return None
    epsg = crs.to_epsg()
    return f"EPSG:{epsg}" if epsg is not None else f"알 수 없음: {crs.name}"


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _check_layer_files(files: dict[str, Path]) -> None:
    layers = {Path(name).stem for name in files if name.endswith(".shp")}
    expected = {_nfc(layer.name): layer.name for layer in LAYERS}
    found = {_nfc(layer) for layer in layers}
    missing = sorted(set(expected) - found)
    extra = sorted(found - set(expected))
    if missing or extra:
        raise InvalidDownloadError(
            "ZIP 안의 레이어가 예상과 다릅니다"
            f"(없음: {', '.join(missing) or '-'} / 예상하지 못한 추가: {', '.join(extra) or '-'})."
        )
    for layer in LAYERS:
        for suffix in REQUIRED_SUFFIXES:
            if layer.name + suffix not in files:
                raise InvalidDownloadError(f"레이어 '{layer.name}'에 {suffix} 파일이 없습니다.")


def check_encoding_hint(files: dict[str, Path]) -> None:
    for name, path in files.items():
        if not name.endswith(".cpg"):
            continue
        declared = path.read_bytes()[:64].decode("ascii", errors="replace").strip().lower()
        if declared not in CP949_NAMES:
            raise InvalidDownloadError(
                f"레이어 '{Path(name).stem}'의 인코딩 표시(.cpg)가 CP949가 아니라서 거부했습니다."
            )


def _read_layer(path: Path, spec: LayerSpec) -> gpd.GeoDataFrame:
    try:
        return gpd.read_file(path, encoding=ZIP_ENCODING)
    except (OSError, RuntimeError, ValueError) as exc:
        raise InvalidDownloadError(f"레이어 '{spec.name}'을(를) 읽을 수 없습니다.") from exc


def _normalize_layer(frame: gpd.GeoDataFrame, spec: LayerSpec) -> pd.DataFrame:
    renamed = pd.DataFrame(frame).rename(columns=SOURCE_COLUMNS)
    keep = [column for column in SOURCE_COLUMNS.values() if column in renamed.columns]
    part = renamed[[*keep, "geometry"]].copy()
    if "heritage_code" in part.columns:
        part = part.sort_values("heritage_code", kind="stable")
    part["zone_kind"] = spec.zone_kind
    part["source_layer"] = spec.name
    return part


def to_multipolygon(geometry: Any) -> Any:
    if geometry is None:
        return None
    if geometry.is_empty:
        return MultiPolygon()
    if geometry.geom_type == "MultiPolygon":
        return geometry
    if geometry.geom_type == "Polygon":
        return MultiPolygon([geometry])
    raise InvalidDownloadError(f"경계가 면이 아닙니다({geometry.geom_type}).")


def build_frame(parts: list[pd.DataFrame], crs: str | None) -> gpd.GeoDataFrame:
    non_empty = [part for part in parts if len(part)]
    if non_empty:
        table = pd.concat(non_empty, ignore_index=True)
    else:
        table = pd.DataFrame({column: [] for column in (*OUTPUT_COLUMNS, "geometry")})
    geometries = [to_multipolygon(geometry) for geometry in table["geometry"]]
    table = table.drop(columns="geometry")
    ordered = [column for column in OUTPUT_COLUMNS if column in table.columns]
    return gpd.GeoDataFrame(table[ordered], geometry=geometries, crs=crs)


def read_boundary_zip(zip_path: Path) -> BoundaryBuild:
    """ZIP을 안전하게 풀어 6개 레이어를 읽고 하나의 표로 합친다. 좌표는 변환하지 않는다."""
    with tempfile.TemporaryDirectory(prefix="chigis-boundary-") as scratch:
        extracted = extract_zip(
            zip_path,
            Path(scratch),
            suffixes=SHAPEFILE_SUFFIXES,
            encoding=ZIP_ENCODING,
        )
        files = {_nfc(name): path for name, path in extracted.items()}
        _check_layer_files(files)
        check_encoding_hint(files)
        parts: list[pd.DataFrame] = []
        layer_crs: dict[str, str | None] = {}
        layer_counts: dict[str, int] = {}
        geometry_types: dict[str, int] = {}
        for spec in LAYERS:
            frame = _read_layer(files[spec.name + ".shp"], spec)
            layer_crs[spec.name] = crs_label(frame.crs)
            layer_counts[spec.name] = len(frame)
            for kind, count in frame.geom_type.value_counts().items():
                geometry_types[str(kind)] = geometry_types.get(str(kind), 0) + int(count)
            parts.append(_normalize_layer(frame, spec))
    single_crs = set(layer_crs.values())
    crs = "EPSG:5179" if single_crs == {"EPSG:5179"} else None
    return BoundaryBuild(
        frame=build_frame(parts, crs),
        layer_crs=layer_crs,
        layer_counts=layer_counts,
        source_geometry_types=geometry_types,
    )


def _write_gpkg(frame: gpd.GeoDataFrame, path: Path) -> None:
    part = part_gpkg_path(path)
    try:
        frame.to_file(part, driver="GPKG", layer=OUTPUT_LAYER)
        part.replace(path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def _notes() -> list[str]:
    profile = region.current()
    code, city = profile.khs.region_code, profile.names.ko
    return [
        f"지역 코드 {code}({city}){region.particle(city, '으로/로')} 요청했다. "
        "코드가 틀리면 서버는 오류 대신 레코드가 0건인 정상 ZIP을 돌려주므로, "
        "전체가 0건이면 실패로 처리한다.",
        "ZIP 안의 파일 이름과 속성은 CP949다. 좌표는 변환하지 않았고(EPSG:5179 그대로), "
        "Polygon과 MultiPolygon이 섞여 있어 MultiPolygon으로 통일했다. 기하는 고치지 않았다.",
        "제공 기관이 자료의 기준일을 표기하지 않아 valid_time은 알 수 없다.",
        "면적 속성(area_attr_m2)은 제공 기관의 값 그대로이며, 계산한 면적과 크게 다른 항목이 있다.",
    ]


def _counts(frame: gpd.GeoDataFrame) -> dict[str, int]:
    return {str(zone): int(n) for zone, n in frame["zone_kind"].value_counts().items()}


def _finish(
    ctx: FetchContext,
    folder: Path,
    build: BoundaryBuild,
    previous: Manifest | None,
    pending: PendingDownload | None,
    *,
    state: Literal["fetched", "rebuilt"],
) -> DatasetOutcome:
    frame = build.frame
    checks = run_boundary_checks(
        frame, build.layer_crs, previous.counts if previous is not None else None
    )
    if has_failure(checks):
        raise QualityFailedError(BOUNDARY_ID, checks)
    if pending is not None:
        result = pending.result
        pending.commit()
        append_download_log(
            folder,
            DownloadRecord(
                path=SOURCE_NAME,
                url=result.url,
                retrieved_at=result.retrieved_at,
                sha256=result.sha256,
                size_bytes=result.size_bytes,
            ),
        )
        ctx.stats.saved_files += 1
    _write_gpkg(frame, folder / OUTPUT_NAME)
    log = load_download_log(folder)
    files = [
        describe_source_file(folder, SOURCE_NAME, url=request_url(), log=log),
        describe_output_file(folder, OUTPUT_NAME),
    ]
    retrieved = [entry.retrieved_at for entry in files if entry.retrieved_at is not None]
    counts = _counts(frame)
    manifest = Manifest(
        manifest_version=1,
        dataset_id=BOUNDARY_ID,
        retrieved_at=max(retrieved),
        record_count=len(frame),
        counts=counts,
        files=files,
        inputs={},
        quality=checks,
        notes=_notes(),
        details={
            "region_code": region.current().khs.region_code,
            "layer_counts": dict(build.layer_counts),
            "unique_heritage_codes": int(frame["heritage_code"].nunique()),
            "source_geometry_types": dict(build.source_geometry_types),
        },
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    return make_outcome(BOUNDARY_ID, state, len(frame), checks)


def fetch_boundary(ctx: FetchContext) -> DatasetOutcome:
    folder = ctx.raw_dir(BOUNDARY_ID)
    previous = ctx.previous_manifest(BOUNDARY_ID)
    if not ctx.force and previous is not None and not changed_files(previous, folder):
        day = previous.retrieved_at.date().isoformat()
        ctx.reporter.info(f"이미 받은 자료입니다({day} 수집). 다시 요청하지 않습니다.")
        return make_outcome(BOUNDARY_ID, "skipped", previous.record_count, previous.quality)
    folder.mkdir(parents=True, exist_ok=True)
    for leftover in remove_part_files(folder):
        ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    source = folder / SOURCE_NAME
    if not ctx.force and source.is_file():
        ctx.reporter.info("저장된 원본 ZIP으로 결과를 다시 만듭니다(서버에 요청하지 않음).")
        build = read_boundary_zip(source)
        return _finish(ctx, folder, build, previous, None, state="rebuilt")
    url = request_url()
    ctx.reporter.info("지정구역·보호구역 경계 ZIP을 요청합니다(gis-heritage.go.kr).")
    with ctx.client.download(url, source, max_bytes=ZIP_MAX_BYTES) as pending:
        build = read_boundary_zip(pending.part)
        ctx.reporter.info(
            f"받았습니다({pending.result.size_bytes / 1024:.0f}KB). 레이어별 건수: "
            + ", ".join(f"{name} {count}" for name, count in build.layer_counts.items())
        )
        return _finish(ctx, folder, build, previous, pending, state="fetched")
