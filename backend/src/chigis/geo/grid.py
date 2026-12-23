"""분석 격자 (ADR-0002).

- 격자는 EPSG:5179 좌표의 `cell_size`(기본 100m) 배수에 맞춘 정사각형이다.
- 격자 ID는 왼쪽 아래 모서리 좌표로 만든다. 예: `100m_E1155200_N1761100`
- 좌표가 격자 경계 위에 있으면 왼쪽·아래 경계는 그 격자에, 오른쪽·위 경계는 다음 격자에 속한다.
"""

import math
import operator
import re
from dataclasses import dataclass
from typing import Final, SupportsIndex

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import lonlat_to_analysis
from chigis.geo.errors import CoordinateError, GridError

DEFAULT_CELL_SIZE: Final = 100

IntArray = NDArray[np.int64]

_CELL_ID_PATTERN: Final = re.compile(
    r"(?P<size>[1-9][0-9]*)m_E(?P<easting>[0-9]+)_N(?P<northing>[0-9]+)"
)
_CELL_ID_EXAMPLE: Final = "100m_E1155200_N1761100"


def _as_int(value: object, name: str) -> int:
    if isinstance(value, bool):
        raise GridError(f"{name}는 정수여야 합니다. (받은 값: {value!r})")
    try:
        return operator.index(value)  # type: ignore[arg-type]
    except TypeError:
        raise GridError(f"{name}는 정수여야 합니다. (받은 값: {value!r})") from None


@dataclass(frozen=True)
class GridCell:
    """격자 한 칸. easting·northing은 왼쪽 아래 모서리(EPSG:5179, 미터)다."""

    cell_size: int
    easting: int
    northing: int

    @property
    def cell_id(self) -> str:
        return f"{self.cell_size}m_E{self.easting}_N{self.northing}"

    @property
    def center(self) -> tuple[float, float]:
        half = self.cell_size / 2
        return self.easting + half, self.northing + half

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """(서, 남, 동, 북) 경계."""
        return (
            self.easting,
            self.northing,
            self.easting + self.cell_size,
            self.northing + self.cell_size,
        )


@dataclass(frozen=True)
class GridSpec:
    cell_size: int = DEFAULT_CELL_SIZE

    def __post_init__(self) -> None:
        if (
            isinstance(self.cell_size, bool)
            or not isinstance(self.cell_size, int)
            or self.cell_size <= 0
        ):
            raise GridError(f"격자 크기는 1m 이상의 정수여야 합니다. (받은 값: {self.cell_size!r})")

    def _check_corner(self, easting: int, northing: int) -> None:
        if easting < 0 or northing < 0:
            raise GridError(
                f"EPSG:5179 좌표는 0 이상이어야 합니다. (easting {easting}, northing {northing})"
            )
        if easting % self.cell_size or northing % self.cell_size:
            raise GridError(
                f"모서리 좌표가 {self.cell_size}m 배수가 아닙니다. "
                f"(easting {easting}, northing {northing})"
            )

    def cell_id(self, easting: SupportsIndex, northing: SupportsIndex) -> str:
        """왼쪽 아래 모서리 좌표(numpy 정수 포함)로 격자 ID를 만든다. 실수·bool은 거부한다."""
        east = _as_int(easting, "easting")
        north = _as_int(northing, "northing")
        self._check_corner(east, north)
        return GridCell(self.cell_size, east, north).cell_id

    def parse(self, cell_id: str) -> GridCell:
        """격자 ID를 읽는다. 형식이 틀리거나 이 격자 크기와 다르면 GridError."""
        cell = parse_cell_id(cell_id)
        if cell.cell_size != self.cell_size:
            raise GridError(
                f"격자 크기가 다릅니다. {self.cell_size}m 격자의 ID가 필요한데 "
                f"{cell_id!r}를 받았습니다."
            )
        return cell

    def locate(self, easting: float, northing: float) -> GridCell:
        """EPSG:5179 좌표가 속한 격자를 찾는다. 왼쪽·아래 경계는 포함, 오른쪽·위는 다음 격자."""
        if not (math.isfinite(easting) and math.isfinite(northing)):
            raise CoordinateError("easting·northing에 숫자가 아니거나 무한대인 값이 있습니다.")
        # 정수 나눗셈이라 경계 위의 좌표가 부동소수점 오차로 이웃 격자에 들어가지 않는다.
        corner_e = math.floor(easting) // self.cell_size * self.cell_size
        corner_n = math.floor(northing) // self.cell_size * self.cell_size
        self._check_corner(corner_e, corner_n)
        return GridCell(self.cell_size, corner_e, corner_n)

    def locate_lonlat(self, lon: float, lat: float) -> GridCell:
        """경도·위도(EPSG:4326)가 속한 격자를 찾는다. 범위를 벗어나면 CoordinateError."""
        easting, northing = lonlat_to_analysis(lon, lat)
        return self.locate(easting, northing)

    def corners(self, values: NDArray[np.float64]) -> IntArray:
        """좌표 배열을 그 좌표가 속한 격자의 모서리 좌표(정수)로 바꾼다."""
        if not np.isfinite(values).all():
            raise CoordinateError("좌표에 숫자가 아니거나 무한대인 값이 있습니다.")
        floored = np.floor(values).astype(np.int64)
        return floored // self.cell_size * self.cell_size

    def cell_ids(self, easting: IntArray, northing: IntArray) -> list[str]:
        """모서리 좌표 배열에서 격자 ID 목록을 만든다."""
        if easting.shape != northing.shape:
            raise GridError("easting과 northing의 개수가 다릅니다.")
        if easting.size and (easting.min() < 0 or northing.min() < 0):
            raise GridError("EPSG:5179 좌표는 0 이상이어야 합니다.")
        if (easting % self.cell_size).any() or (northing % self.cell_size).any():
            raise GridError(f"모서리 좌표가 {self.cell_size}m 배수가 아닌 격자가 있습니다.")
        prefix = f"{self.cell_size}m_E"
        return [
            f"{prefix}{e}_N{n}" for e, n in zip(easting.tolist(), northing.tolist(), strict=True)
        ]


def parse_cell_id(cell_id: str) -> GridCell:
    """격자 ID를 읽는다. 격자 크기는 ID에서 읽는다. 형식이 틀리면 GridError."""
    match = _CELL_ID_PATTERN.fullmatch(cell_id) if isinstance(cell_id, str) else None
    if match is None:
        raise GridError(f"격자 ID 형식이 올바르지 않습니다: {cell_id!r}. 예: {_CELL_ID_EXAMPLE}")
    spec = GridSpec(int(match["size"]))
    easting, northing = int(match["easting"]), int(match["northing"])
    spec._check_corner(easting, northing)
    cell = GridCell(spec.cell_size, easting, northing)
    if cell.cell_id != cell_id:
        raise GridError(f"격자 ID는 앞에 0을 붙이지 않은 형식이어야 합니다: {cell_id!r}")
    return cell


@dataclass(frozen=True)
class GridExtent:
    """격자 칸 단위로 맞춘 직사각형 범위. 행 번호는 위(북)쪽부터 센다."""

    spec: GridSpec
    easting_min: int
    northing_min: int
    ncols: int
    nrows: int

    def __post_init__(self) -> None:
        size = self.spec.cell_size
        if self.easting_min % size or self.northing_min % size:
            raise GridError(f"범위의 모서리가 {size}m 배수가 아닙니다.")
        if self.ncols <= 0 or self.nrows <= 0:
            raise GridError("범위의 크기가 0입니다.")

    @classmethod
    def covering(cls, spec: GridSpec, bounds: tuple[float, float, float, float]) -> "GridExtent":
        """(서, 남, 동, 북) 경계를 모두 덮는 가장 작은 격자 범위."""
        west, south, east, north = bounds
        size = spec.cell_size
        easting_min = math.floor(west) // size * size
        northing_min = math.floor(south) // size * size
        easting_max = -(-math.ceil(east) // size) * size
        northing_max = -(-math.ceil(north) // size) * size
        return cls(
            spec,
            easting_min,
            northing_min,
            (easting_max - easting_min) // size,
            (northing_max - northing_min) // size,
        )

    @property
    def easting_max(self) -> int:
        return self.easting_min + self.ncols * self.spec.cell_size

    @property
    def northing_max(self) -> int:
        return self.northing_min + self.nrows * self.spec.cell_size

    def expanded(self, margin_m: int) -> "GridExtent":
        """사방으로 margin_m(격자 크기의 배수)만큼 넓힌 범위."""
        size = self.spec.cell_size
        if margin_m < 0 or margin_m % size:
            raise GridError(f"여유 거리는 {size}m 배수여야 합니다. (받은 값: {margin_m})")
        cells = margin_m // size
        return GridExtent(
            self.spec,
            self.easting_min - margin_m,
            self.northing_min - margin_m,
            self.ncols + 2 * cells,
            self.nrows + 2 * cells,
        )

    def pixels_per_cell(self, pixel_size: int) -> int:
        """격자 한 변에 들어가는 화소 수. 격자 크기가 화소 크기의 배수여야 한다."""
        if pixel_size <= 0 or self.spec.cell_size % pixel_size:
            raise GridError(
                f"격자 크기 {self.spec.cell_size}m가 화소 크기 {pixel_size}m의 배수가 아닙니다."
            )
        return self.spec.cell_size // pixel_size

    def pixel_shape(self, pixel_size: int) -> tuple[int, int]:
        """(행, 열) 화소 수."""
        per_cell = self.pixels_per_cell(pixel_size)
        return self.nrows * per_cell, self.ncols * per_cell

    def row_col(self, easting: IntArray, northing: IntArray) -> tuple[IntArray, IntArray]:
        """모서리 좌표가 이 범위의 몇 번째 행(위에서부터)·열인지. 범위 밖이면 GridError."""
        size = self.spec.cell_size
        cols = (easting - self.easting_min) // size
        rows = (self.northing_max - northing) // size - 1
        inside = (cols >= 0) & (cols < self.ncols) & (rows >= 0) & (rows < self.nrows)
        if not inside.all():
            raise GridError("범위 밖의 격자가 있습니다.")
        return rows, cols


@dataclass(frozen=True, eq=False)
class CellSet:
    """범위 안의 일부 격자. 위쪽부터(northing 내림차순), 같은 줄에서는 서쪽부터 정렬돼 있다."""

    extent: GridExtent
    easting: IntArray
    northing: IntArray

    def __len__(self) -> int:
        return int(self.easting.size)


def cells_with_center_in(geometry: BaseGeometry, spec: GridSpec) -> CellSet:
    """격자 중심이 geometry 안에 있는 격자를 찾는다. 경계선 위의 중심은 포함하지 않는다."""
    extent = GridExtent.covering(spec, geometry.bounds)
    size = spec.cell_size
    col_centers = extent.easting_min + size * (np.arange(extent.ncols, dtype=np.float64) + 0.5)
    row_centers = extent.northing_max - size * (np.arange(extent.nrows, dtype=np.float64) + 0.5)
    center_e, center_n = np.meshgrid(col_centers, row_centers)
    shapely.prepare(geometry)
    inside = shapely.contains_xy(geometry, center_e.ravel(), center_n.ravel())
    rows, cols = np.nonzero(inside.reshape(extent.nrows, extent.ncols))
    easting = (extent.easting_min + cols * size).astype(np.int64)
    northing = (extent.northing_max - (rows + 1) * size).astype(np.int64)
    return CellSet(extent, easting, northing)
