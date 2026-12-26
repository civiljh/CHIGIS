"""옛 지도 읽기의 벡터 타일 둘(docs/API.md 10장)을 만들고, 빠지거나 더해진 것이 없는지 확인한다.

GDAL은 타일이 크기·개수 제한을 넘으면 **경고 없이 도형을 버린다.** 타일의 속성에 격자 번호를 넣지
않으므로, 다시 읽은 도형이 칸마다 가운데를 덮고 속성이 같은지, 기호의 점이 제자리에 있는지로
확인한다. 같은 입력이면 바이트까지 같다.
"""

import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import pyogrio.errors
import shapely
from numpy.typing import NDArray
from scipy.spatial import cKDTree

from chigis.geo.crs import EXCHANGE_CRS, analysis_to_lonlat_array
from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.result import LAND_LAYER, SYMBOL_LAYER, OldmapTiles

LAND_ZOOM: Final = (9, 14)
SYMBOL_ZOOM: Final = (12, 14)
MAX_TILE_BYTES: Final = 20_000_000
MAX_TILE_FEATURES: Final = 400_000
_LAND_ATTRIBUTES: Final = ("k", "l", "n", "c")
_EARTH_RADIUS: Final = 6_378_137.0
"""웹 메르카토르(EPSG:3857)의 지구 반지름."""
_TILE_UNITS: Final = 4096
_POINT_UNITS: Final = 1.5
"""기호의 자리가 타일의 눈금에 맞춰지며 옮겨질 수 있는 거리(타일 눈금)."""
_SLIVER: Final = 0.75
"""칸 가운데를 덮지 않는 도형은 타일 경계에서 잘린 조각이어야 한다(칸 넓이의 이 몫보다 작다)."""
_PYOGRIO_ERRORS: Final = (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


@dataclass(frozen=True)
class TileOutput:
    content: bytes
    entry: OldmapTiles


def mercator(lon: FloatArray, lat: FloatArray) -> FloatArray:
    """WGS84 경위도 → EPSG:3857 (N, 2)."""
    x = _EARTH_RADIUS * np.radians(lon)
    y = _EARTH_RADIUS * np.arcsinh(np.tan(np.radians(lat)))
    return np.column_stack([x, y])


def land_frame(
    easting: IntArray,
    northing: IntArray,
    classes: IntArray,
    levels: IntArray,
    now: IntArray,
    change: IntArray,
) -> gpd.GeoDataFrame:
    """100m 칸의 사각형(EPSG:4326). `c`(변화)는 확실함이 3인 칸에만 있다."""
    size = DEFAULT_CELL_SIZE
    east = easting[:, None] + np.array([0, size, size, 0, 0])
    north = northing[:, None] + np.array([0, 0, size, size, 0])
    lon, lat = analysis_to_lonlat_array(
        east.ravel().astype(np.float64), north.ravel().astype(np.float64)
    )
    rings = shapely.linearrings(
        np.column_stack([lon, lat]), indices=np.repeat(np.arange(easting.size), 5)
    )
    changed = pd.array(change.astype(np.int32), dtype="Int32")
    changed[levels != 3] = pd.NA
    data = {
        "k": classes.astype(np.int32),
        "l": levels.astype(np.int32),
        "n": now.astype(np.int32),
        "c": changed,
    }
    return gpd.GeoDataFrame(data, geometry=shapely.polygons(rings), crs=EXCHANGE_CRS)


def symbol_frame(lon: FloatArray, lat: FloatArray, kinds: IntArray) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"k": kinds.astype(np.int32)}, geometry=shapely.points(lon, lat), crs=EXCHANGE_CRS
    )


def _write(frame: gpd.GeoDataFrame, path: Path, layer: str, zoom: tuple[int, int]) -> None:
    """PMTiles를 쓴다. 파일 이름이 타일셋 이름이 되어 바이트에 들어간다."""
    if not len(frame):
        raise OldmapError(f"타일 {path.name}에 넣을 것이 하나도 없습니다.")
    try:
        pyogrio.write_dataframe(
            frame,
            path,
            driver="PMTiles",
            layer=layer,
            MINZOOM=zoom[0],
            MAXZOOM=zoom[1],
            MAX_SIZE=MAX_TILE_BYTES,
            MAX_FEATURES=MAX_TILE_FEATURES,
        )
    except _PYOGRIO_ERRORS as error:
        raise OldmapError(f"벡터 타일 {path.name}을 만들지 못했습니다: {error}") from error


def _read(path: Path, layer: str, zoom: int) -> gpd.GeoDataFrame:
    try:
        frame = pyogrio.read_dataframe(path, layer=layer, ZOOM_LEVEL=zoom)
    except _PYOGRIO_ERRORS as error:
        raise OldmapError(f"벡터 타일(줌 {zoom})을 읽을 수 없습니다: {error}") from error
    return frame


def _values(frame: pd.DataFrame, names: tuple[str, ...]) -> FloatArray:
    """속성 (N, len(names)). 빈 값은 NaN이고, 어디에도 값이 없어 빠진 속성도 NaN이다."""
    columns = [
        frame[name].to_numpy(dtype=np.float64, na_value=np.nan)
        if name in frame
        else np.full(len(frame), np.nan)
        for name in names
    ]
    return np.column_stack(columns)


def verify_land(path: Path, centers: FloatArray, frame: gpd.GeoDataFrame) -> None:
    """최소·최대 줌에서 다시 읽어, 칸마다 가운데를 덮는 도형이 있고 속성이 같은지 확인한다.

    `centers`는 칸 가운데의 EPSG:3857 (N, 2)이며 행은 `frame`과 같다.
    """
    wanted = _values(frame, _LAND_ATTRIBUTES)
    # 칸 한 변의 메르카토르 길이는 위도가 낮을수록 짧다(가장 작은 칸의 넓이를 기준으로 한다).
    latitude = 2 * np.arctan(np.exp(centers[:, 1] / _EARTH_RADIUS)) - np.pi / 2
    smallest = float(np.min((DEFAULT_CELL_SIZE / np.cos(latitude)) ** 2))
    for zoom in LAND_ZOOM:
        found = _read(path, LAND_LAYER, zoom)
        shapes = np.asarray(found.geometry.array)
        cell, piece = shapely.STRtree(shapes).query(shapely.points(centers), predicate="intersects")
        missing = len(centers) - np.unique(cell).size
        got = _values(found, _LAND_ATTRIBUTES)[piece]
        same = (got == wanted[cell]) | (np.isnan(got) & np.isnan(wanted[cell]))
        wrong = int((~same.all(axis=1)).sum())
        loose = np.setdiff1d(np.arange(len(found)), piece)
        extra = int((shapely.area(shapes[loose]) >= _SLIVER * smallest).sum())
        if missing or wrong or extra:
            raise OldmapError(
                f"땅 쓰임 타일(줌 {zoom})이 만든 칸과 다릅니다. 빠진 칸 {missing:,}개, 속성이 다른 "
                f"도형 {wrong:,}개, 칸이 아닌 도형 {extra:,}개. 타일 제한을 넘으면 GDAL이 도형을 "
                "버립니다."
            )


def verify_symbols(path: Path, points: FloatArray, kinds: IntArray) -> None:
    """최소·최대 줌에서 다시 읽어, 종류마다 넣은 점과 읽은 점이 서로 빠짐없이 있는지 확인한다."""
    for zoom in SYMBOL_ZOOM:
        reach = _POINT_UNITS * 2 * np.pi * _EARTH_RADIUS / 2**zoom / _TILE_UNITS
        found = _read(path, SYMBOL_LAYER, zoom)
        # GDAL은 타일의 점을 점 하나짜리 MultiPoint로 읽는다. 좌표마다 그 도형의 속성을 붙인다.
        where, owner = shapely.get_coordinates(np.asarray(found.geometry.array), return_index=True)
        got = _values(found, ("k",))[:, 0][owner]
        if len(got) and np.isnan(got).any():
            raise OldmapError(f"기호 타일(줌 {zoom})에 종류가 없는 점이 있습니다.")
        missing = extra = 0
        for kind in np.union1d(kinds, got.astype(np.int64)):
            wanted, read = points[kinds == kind], where[got == kind]
            missing += int((cKDTree(read.reshape(-1, 2)).query(wanted)[0] > reach).sum())
            extra += int((cKDTree(wanted.reshape(-1, 2)).query(read)[0] > reach).sum())
        if missing or extra:
            raise OldmapError(
                f"기호 타일(줌 {zoom})이 찾은 기호와 다릅니다. 빠진 점 {missing:,}개, 없는 점 "
                f"{extra:,}개. 타일 제한을 넘으면 GDAL이 점을 버립니다."
            )


def _output(path: Path, layer: str, frame: gpd.GeoDataFrame) -> TileOutput:
    content = path.read_bytes()
    # PMTiles 3 머리말: 72바이트 위치에 타일 수, 100·101 위치에 최소·최대 줌.
    count = int(struct.unpack_from("<Q", content, 72)[0])
    west, south, east, north = (float(value) for value in frame.total_bounds)
    entry = OldmapTiles(
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
        count=count,
        min_zoom=content[100],
        max_zoom=content[101],
        layer=layer,
        bounds=(west, south, east, north),
    )
    return TileOutput(content, entry)


def land_tiles(folder: Path, name: str, frame: gpd.GeoDataFrame, centers: FloatArray) -> TileOutput:
    """`folder`(임시 폴더)에 땅 쓰임 타일을 만들고 확인한다."""
    path = folder / name
    _write(frame, path, LAND_LAYER, LAND_ZOOM)
    verify_land(path, centers, frame)
    return _output(path, LAND_LAYER, frame)


def symbol_tiles(folder: Path, name: str, frame: gpd.GeoDataFrame) -> TileOutput:
    path = folder / name
    _write(frame, path, SYMBOL_LAYER, SYMBOL_ZOOM)
    coordinates = shapely.get_coordinates(np.asarray(frame.geometry.array))
    points = mercator(coordinates[:, 0], coordinates[:, 1])
    verify_symbols(path, points, frame["k"].to_numpy().astype(np.int64))
    return _output(path, SYMBOL_LAYER, frame)
