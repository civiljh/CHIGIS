"""표고(`cop_dem_glo30`)·토지피복(`esa_worldcover_2021`)의 품질 검사. 순수 함수다.

배열은 EPSG:4326의 북향 격자이며 `transform`은 그 격자의 아핀 변환이다. `covered`는 타일에서 값을
가져온 화소다. 하나라도 `fail`이면 결과를 저장하지 않는다.
"""

import math
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray
from pydantic import JsonValue
from rasterio.transform import Affine

from chigis import region
from chigis.catalog.quality import QualityCheck, make_check, skipped

Bounds = tuple[float, float, float, float]
"""(west, south, east, north), 도."""

ELEVATION_RANGE_M: Final = (-50.0, 1_500.0)
# ESA WorldCover v200 분류 코드. 0은 값이 없는 화소다.
WORLDCOVER_CODES: Final = frozenset({10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100})
_EDGE_SLACK: Final = 1e-9


def _window_bounds(shape: tuple[int, int], transform: Affine) -> Bounds:
    height, width = shape
    west, north = transform.c, transform.f
    return west, north + height * transform.e, west + width * transform.a, north


def _contains(outer: Bounds, inner: Bounds) -> bool:
    return (
        outer[0] <= inner[0] + _EDGE_SLACK
        and outer[1] <= inner[1] + _EDGE_SLACK
        and outer[2] >= inner[2] - _EDGE_SLACK
        and outer[3] >= inner[3] - _EDGE_SLACK
    )


def _bounds_value(bounds: Bounds) -> JsonValue:
    return [round(value, 6) for value in bounds]


def _check_coverage(
    covered: NDArray[np.bool_], transform: Affine, requested: Bounds
) -> QualityCheck:
    share = float(covered.mean()) if covered.size else 0.0
    inside = _contains(_window_bounds(covered.shape, transform), requested)
    expected = f"요청 범위 {_bounds_value(requested)}가 모두 타일 값으로 채워짐"
    if share == 1.0 and inside:
        return make_check(
            "coverage", "pass", share, expected, "요청한 범위를 타일 값으로 모두 덮었습니다."
        )
    missing = int((~covered).sum())
    reason = (
        f"어느 타일도 덮지 않은 화소가 {missing:,}개 있습니다."
        if missing
        else "결과 범위가 요청한 범위보다 좁습니다."
    )
    return make_check("coverage", "fail", round(share, 6), expected, reason)


def _pixels_over(bounds: Bounds, transform: Affine) -> tuple[slice, slice]:
    """`bounds`에 걸치는 화소의 (행, 열) 범위. 범위는 결과 격자 안에 있어야 한다."""
    west, south, east, north = bounds
    col0 = math.floor((west - transform.c) / transform.a + _EDGE_SLACK)
    col1 = math.ceil((east - transform.c) / transform.a - _EDGE_SLACK)
    row0 = math.floor((north - transform.f) / transform.e + _EDGE_SLACK)
    row1 = math.ceil((south - transform.f) / transform.e - _EDGE_SLACK)
    return slice(max(row0, 0), row1), slice(max(col0, 0), col1)


def _check_margin(
    data: NDArray[np.floating[Any]],
    covered: NDArray[np.bool_],
    transform: Affine,
    required: Bounds,
) -> QualityCheck:
    """격자 계산이 읽는 범위에는 타일 값이 빠짐없이 있어야 한다."""
    height, width = data.shape
    window = _window_bounds((height, width), transform)
    expected = f"격자 계산이 쓰는 범위(경계 바깥 3km 포함) {_bounds_value(required)}에 값이 있음"
    if not _contains(window, required):
        return make_check(
            "margin_3km",
            "fail",
            _bounds_value(window),
            expected,
            "경계 바깥 3km까지의 범위를 다 덮지 못합니다.",
        )
    rows, cols = _pixels_over(required, transform)
    filled = covered[rows, cols] & np.isfinite(data[rows, cols])
    missing = int((~filled).sum())
    if missing:
        return make_check(
            "margin_3km",
            "fail",
            missing,
            expected,
            f"경계 바깥 3km까지의 범위에 값이 없는 화소가 {missing:,}개 있습니다.",
        )
    return make_check(
        "margin_3km",
        "pass",
        _bounds_value(window),
        expected,
        "경계 바깥 3km까지의 범위에 값이 있습니다.",
    )


def _check_empty(data: NDArray[np.floating[Any]]) -> QualityCheck:
    empty = int((~np.isfinite(data)).sum())
    if empty == 0:
        return make_check("empty_values", "pass", 0, 0, "값이 빈 화소가 없습니다.")
    return make_check("empty_values", "fail", empty, 0, f"값이 빈 화소가 {empty:,}개 있습니다.")


def _check_range(data: NDArray[np.floating[Any]]) -> QualityCheck:
    finite = data[np.isfinite(data)]
    if finite.size == 0:
        return skipped("value_range", "값이 있는 화소가 없습니다")
    low, high = float(finite.min()), float(finite.max())
    value: JsonValue = {"min": round(low, 2), "max": round(high, 2)}
    expected = f"{ELEVATION_RANGE_M[0]:,.0f}–{ELEVATION_RANGE_M[1]:,.0f}m"
    if ELEVATION_RANGE_M[0] <= low and high <= ELEVATION_RANGE_M[1]:
        return make_check(
            "value_range", "pass", value, expected, f"표고는 {low:,.1f}m에서 {high:,.1f}m입니다."
        )
    return make_check(
        "value_range",
        "fail",
        value,
        expected,
        f"표고로 볼 수 없는 값이 있습니다({low:,.1f}m ~ {high:,.1f}m).",
    )


def _check_elevation_point(data: NDArray[np.floating[Any]], transform: Affine) -> QualityCheck:
    """정해 둔 지점 둘레의 표고가 평지의 값인지 본다.

    표면 모형이므로 건물 한 채의 영향을 받지 않게 3×3 화소의 중앙값을 쓴다.
    """
    point = region.current().checks.elevation_point
    if point is None:
        return skipped("elevation_point", "표고를 확인할 지점이 정해져 있지 않습니다")
    column = math.floor((point.lon - transform.c) / transform.a)
    row = math.floor((point.lat - transform.f) / transform.e)
    low, high = point.range_m
    expected = f"{point.name} 둘레 3×3 화소의 중앙값 {low:.0f}–{high:.0f}m"
    height, width = data.shape
    around = (
        data[max(row - 1, 0) : row + 2, max(column - 1, 0) : column + 2]
        if 0 <= row < height and 0 <= column < width
        else data[:0, :0]
    )
    finite = around[np.isfinite(around)]
    if finite.size == 0:
        return make_check(
            point.check_id, "fail", None, expected, f"{point.name} 둘레의 표고가 없습니다."
        )
    median = round(float(np.median(finite)), 2)
    if low <= median <= high:
        return make_check(
            point.check_id,
            "pass",
            median,
            expected,
            f"{point.name} 둘레의 표고는 {median}m입니다.",
        )
    return make_check(
        point.check_id,
        "fail",
        median,
        expected,
        f"{point.name} 둘레의 표고 {median}m가 평지의 값이 아닙니다. 좌표가 어긋났을 수 있습니다.",
    )


def run_dem_checks(
    data: NDArray[np.floating[Any]],
    covered: NDArray[np.bool_],
    transform: Affine,
    *,
    requested: Bounds,
    required: Bounds,
) -> list[QualityCheck]:
    return [
        _check_coverage(covered, transform, requested),
        _check_margin(data, covered, transform, required),
        _check_empty(data),
        _check_range(data),
        _check_elevation_point(data, transform),
    ]


def _check_codes(data: NDArray[np.uint8]) -> QualityCheck:
    values, counts = np.unique(data, return_counts=True)
    unknown = {
        int(value): int(count)
        for value, count in zip(values, counts, strict=True)
        if int(value) not in WORLDCOVER_CODES and value != 0
    }
    expected = "WorldCover 분류 코드(10–100)와 0(값 없음)만 있음"
    present: JsonValue = [int(value) for value in values]
    if not unknown:
        return make_check(
            "known_codes",
            "pass",
            present,
            expected,
            "알려진 코드만 있습니다.",
        )
    return make_check(
        "known_codes",
        "fail",
        len(unknown),
        expected,
        f"분류표에 없는 코드가 {len(unknown)}종 있습니다.",
        [f"코드 {code}: {count:,}화소" for code, count in sorted(unknown.items())],
    )


def _check_nodata_ratio(data: NDArray[np.uint8]) -> QualityCheck:
    ratio = round(float((data == 0).mean()), 6) if data.size else 0.0
    return make_check(
        "nodata_ratio",
        "pass",
        ratio,
        "기록용(기준 없음)",
        f"값이 없는(0) 화소의 비율은 {ratio:.4%}입니다.",
    )


def run_landcover_checks(
    data: NDArray[np.uint8],
    covered: NDArray[np.bool_],
    transform: Affine,
    *,
    requested: Bounds,
) -> list[QualityCheck]:
    return [
        _check_coverage(covered, transform, requested),
        _check_codes(data),
        _check_nodata_ratio(data),
    ]
