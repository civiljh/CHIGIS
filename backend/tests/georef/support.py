"""자동 위치 맞춤 시험용 가짜 지형·가짜 도엽·가짜 표고 자료. 실제 지도와 표고는 쓰지 않는다.

지형은 방향과 파장이 다른 물결을 더한 함수다. 옛 지도 그림은 그 지형의 등고선을 화소 좌표에 그린
것이며, `shift`를 주면 화소 p의 그림에는 지금 방식의 `p + shift` 자리의 지형이 그려진다.
"""

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.transform import from_origin
from scipy import ndimage

from chigis.georef import corners
from chigis.georef.settings import SETTINGS, GeorefSettings
from chigis.histmap.render import Gray
from chigis.histmap.sheets import Inset, Sheet

FloatArray = NDArray[np.float64]

PIXEL_M = 3.2
MARGIN = 100
"""가짜 그림의 도곽 밖 여백(화소)."""
LAT, LON = 35.82, 129.20
"""가짜 도엽의 남서쪽 모서리(도쿄 측지계)."""
INTERVAL_M = 10.0

SMALL: GeorefSettings = replace(
    SETTINGS, window=64, step=40, search=8, block_px=400, exclusion_px=200
)
"""작은 도엽에서 처음부터 끝까지 돌리는 시험용 설정."""


def terrain(easting: FloatArray, northing: FloatArray) -> FloatArray:
    """가짜 높이(m). 물결의 파장은 250–1,100m, 경사는 대체로 0.1–0.5다."""
    rng = np.random.default_rng(7)
    height = np.full(easting.shape, 100.0)
    for _ in range(10):
        wavelength = float(rng.uniform(250, 1100))
        angle = float(rng.uniform(0, math.pi))
        phase = float(rng.uniform(0, 2 * math.pi))
        along = easting * math.cos(angle) + northing * math.sin(angle)
        height += 0.02 * wavelength * np.sin(2 * math.pi * along / wavelength + phase)
    return height


def make_sheet(
    sheet_id: str,
    width: int,
    height: int,
    *,
    west: float = LON,
    south: float = LAT,
) -> Sheet:
    """도곽이 `width`×`height` 화소이고 화소 하나가 땅에서 약 3.2m인 도엽."""
    lon_span = width * PIXEL_M / (111_320 * math.cos(math.radians(south)))
    lat_span = height * PIXEL_M / 110_950
    return Sheet(
        sheet_id=sheet_id,
        name="試",
        name_ko=f"시험{sheet_id[-1]}",
        size=(width + 2 * MARGIN, height + 2 * MARGIN),
        surveyed=1915,
        revised=1936,
        west=west,
        south=south,
        east=west + lon_span,
        north=south + lat_span,
        top_left=(MARGIN, MARGIN),
        top_right=(MARGIN + width, MARGIN),
        bottom_left=(MARGIN, MARGIN + height),
        bottom_right=(MARGIN + width, MARGIN + height),
        inset=Inset(left=2, top=2, right=2, bottom=2),
        reference_sha256="0" * 64,
    )


def _ground_grid(sheet: Sheet, shift: tuple[float, float]) -> tuple[FloatArray, FloatArray]:
    """모든 화소의 지금 방식 땅 좌표(옮긴 자리). 16화소 격자에서 계산해 사이를 선형으로 채운다."""
    width, height = sheet.size
    xs = np.arange(0, width + 16, 16, dtype=np.float64)
    ys = np.arange(0, height + 16, 16, dtype=np.float64)
    grid_x, grid_y = np.meshgrid(xs, ys)
    points = np.column_stack([grid_x.ravel() + shift[0], grid_y.ravel() + shift[1]])
    ground = corners.to_ground(sheet, points)
    rows, columns = np.mgrid[0:height, 0:width]
    positions = np.stack([rows / 16, columns / 16])
    easting, northing = (
        ndimage.map_coordinates(ground[:, n].reshape(grid_x.shape), positions, order=1)
        for n in (0, 1)
    )
    return np.asarray(easting), np.asarray(northing)


def contour_image(sheet: Sheet, shift: tuple[float, float] = (0.0, 0.0)) -> Gray:
    """여백 검정, 도곽 안은 등고선(어두운 선). 화소마다 작은 잡음을 섞는다."""
    easting, northing = _ground_grid(sheet, shift)
    heights = terrain(easting, northing)
    gy, gx = np.gradient(heights)
    levels = heights / INTERVAL_M
    distance = np.abs(levels - np.round(levels)) * INTERVAL_M / (np.hypot(gx, gy) + 1e-9)
    noise = np.random.default_rng(1).normal(0, 6, heights.shape)
    image = np.where(distance < 1.3, 90.0, 215.0) + noise
    image = ndimage.gaussian_filter(image, 0.7)
    gray = np.clip(image, 0, 255).astype(np.uint8)
    left, top = int(sheet.top_left[0]), int(sheet.top_left[1])
    right, bottom = int(sheet.bottom_right[0]), int(sheet.bottom_right[1])
    out = np.zeros(gray.shape, dtype=np.uint8)
    out[top : bottom + 1, left : right + 1] = gray[top : bottom + 1, left : right + 1]
    return out


def write_dem(path: Path, sheets: tuple[Sheet, ...], *, resolution: float = 1 / 3600) -> None:
    """도엽들을 덮는 가짜 표고 자료(EPSG:4326)."""
    frame = np.vstack(
        [
            corners.to_lonlat(
                sheet,
                np.array(
                    [
                        sheet.top_left,
                        sheet.top_right,
                        sheet.bottom_left,
                        sheet.bottom_right,
                    ],
                    dtype=np.float64,
                ),
            )
            for sheet in sheets
        ]
    )
    west, south = frame.min(axis=0) - 0.01
    east, north = frame.max(axis=0) + 0.01
    columns = math.ceil((east - west) / resolution)
    rows = math.ceil((north - south) / resolution)
    lon = west + (np.arange(columns) + 0.5) * resolution
    lat = north - (np.arange(rows) + 0.5) * resolution
    grid_lon, grid_lat = np.meshgrid(lon, lat)
    ground = corners.ground_of_lonlat(np.column_stack([grid_lon.ravel(), grid_lat.ravel()]))
    values = terrain(ground[:, 0], ground[:, 1]).reshape(rows, columns).astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=columns,
        height=rows,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(west, north, resolution, resolution),
    ) as target:
        target.write(values, 1)
