"""분석 결과(`data/build`)에서 읽는 것: 시 경계와 격자, 지형 값, 지금의 토지피복 비율.

모두 `chigis build`가 만든 파일이며 읽기만 한다. 만들 때의 SHA-256과 다르면 읽지 않는다.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.geo.build import FEATURES_FILE
from chigis.histmap.build import HistmapError, load_area
from chigis.oldmap.change import NOW_COLUMNS
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.features import TERRAIN_COLUMNS

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


@dataclass(frozen=True, eq=False)
class Cells:
    """분석 격자의 육지 칸. 모든 배열의 행은 `features.parquet`의 차례다."""

    city: BaseGeometry
    """시 경계(EPSG:5179)."""
    ids: tuple[str, ...]
    easting: IntArray
    """왼쪽 아래 모서리(EPSG:5179)."""
    northing: IntArray
    lon: FloatArray
    """칸 가운데."""
    lat: FloatArray
    terrain: NDArray[np.float32]
    """(칸, 6) `TERRAIN_COLUMNS` 차례."""
    fractions: NDArray[np.float32]
    """(칸, 4) `NOW_COLUMNS` 차례."""


def _columns(table: pa.Table, names: tuple[str, ...]) -> NDArray[np.float32]:
    return np.column_stack(
        [np.asarray(table.column(name).to_numpy(), dtype=np.float32) for name in names]
    )


def load_cells(data_dir: Path) -> Cells:
    try:
        area = load_area(data_dir)
        table = pq.read_table(
            data_dir / "build" / FEATURES_FILE,
            columns=["cell_id", "easting", "northing", *TERRAIN_COLUMNS, *NOW_COLUMNS],
        )
    except (HistmapError, OSError, pa.ArrowException) as error:
        raise OldmapError(str(error)) from error
    same = np.array_equal(table.column("easting").to_numpy(), area.land_easting) and np.array_equal(
        table.column("northing").to_numpy(), area.land_northing
    )
    if not same:
        raise OldmapError("분석 격자를 읽는 사이에 바뀌었습니다. 다시 실행하세요.")
    return Cells(
        city=area.city,
        ids=tuple(table.column("cell_id").to_pylist()),
        easting=area.land_easting,
        northing=area.land_northing,
        lon=area.land_lon,
        lat=area.land_lat,
        terrain=_columns(table, TERRAIN_COLUMNS),
        fractions=_columns(table, NOW_COLUMNS),
    )


def label_rows(cells: Cells, ids: tuple[str, ...]) -> IntArray:
    """라벨의 격자 ID → 행 번호. 하나라도 지금의 분석 격자에 없으면 실패한다."""
    position = {cell_id: row for row, cell_id in enumerate(cells.ids)}
    missing = [cell_id for cell_id in ids if cell_id not in position]
    if missing:
        raise OldmapError(
            f"라벨의 격자 {len(missing)}곳이 지금의 분석 격자에 없습니다(예: {missing[0]}). "
            "라벨을 만든 분석과 다른 격자입니다."
        )
    return np.array([position[cell_id] for cell_id in ids], dtype=np.int64)
