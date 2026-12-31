"""`timeline.pmtiles`: 지도에 해마다의 점수와 시가지 비율을 그리는 벡터 타일.

격자의 모양과 타일 방식은 `grid.pmtiles`와 같다(`mapdata.tiles`). 만든 뒤 다시 읽어 분석 격자가
모두 있는지, 격자 1,000개의 속성 값이 표와 같은지 확인한다.
"""

import struct
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pyogrio
import pyogrio.errors
from numpy.typing import NDArray

from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.mapdata.tiles import (
    grid_frame,
    truncated_scores,
    verify_grid_tiles,
    write_grid_tiles,
)
from chigis.risk.errors import OutputCheckError
from chigis.timeline.result import TILE_LAYER, TILES_NAME

MIN_ZOOM: Final = 8
MAX_ZOOM: Final = 12
FALLBACK_MAX_ZOOM: Final = 11
SIZE_LIMIT_BYTES: Final = 12_000_000
"""타일 파일이 이보다 크면 가장 큰 줌을 11로 줄여 다시 만든다."""
SAMPLE_CELLS: Final = 1_000

IntArray = NDArray[np.int64]
Int32Array = NDArray[np.int32]


@dataclass(frozen=True)
class Tiles:
    content: bytes
    min_zoom: int
    max_zoom: int
    count: int
    """타일 수(PMTiles 머리말의 값)."""
    bounds: tuple[float, float, float, float]


def properties(
    scores: Mapping[int, NDArray[np.float32]], settled: Mapping[int, IntArray]
) -> dict[str, Int32Array]:
    """타일 속성. `s<해>`는 소수점 아래를 버린 점수, `b<해>`는 시가지 화소의 비율(%, 100화소)."""
    columns = {
        f"s{year}": truncated_scores(values, f"s{year}") for year, values in sorted(scores.items())
    }
    columns |= {f"b{year}": count.astype(np.int32) for year, count in sorted(settled.items())}
    return columns


def _sample(cells: int) -> IntArray:
    """같은 입력이면 같은 칸을 고른다."""
    if cells <= SAMPLE_CELLS:
        return np.arange(cells)
    chosen = np.random.default_rng(0).choice(cells, SAMPLE_CELLS, replace=False)
    return np.sort(chosen)


def _keys(east_index: IntArray, north_index: IntArray) -> IntArray:
    return east_index.astype(np.int64) * 1_000_000 + north_index.astype(np.int64)


def verify_values(
    path: Path,
    easting: IntArray,
    northing: IntArray,
    columns: Mapping[str, Int32Array],
    zoom: int,
) -> None:
    """고른 칸의 속성이 표의 값과 같은지 확인한다. 한 칸이 여러 타일에 있으면 모두 본다."""
    try:
        frame = pyogrio.read_dataframe(
            path,
            layer=TILE_LAYER,
            columns=["e", "n", *columns],
            read_geometry=False,
            ZOOM_LEVEL=zoom,
        )
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
        raise OutputCheckError(f"연도별 타일(줌 {zoom})을 읽을 수 없습니다: {error}") from error
    sample = _sample(easting.size)
    wanted = _keys(easting[sample] // DEFAULT_CELL_SIZE, northing[sample] // DEFAULT_CELL_SIZE)
    order = np.argsort(wanted)
    found = _keys(frame["e"].to_numpy(), frame["n"].to_numpy())
    chosen = np.isin(found, wanted)
    rows = sample[order][np.searchsorted(wanted[order], found[chosen])]
    for name, values in columns.items():
        different = frame[name].to_numpy()[chosen] != values[rows]
        if different.any():
            raise OutputCheckError(
                f"연도별 타일(줌 {zoom})의 {name} 값이 표와 다른 격자가 "
                f"{int(different.sum()):,}개 있습니다."
            )


def _build(
    easting: IntArray, northing: IntArray, columns: Mapping[str, Int32Array], max_zoom: int
) -> Tiles:
    frame = grid_frame(easting, northing, columns)
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / TILES_NAME
        write_grid_tiles(frame, path, layer=TILE_LAYER, min_zoom=MIN_ZOOM, max_zoom=max_zoom)
        verify_grid_tiles(
            path, easting, northing, layer=TILE_LAYER, min_zoom=MIN_ZOOM, max_zoom=max_zoom
        )
        for zoom in (MIN_ZOOM, max_zoom):
            verify_values(path, easting, northing, columns, zoom)
        content = path.read_bytes()
    # PMTiles 3 머리말: 타일 수는 72바이트부터, 최소·최대 줌은 100, 101번째 바이트다.
    west, south, east, north = (round(float(value), 7) for value in frame.total_bounds)
    return Tiles(
        content=content,
        min_zoom=content[100],
        max_zoom=content[101],
        count=struct.unpack_from("<Q", content, 72)[0],
        bounds=(west, south, east, north),
    )


def build_tiles(easting: IntArray, northing: IntArray, columns: Mapping[str, Int32Array]) -> Tiles:
    """줌 8–12의 타일. 12MB를 넘으면 줌 11까지만 다시 만든다."""
    tiles = _build(easting, northing, columns, MAX_ZOOM)
    if len(tiles.content) > SIZE_LIMIT_BYTES:
        return _build(easting, northing, columns, FALLBACK_MAX_ZOOM)
    return tiles
