"""원본 도엽 → `data/histmap/history.pmtiles`와 `history.json`.

읽은 원본과 입력을 확인하고, 두 파일을 모두 만든 뒤에 바꿔 넣는다. 바꿀 때는 history.json을 먼저
지우고 타일을 바꾼 다음 history.json을 마지막에 쓴다. 중간에 멈추면 서버는 '없음'으로 본다. 같은
입력이면 바이트까지 같다.
"""

import hashlib
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
import rasterio.errors
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.catalog.manifest import (
    MANIFEST_FILENAME,
    Manifest,
    ManifestError,
    changed_files,
    read_manifest,
)
from chigis.catalog.store import raw_dir
from chigis.geo.build import EXCLUDED_FILE, FEATURES_FILE, verify_outputs
from chigis.geo.errors import GeoError
from chigis.geo.vectors import read_boundary
from chigis.histmap import pmtiles
from chigis.histmap.checks import PositionMismatchError, drawn_percent, position_check
from chigis.histmap.fetch import image_name, verify_image
from chigis.histmap.georef import MERCATOR_HALF, mercator_to_lonlat
from chigis.histmap.mask import to_mercator, visible_region
from chigis.histmap.render import (
    MAX_ZOOM,
    MIN_ZOOM,
    TILE_SIZE,
    Gray,
    Position,
    Tile,
    encode,
    parent_level,
    render_tile,
    tile_span,
    tiles_over,
)
from chigis.histmap.result import (
    DOCUMENT_NAME,
    HISTORY_DIRNAME,
    TILES_NAME,
    HistoryDocument,
    PositionCheck,
    SheetInfo,
    TileFile,
)
from chigis.histmap.sheets import ATLAS, Atlas, Sheet
from chigis.histmap.texts import ATTRIBUTION, DATASET_ID, LICENSE, NOTES, TITLE, source_url
from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.osm_gyeongju import BOUNDARY_OUTPUT
from chigis.ingest.osm_model import OSM_ID

# 이 값에서 지도의 작은 글자가 읽히는 것을 눈으로 확인했다(HIST-001 보고서).
WEBP_QUALITY: Final = 50
_PROGRESS_EVERY: Final = 100
_FETCH_COMMAND: Final = f"`uv run chigis fetch --only {DATASET_ID}`"
_BUILD_HINT: Final = (
    "backend 폴더에서 `uv run chigis fetch`와 `uv run chigis build`를 먼저 실행하세요."
)

IntArray = NDArray[np.int64]
Report = Callable[[str], None]


class HistmapError(Exception):
    """만들 수 없는 이유. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어다."""


@dataclass(frozen=True, eq=False)
class _Area:
    city: BaseGeometry
    land_easting: IntArray
    land_northing: IntArray
    land_lon: NDArray[np.float64]
    land_lat: NDArray[np.float64]
    excluded_easting: IntArray
    excluded_northing: IntArray


@dataclass(frozen=True)
class Summary:
    tiles: int
    size_bytes: int
    path: Path


def _originals(data_dir: Path, sheets: tuple[Sheet, ...]) -> tuple[Manifest, list[Path]]:
    """수집 기록과 그림의 경로. 받은 뒤 바뀐 그림은 쓰지 않는다."""
    folder = raw_dir(data_dir, DATASET_ID)
    missing = f"원본 지도가 없습니다. backend 폴더에서 {_FETCH_COMMAND}으로 받으세요."
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as error:
        raise HistmapError(f"원본의 수집 기록을 읽을 수 없습니다: {error}") from error
    paths = [folder / image_name(sheet) for sheet in sheets]
    if manifest is None or not all(path.is_file() for path in paths):
        raise HistmapError(missing)
    recorded = {entry.path for entry in manifest.files}
    if not {path.name for path in paths} <= recorded or changed_files(manifest, folder):
        raise HistmapError(
            f"원본이 수집 기록과 다릅니다. {_FETCH_COMMAND}에 `--force`를 붙여 다시 받으세요."
        )
    return manifest, paths


def _load_gray(path: Path, sheet: Sheet) -> Gray:
    """JPEG를 회색(BT.601 밝기)으로 읽는다."""
    try:
        verify_image(path, sheet)
    except InvalidDownloadError as error:
        raise HistmapError(str(error)) from error
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
            with rasterio.open(path, driver="JPEG") as source:
                red, green, blue = (source.read(band).astype(np.uint16) for band in (1, 2, 3))
    except rasterio.errors.RasterioError as error:
        raise HistmapError(f"{path.name}을 읽을 수 없습니다: {error}") from error
    luminance = (77 * red + 150 * green + 29 * blue + 128) >> 8
    return np.asarray(luminance, dtype=np.uint8)


def _int_column(table: pa.Table, name: str) -> IntArray:
    return np.asarray(table.column(name).to_numpy(), dtype=np.int64)


def _area(data_dir: Path) -> _Area:
    """시 경계와 분석 격자. 분석을 만든 것과 같은 표인지 확인하고 읽는다."""
    build_dir = data_dir / "build"
    try:
        verify_outputs(build_dir)
        city = read_boundary(raw_dir(data_dir, OSM_ID) / BOUNDARY_OUTPUT)
        land = pq.read_table(
            build_dir / FEATURES_FILE, columns=["easting", "northing", "lon", "lat"]
        )
        excluded = pq.read_table(build_dir / EXCLUDED_FILE, columns=["easting", "northing"])
    except (GeoError, OSError, pa.ArrowException) as error:
        raise HistmapError(
            f"시 경계와 분석 격자가 필요합니다. {_BUILD_HINT} (원인: {error})"
        ) from error
    return _Area(
        city=city,
        land_easting=_int_column(land, "easting"),
        land_northing=_int_column(land, "northing"),
        land_lon=np.asarray(land.column("lon").to_numpy(), dtype=np.float64),
        land_lat=np.asarray(land.column("lat").to_numpy(), dtype=np.float64),
        excluded_easting=_int_column(excluded, "easting"),
        excluded_northing=_int_column(excluded, "northing"),
    )


def _leaves(
    visible: BaseGeometry, sheets: tuple[Sheet, ...], images: list[Gray], report: Report
) -> dict[Position, Tile]:
    positions = tiles_over(visible.bounds, MAX_ZOOM)
    report(f"줌 {MAX_ZOOM} 타일을 그립니다(살펴볼 칸 {len(positions):,}개).")
    tiles: dict[Position, Tile] = {}
    for number, position in enumerate(positions, start=1):
        tile = render_tile(position, MAX_ZOOM, visible, sheets, images)
        if tile is not None:
            tiles[position] = tile
        if number % _PROGRESS_EVERY == 0:
            report(f"  {number:,}/{len(positions):,}칸, 타일 {len(tiles):,}개")
    if not tiles:
        raise HistmapError("그릴 곳이 없습니다. 도엽이 시 경계와 겹치지 않습니다.")
    return tiles


def _drawn_bounds(tiles: Mapping[Position, Tile], zoom: int) -> tuple[float, float, float, float]:
    """불투명한 화소가 있는 범위 (west, south, east, north), 도."""
    step = tile_span(zoom) / TILE_SIZE
    west = south = np.inf
    east = north = -np.inf
    for (x, y), tile in tiles.items():
        rows, columns = np.nonzero(tile.alpha)
        left = -MERCATOR_HALF + x * tile_span(zoom)
        top = MERCATOR_HALF - y * tile_span(zoom)
        west = min(west, left + columns.min() * step)
        east = max(east, left + (columns.max() + 1) * step)
        north = max(north, top - rows.min() * step)
        south = min(south, top - (rows.max() + 1) * step)
    lon, lat = mercator_to_lonlat(np.array([west, east]), np.array([south, north]))
    return (
        round(float(lon[0]), 6),
        round(float(lat[0]), 6),
        round(float(lon[1]), 6),
        round(float(lat[1]), 6),
    )


def _pyramid(
    leaves: Mapping[Position, Tile], quality: int, report: Report
) -> dict[pmtiles.TileKey, bytes]:
    """가장 큰 줌에서 아래로 줄여 가며 모든 타일을 WebP로 만든다."""
    encoded: dict[pmtiles.TileKey, bytes] = {}
    level = dict(leaves)
    for zoom in range(MAX_ZOOM, MIN_ZOOM - 1, -1):
        if zoom < MAX_ZOOM:
            level = parent_level(level)
        for (x, y), tile in level.items():
            encoded[(zoom, x, y)] = encode(tile, quality)
        report(f"줌 {zoom} 타일 {len(level):,}개")
    return encoded


def _document(
    atlas: Atlas,
    content: bytes,
    count: int,
    bounds: tuple[float, float, float, float],
    check: PositionCheck,
    percent: float,
    manifest: Manifest,
) -> HistoryDocument:
    return HistoryDocument(
        schema_version=1,
        title=TITLE,
        tiles=TileFile(
            sha256=hashlib.sha256(content).hexdigest(),
            size_bytes=len(content),
            count=count,
            min_zoom=MIN_ZOOM,
            max_zoom=MAX_ZOOM,
            tile_size=TILE_SIZE,
            bounds=bounds,
        ),
        sheets=tuple(
            SheetInfo(
                id=sheet.sheet_id,
                name=sheet.name,
                name_ko=sheet.name_ko,
                surveyed=sheet.surveyed,
                revised=sheet.revised,
                source_url=source_url(sheet.sheet_id),
            )
            for sheet in atlas.sheets
        ),
        position_check=check,
        land_covered_percent=percent,
        attribution=ATTRIBUTION,
        license=LICENSE,
        retrieved_at=manifest.retrieved_at,
        notes=NOTES,
    )


def _replace_outputs(folder: Path, content: bytes, document: HistoryDocument) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    tiles_part = folder / f"{TILES_NAME}.part"
    document_part = folder / f"{DOCUMENT_NAME}.part"
    try:
        tiles_part.write_bytes(content)
        document_part.write_bytes((document.model_dump_json(indent=2) + "\n").encode("utf-8"))
        (folder / DOCUMENT_NAME).unlink(missing_ok=True)
        tiles_part.replace(folder / TILES_NAME)
        document_part.replace(folder / DOCUMENT_NAME)
    finally:
        tiles_part.unlink(missing_ok=True)
        document_part.unlink(missing_ok=True)


def build_history_map(
    data_dir: Path,
    atlas: Atlas = ATLAS,
    *,
    quality: int = WEBP_QUALITY,
    report: Report = lambda _: None,
) -> Summary:
    """`data_dir`의 원본·경계·분석 격자로 과거 지도를 만든다. 실패하면 `HistmapError`."""
    manifest, paths = _originals(data_dir, atlas.sheets)
    area = _area(data_dir)
    try:
        check = position_check(atlas)
    except PositionMismatchError as error:
        raise HistmapError(str(error)) from error
    report(f"위치 확인: 지점 {check.points}곳, 차이 중앙값 {check.median_m}m, 최대 {check.max_m}m")
    report(f"원본 {len(paths)}장을 읽습니다.")
    images = [_load_gray(path, sheet) for path, sheet in zip(paths, atlas.sheets, strict=True)]
    report("시 경계에서 바다를 뺍니다.")
    visible = to_mercator(
        visible_region(
            area.city,
            area.land_easting,
            area.land_northing,
            area.excluded_easting,
            area.excluded_northing,
        )
    )
    leaves = _leaves(visible, atlas.sheets, images, report)
    del images
    bounds = _drawn_bounds(leaves, MAX_ZOOM)
    encoded = _pyramid(leaves, quality, report)
    content = pmtiles.pack(
        encoded, bounds=bounds, metadata={"name": TITLE, "attribution": ", ".join(ATTRIBUTION)}
    )
    percent = drawn_percent(atlas.sheets, area.land_lon, area.land_lat)
    document = _document(atlas, content, len(encoded), bounds, check, percent, manifest)
    folder = data_dir / HISTORY_DIRNAME
    _replace_outputs(folder, content, document)
    report(
        f"타일 {len(encoded):,}개, {len(content) / 1024 / 1024:.1f}MB, 시 육지의 {percent}%를 "
        f"덮습니다: {folder / TILES_NAME}"
    )
    return Summary(tiles=len(encoded), size_bytes=len(content), path=folder / TILES_NAME)
