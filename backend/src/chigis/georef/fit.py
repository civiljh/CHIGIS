"""`POST /api/v1/georef/fit`의 계산: 화면에서 고친 기준점으로 비교표와 어긋남을 다시 구한다.

아무것도 저장하지 않는다. 기준점의 `old`는 지금 방식으로 놓인 옛 지도 위의 자리라서, 지금 방식의
역으로 화소를 구해 문서의 계산과 같은 방법(화소 소수 1자리, 블록 교차검증)을 쓴다.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.geo.crs import LAT_RANGE, LON_RANGE, analysis_to_lonlat
from chigis.geo.errors import CoordinateError
from chigis.georef import corners
from chigis.georef.control import snap_pixels
from chigis.georef.evaluate import (
    CrossValidation,
    Stats,
    cross_validate,
    sheet_stats,
    smallest_median,
)
from chigis.georef.settings import GeorefSettings
from chigis.georef.transforms import TRANSFORMS, FitError, Mapping, TransformId, fit
from chigis.histmap.georef import uv_to_pixel
from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]

MAX_TARGET_M: Final = 2000.0
"""`target`이 지금 자리에서 이보다 멀면 거절한다."""
GRID_STEP_PX: Final = 1000
NEAREST_M: Final = 2000.0
"""가장 가까운 기준점이 이보다 먼 격자 자리는 `to`를 주지 않는다."""

OUT_OF_RANGE: Final = "경위도가 경주 주변 범위를 벗어났습니다."
OUTSIDE_SHEET: Final = "옛 지도 위의 자리(old)가 이 도엽의 도곽 밖입니다."
TOO_FAR: Final = "맞춘 자리(target)가 지금 자리에서 2km보다 멉니다."


class FitInputError(Exception):
    """받은 점을 쓸 수 없다. 메시지와 `code`에는 좌표를 담지 않는다."""

    def __init__(self, code: str, message: str, point: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.point = point


@dataclass(frozen=True, eq=False)
class TransformResult:
    id: TransformId
    usable: bool
    reason: str | None
    cv: Stats | None


@dataclass(frozen=True, eq=False)
class FitOutcome:
    pixels: FloatArray
    residual: FloatArray
    """고른 변환의 교차검증 어긋남(N, 2). 건너뛴 블록이거나 맞추지 못하면 NaN."""
    fitted: FloatArray
    """모든 점으로 맞춘 뒤 남은 어긋남(N, 2). 맞추지 못하면 NaN."""
    transforms: tuple[TransformResult, ...]
    best: TransformId | None
    grid: tuple[tuple[tuple[float, float], tuple[float, float] | None], ...]
    """(지금 방식의 자리, 고른 변환의 자리) 경위도 쌍."""


@dataclass(frozen=True, eq=False)
class _Points:
    pixels: FloatArray
    current: FloatArray
    target: FloatArray


def _first(flags: NDArray[np.bool_]) -> int:
    return int(np.flatnonzero(flags)[0])


def _check_range(lonlat: FloatArray) -> None:
    lon, lat = lonlat[:, 0], lonlat[:, 1]
    outside = (lon < LON_RANGE[0]) | (lon > LON_RANGE[1])
    outside |= (lat < LAT_RANGE[0]) | (lat > LAT_RANGE[1])
    if outside.any():
        raise FitInputError("georef_point_out_of_range", OUT_OF_RANGE, _first(outside))


def _points(sheet: Sheet, old: FloatArray, target: FloatArray) -> _Points:
    """받은 경위도를 검사하고 화소와 m 좌표로 바꾼다. 문제가 있으면 `FitInputError`."""
    _check_range(old)
    _check_range(target)
    u, v = corners.frame_fraction(sheet, old)
    x, y = uv_to_pixel(sheet, u, v)
    outside = ~corners.within(sheet, u, v, x, y)
    if outside.any():
        raise FitInputError("georef_point_outside_sheet", OUTSIDE_SHEET, _first(outside))
    pixels = snap_pixels(np.column_stack([x, y]))
    current = corners.to_ground(sheet, pixels)
    wanted = corners.ground_of_lonlat(target)
    far = np.linalg.norm(wanted - current, axis=1) > MAX_TARGET_M
    if far.any():
        raise FitInputError("georef_target_too_far", TOO_FAR, _first(far))
    return _Points(pixels, current, wanted)


def _fitted(
    sheet: Sheet, kind: TransformId, points: _Points
) -> tuple[Mapping | None, FloatArray, str | None]:
    """모든 점으로 맞춘 (변환, 점에서의 값, 쓸 수 없는 까닭). `corners`는 맞추지 않는다."""
    none = np.full_like(points.current, np.nan)
    try:
        mapping: Mapping = (
            (lambda p: corners.to_ground(sheet, p))
            if kind == "corners"
            else fit(kind, points.pixels, points.target)
        )
        return mapping, mapping(points.pixels), None
    except FitError as error:
        return None, none, str(error)


def _position(point: FloatArray) -> tuple[float, float] | None:
    """m 좌표를 [경도, 위도]로. 경주 주변 범위를 벗어나면 None."""
    try:
        lon, lat = analysis_to_lonlat(float(point[0]), float(point[1]))
    except CoordinateError:
        return None
    return round(lon, 7), round(lat, 7)


def _grid_pixels(sheet: Sheet) -> FloatArray:
    """도곽 안의 1,000화소 간격 자리(위에서 아래, 왼쪽에서 오른쪽)."""
    width, height = sheet.size
    xs = np.arange(GRID_STEP_PX, width, GRID_STEP_PX, dtype=np.float64)
    ys = np.arange(GRID_STEP_PX, height, GRID_STEP_PX, dtype=np.float64)
    grid_x, grid_y = np.meshgrid(xs, ys)
    pixels = np.column_stack([grid_x.ravel(), grid_y.ravel()])
    u_and_v = corners.frame_fraction_of_pixels(sheet, pixels)
    inside = np.all((u_and_v >= 0) & (u_and_v <= 1), axis=1)
    return pixels[inside]


def _grid(
    sheet: Sheet, mapping: Mapping | None, points: _Points
) -> tuple[tuple[tuple[float, float], tuple[float, float] | None], ...]:
    pixels = _grid_pixels(sheet)
    current = corners.to_ground(sheet, pixels)
    positions = corners.to_lonlat(sheet, pixels)
    moved: FloatArray | None = None
    if mapping is not None:
        try:
            moved = mapping(pixels)
        except FitError:
            moved = None
    rows = []
    for number, (lon, lat) in enumerate(positions):
        start = (round(float(lon), 7), round(float(lat), 7))
        end = None
        near = np.linalg.norm(points.current - current[number], axis=1).min() <= NEAREST_M
        if moved is not None and near:
            end = _position(moved[number])
        rows.append((start, end))
    return tuple(rows)


def _result(validation: CrossValidation, kind: TransformId, reason: str | None) -> TransformResult:
    usable = reason is None
    return TransformResult(kind, usable, reason, sheet_stats(validation, kind) if usable else None)


def fit_points(
    sheet: Sheet,
    transform: TransformId,
    old: FloatArray,
    target: FloatArray,
    settings: GeorefSettings,
) -> FitOutcome:
    """`old`·`target`(N, 2)은 경위도다. 점을 쓸 수 없으면 `FitInputError`."""
    points = _points(sheet, old, target)
    validation = cross_validate(points.pixels, points.current, points.target, settings)
    results: list[TransformResult] = []
    chosen: tuple[Mapping | None, FloatArray] = (None, np.full_like(points.current, np.nan))
    for kind in TRANSFORMS:
        mapping, values, reason = _fitted(sheet, kind, points)
        results.append(_result(validation, kind, reason))
        if kind == transform:
            chosen = (mapping, values)
    stats = {result.id: result.cv for result in results}
    mapping, values = chosen
    return FitOutcome(
        pixels=points.pixels,
        residual=validation.residuals[transform],
        fitted=values - points.target,
        transforms=tuple(results),
        best=smallest_median(stats, TRANSFORMS),
        grid=_grid(sheet, mapping, points),
    )
