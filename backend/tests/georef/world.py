"""`build_georef`를 처음부터 끝까지 돌리는 작은 가짜 자료: 동서로 붙은 두 도엽, 표고, 시 경계.

옛 지도 그림의 화소 p에는 `p + TRUE_SHIFT` 자리의 지형이 그려진다. 따라서 지금 방식은
약 37m 어긋나고, 자동 맞춤은 그 어긋남을 되찾아야 한다.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from shapely.geometry import MultiPolygon, Polygon

from chigis.catalog.manifest import Manifest, ManifestFile, sha256_of
from chigis.geo.crs import analysis_to_lonlat_array
from chigis.geo.grid import GridSpec
from chigis.georef import corners
from chigis.georef.summits import Summit
from chigis.histmap.sheets import Sheet
from chigis.ingest.files import write_manifest
from tests.georef.support import MARGIN, contour_image, make_sheet, write_dem
from tests.histmap.support import jpeg_bytes, write_originals

SHEET_PX = 1600
TRUE_SHIFT = (10.0, -6.0)
SHIFT_M = float(np.hypot(*TRUE_SHIFT)) * 3.2
_CELL = 100
_WHEN = datetime(2026, 1, 1, tzinfo=UTC)


def world_sheets() -> tuple[Sheet, Sheet]:
    west = make_sheet("aa000aa0001", SHEET_PX, SHEET_PX)
    east = make_sheet("aa000aa0002", SHEET_PX, SHEET_PX, west=west.east)
    return west, east


def world_summits(sheets: tuple[Sheet, ...]) -> tuple[Summit, ...]:
    """도엽마다 서로 다른 블록에 둔 확인 지점. 봉우리의 자리는 그림이 그려진 자리다."""
    summits = []
    for sheet in sheets:
        for number, (x, y) in enumerate(
            [(300, 300), (900, 300), (1500, 700), (300, 900), (900, 1300), (1500, 1500)]
        ):
            pixel = (float(MARGIN + x - 50), float(MARGIN + y - 50))
            moved = np.array([[pixel[0] + TRUE_SHIFT[0], pixel[1] + TRUE_SHIFT[1]]])
            east, north = corners.to_ground(sheet, moved)[0]
            summits.append(
                Summit(
                    sheet.sheet_id,
                    pixel,
                    100.0 + number,
                    (round(float(east)), round(float(north))),
                    clear=number != 5,
                )
            )
    return tuple(summits)


def _city_box(sheets: tuple[Sheet, Sheet]) -> Polygon:
    """도엽 경계에 걸친 약 4km × 2km의 시 경계(EPSG:5179 상자)."""
    west, east = sheets
    first = corners.to_ground(west, np.array([[MARGIN + 1000.0, MARGIN + 1100.0]]))[0]
    second = corners.to_ground(east, np.array([[MARGIN + 600.0, MARGIN + 500.0]]))[0]
    low = np.minimum(first, second) // _CELL * _CELL
    high = -(-np.maximum(first, second) // _CELL) * _CELL
    return Polygon([(low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1])])


def _write_area(data_dir: Path, city: Polygon) -> None:
    """시 경계와 `chigis build`가 만드는 것과 같은 모양의 육지·제외 격자."""
    boundary = data_dir / "raw" / "osm_gyeongju" / "boundary.gpkg"
    boundary.parent.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame(
        {"name": ["시험용 경계"]}, geometry=[MultiPolygon([city])], crs="EPSG:5179"
    )
    frame.to_file(boundary, layer="boundary", driver="GPKG")

    min_e, min_n, max_e, max_n = (int(v) for v in city.bounds)
    columns, rows = np.meshgrid(np.arange(min_e, max_e, _CELL), np.arange(min_n, max_n, _CELL))
    easting = columns.ravel().astype(np.int64)
    northing = rows.ravel().astype(np.int64)
    center = np.column_stack([easting, northing]).astype(np.float64) + _CELL / 2
    lon, lat = analysis_to_lonlat_array(center[:, 0], center[:, 1])
    grid = GridSpec(_CELL)
    empty = np.empty(0, dtype=np.int64)
    tables = {
        "features": ("features.parquet", easting, northing, {"lon": lon, "lat": lat}),
        "excluded_cells": ("excluded_cells.parquet", empty, empty, {}),
    }
    build = data_dir / "build"
    build.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for key, (name, east, north, extra) in tables.items():
        columns_of = {
            "cell_id": pa.array(grid.cell_ids(east, north), pa.string()),
            "easting": pa.array(east.astype(np.int32)),
            "northing": pa.array(north.astype(np.int32)),
        } | {column: pa.array(values) for column, values in extra.items()}
        pq.write_table(pa.table(columns_of), build / name)
        digest = hashlib.sha256((build / name).read_bytes()).hexdigest()
        outputs[key] = {"file": name, "rows": len(east), "sha256": digest}
    (build / "features.json").write_text(json.dumps({"outputs": outputs}), encoding="utf-8")


def write_dem_folder(data_dir: Path, sheets: tuple[Sheet, ...]) -> None:
    """표고 자료와 그 수집 기록."""
    folder = data_dir / "raw" / "cop_dem_glo30"
    write_dem(folder / "dem.tif", sheets)
    path = folder / "dem.tif"
    entry = ManifestFile(
        path="dem.tif",
        role="source",
        sha256=sha256_of(path),
        size_bytes=path.stat().st_size,
        url=None,
        retrieved_at=_WHEN,
        origin="downloaded",
    )
    write_manifest(
        folder / "manifest.json",
        Manifest(
            manifest_version=1,
            dataset_id="cop_dem_glo30",
            retrieved_at=_WHEN,
            record_count=1,
            counts={},
            files=[entry],
            inputs={},
            quality=[],
            notes=[],
            details={},
            tool_version="0.0-test",
        ),
    )


def write_world(data_dir: Path) -> None:
    sheets = world_sheets()
    images = {s.sheet_id: jpeg_bytes(contour_image(s, TRUE_SHIFT)) for s in sheets}
    write_originals(data_dir, images, sheets)
    write_dem_folder(data_dir, sheets)
    _write_area(data_dir, _city_box(sheets))
