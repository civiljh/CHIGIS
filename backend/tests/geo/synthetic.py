"""GEO-001 시험용 인공 자료.

모든 좌표와 값은 시험을 위해 임의로 정한 것이며 실제 자료가 아니다. 위치만 경주 시내
부근(EPSG:5179 E1155000, N1760000)에 둬서, 경도·위도 범위 검사를 통과하게 한다.
파일은 시험 때 임시 폴더에 만들고 저장소에는 두지 않는다.
"""

import math
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.transform import from_origin
from shapely.geometry import LineString, MultiPolygon, Point, Polygon

E0 = 1_155_000
N0 = 1_760_000
CELL = 100

# 표고 평면: z = BASE + GRADE_E·(E−E0) + GRADE_N·(N−N0). 경사는 atan(√(0.2²+0.1²)) ≈ 12.6°다.
PLANE_BASE = 600.0
GRADE_E = 0.2
GRADE_N = 0.1
EXPECTED_SLOPE_DEG = math.degrees(math.atan(math.hypot(GRADE_E, GRADE_N)))

DEM_STEP = 1 / 3600
LANDCOVER_STEP = 1 / 12000

# 표고 래스터 여유: 3km 여유까지 모두 덮는 값과, 반경 500m 창에 필요한 만큼만 덮는 값.
FULL_DEM_MARGIN_M = 3300
CELLS_PLUS_WINDOW_MARGIN_M = 1000

# 토지피복 조각(코드, (서, 남, 동, 북)). 가장자리는 격자 경계에 맞춘다.
CROP_PATCH = (40, (E0, N0, E0 + 600, N0 + 300))
BUILT_PATCH = (50, (E0 + 700, N0 + 700, E0 + 1100, N0 + 1000))
WATER_PATCH = (80, (E0 + 1200, N0 + 300, E0 + 2300, N0 + 700))
# 격자 한 칸(E0+300, N0+1100)의 30%만 덮는 작은 못. 수면이 절반 미만이라 분석에 남아야 한다.
POND_PATCH = (80, (E0 + 300, N0 + 1100, E0 + 330, N0 + 1200))
POND_CELL = (E0 + 300, N0 + 1100)
DEFAULT_PATCHES = (CROP_PATCH, BUILT_PATCH, WATER_PATCH, POND_PATCH)

_TO_LONLAT = Transformer.from_crs(5179, 4326, always_xy=True)
_TO_ANALYSIS = Transformer.from_crs(4326, 5179, always_xy=True)

Extent = tuple[float, float, float, float]  # (서, 남, 동, 북), EPSG:5179 미터


def boundary_polygon() -> Polygon:
    """ㄱ자 모양. 동쪽 변이 격자 경계에 맞지 않는다(격자 중심 기준 포함 여부가 갈린다)."""
    return Polygon(
        [
            (E0, N0),
            (E0 + 2030, N0),
            (E0 + 2030, N0 + 1000),
            (E0 + 1000, N0 + 1000),
            (E0 + 1000, N0 + 1530),
            (E0, N0 + 1530),
        ]
    )


def expected_candidate_corners() -> list[tuple[int, int]]:
    """경계 안에 중심이 들어오는 격자의 왼쪽 아래 모서리. 격자마다 직접 점 포함을 따져 구한다."""
    polygon = boundary_polygon()
    corners = []
    for northing in range(N0, N0 + 1700, CELL):
        for easting in range(E0, E0 + 2200, CELL):
            if Point(easting + CELL / 2, northing + CELL / 2).within(polygon):
                corners.append((easting, northing))
    return corners


def cell_id(easting: int, northing: int) -> str:
    return f"{CELL}m_E{easting}_N{northing}"


def cells_inside(patch: tuple[int, Extent]) -> set[tuple[int, int]]:
    """조각 안에 통째로 들어가는 후보 격자."""
    west, south, east, north = patch[1]
    return {
        (e, n)
        for e, n in expected_candidate_corners()
        if west <= e and e + CELL <= east and south <= n and n + CELL <= north
    }


def default_lines() -> list[tuple[str, LineString]]:
    return [
        # 경계 남쪽 바깥을 동서로 지나는 하천. 경계 밖 하천도 거리에 반영돼야 한다.
        ("river", LineString([(E0 - 2500, N0 - 300), (E0 + 5000, N0 - 300)])),
        # 경계 동쪽 바깥을 남북으로 지나는 소하천.
        ("stream", LineString([(E0 + 2600, N0 - 2000), (E0 + 2600, N0 + 4000)])),
        # 경계 한가운데를 지나는 수로. 거리 계산에서 빠져야 한다.
        ("canal", LineString([(E0 + 500, N0 - 100), (E0 + 500, N0 + 1500)])),
    ]


def expected_distances(center_e: float, center_n: float) -> tuple[float, float]:
    """(dist_water_m, dist_river_m)의 정답. canal은 뺀다."""
    river = center_n - (N0 - 300)
    stream = abs(center_e - (E0 + 2600))
    return min(river, stream), river


def plane(easting: NDArray[np.float64], northing: NDArray[np.float64]) -> NDArray[np.float64]:
    return PLANE_BASE + GRADE_E * (easting - E0) + GRADE_N * (northing - N0)


def expected_plane_relief(pixel_m: int = 25, radius_m: int = 500) -> float:
    """평면에서 화소 하나의 (표고 − 반경 안 최저 표고). 정수 화소 오프셋을 모두 따져 구한다."""
    reach = radius_m // pixel_m
    best = 0.0
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            if dx * dx + dy * dy <= reach * reach:
                best = max(best, pixel_m * (GRADE_E * dx + GRADE_N * dy))
    return best


def _write_layer(frame: gpd.GeoDataFrame, path: Path, layer: str) -> None:
    """좌표계 없는 층을 일부러 쓸 때 나는 경고(시험이 의도한 상황)만 걸러 낸다."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="'crs' was not provided")
        frame.to_file(path, layer=layer, driver="GPKG")


def write_boundary(path: Path, crs: str | None = "EPSG:5179") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame(
        {"name": ["시험용 경계"], "osm_id": [1]},
        geometry=[MultiPolygon([boundary_polygon()])],
        crs=crs,
    )
    _write_layer(frame, path, "boundary")


def write_waterways(
    path: Path,
    lines: Sequence[tuple[str, LineString]] | None = None,
    crs: str | None = "EPSG:5179",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    chosen = list(default_lines() if lines is None else lines)
    frame = gpd.GeoDataFrame(
        {
            "osm_id": list(range(1, len(chosen) + 1)),
            "kind": [kind for kind, _ in chosen],
            "name": [None] * len(chosen),
        },
        geometry=[line for _, line in chosen],
        crs=crs,
    )
    _write_layer(frame, path, "waterways")


def _lonlat_box(extent: Extent, step: float) -> tuple[float, float, int, int]:
    """EPSG:5179 범위를 덮는, `step`도 격자에 맞춘 경도·위도 상자: (서, 북, 열 수, 행 수)."""
    west, south, east, north = extent
    ring_e = np.concatenate(
        [
            np.linspace(west, east, 60),
            np.full(60, east),
            np.linspace(east, west, 60),
            np.full(60, west),
        ]
    )
    ring_n = np.concatenate(
        [
            np.full(60, south),
            np.linspace(south, north, 60),
            np.full(60, north),
            np.linspace(north, south, 60),
        ]
    )
    lon, lat = _TO_LONLAT.transform(ring_e, ring_n)
    inverse = round(1 / step)
    lon_min = math.floor(float(np.min(lon)) * inverse) / inverse
    lon_max = math.ceil(float(np.max(lon)) * inverse) / inverse
    lat_min = math.floor(float(np.min(lat)) * inverse) / inverse
    lat_max = math.ceil(float(np.max(lat)) * inverse) / inverse
    return (
        lon_min,
        lat_max,
        round((lon_max - lon_min) * inverse),
        round((lat_max - lat_min) * inverse),
    )


def _pixel_centers_analysis(
    extent: Extent, step: float
) -> tuple[NDArray[np.float64], NDArray[np.float64], tuple[float, float, int, int]]:
    west, north, cols, rows = box = _lonlat_box(extent, step)
    lon = west + (np.arange(cols) + 0.5) * step
    lat = north - (np.arange(rows) + 0.5) * step
    grid_lon, grid_lat = np.meshgrid(lon, lat)
    easting, northing = _TO_ANALYSIS.transform(grid_lon, grid_lat)
    return np.asarray(easting), np.asarray(northing), box


def _write_raster(
    path: Path,
    data: NDArray[np.generic],
    box: tuple[float, float, int, int],
    step: float,
    crs: str | None,
    nodata: float | None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    west, north, cols, rows = box
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=rows,
        width=cols,
        count=1,
        dtype=str(data.dtype),
        crs=crs,
        transform=from_origin(west, north, step, step),
        nodata=nodata,
    ) as dataset:
        dataset.write(data, 1)


def margin_extent(margin_m: float) -> Extent:
    """후보 격자 범위(E0..E0+2100, N0..N0+1600)를 margin_m만큼 넓힌 범위."""
    return E0 - margin_m, N0 - margin_m, E0 + 2100 + margin_m, N0 + 1600 + margin_m


def write_dem(
    path: Path,
    extent: Extent | None = None,
    crs: str | None = "EPSG:4326",
    edit: Callable[[NDArray[np.float32]], None] | None = None,
    nodata: float | None = None,
) -> None:
    """EPSG:4326 1초각 표고 래스터. 값은 EPSG:5179 평면 `plane`을 화소 중심에서 잰 것이다."""
    area = extent if extent is not None else margin_extent(FULL_DEM_MARGIN_M)
    easting, northing, box = _pixel_centers_analysis(area, DEM_STEP)
    data = plane(easting, northing).astype(np.float32)
    if edit is not None:
        edit(data)
    _write_raster(path, data, box, DEM_STEP, crs, nodata)


def write_landcover(
    path: Path,
    extent: Extent | None = None,
    patches: Sequence[tuple[int, Extent]] = DEFAULT_PATCHES,
    crs: str | None = "EPSG:4326",
    dtype: str = "uint8",
) -> None:
    """EPSG:4326 10m급 토지피복 래스터. 기본은 수목(10)이고 조각 안은 해당 코드다."""
    area = extent if extent is not None else margin_extent(200)
    easting, northing, box = _pixel_centers_analysis(area, LANDCOVER_STEP)
    data = np.full(easting.shape, 10, dtype=dtype)
    for code, (west, south, east, north) in patches:
        inside = (easting >= west) & (easting < east) & (northing >= south) & (northing < north)
        data[inside] = code
    _write_raster(path, data, box, LANDCOVER_STEP, crs, 0 if dtype == "uint8" else None)


@dataclass(frozen=True)
class RawPaths:
    root: Path

    @property
    def boundary(self) -> Path:
        return self.root / "osm_gyeongju" / "boundary.gpkg"

    @property
    def waterways(self) -> Path:
        return self.root / "osm_gyeongju" / "waterways.gpkg"

    @property
    def dem(self) -> Path:
        return self.root / "cop_dem_glo30" / "dem.tif"

    @property
    def landcover(self) -> Path:
        return self.root / "esa_worldcover_2021" / "landcover.tif"


def make_raw_dir(root: Path) -> RawPaths:
    """모든 입력이 정상인 인공 raw 폴더."""
    paths = RawPaths(root)
    write_boundary(paths.boundary)
    write_waterways(paths.waterways)
    write_dem(paths.dem)
    write_landcover(paths.landcover)
    return paths
