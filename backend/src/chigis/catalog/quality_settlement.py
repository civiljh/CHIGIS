"""연도별 시가지(`dlr_wsf_evolution`)의 품질 검사. 순수 함수다.

배열은 EPSG:4326의 북향 격자이고 화소 값은 그 화소가 시가지로 처음 잡힌 해(0은 자료 없음)다.
하나라도 `fail`이면 결과를 저장하지 않는다.
"""

from typing import Any, Final

import numpy as np
import rasterio.features
from numpy.typing import NDArray
from rasterio.transform import Affine
from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.catalog.quality import QualityCheck, make_check
from chigis.catalog.quality_raster import Bounds, _check_coverage

FIRST_YEAR: Final = 1985
LAST_YEAR: Final = 2015


def _settled(data: NDArray[Any]) -> NDArray[np.bool_]:
    return (data >= FIRST_YEAR) & (data <= LAST_YEAR)


def _check_values(data: NDArray[Any]) -> QualityCheck:
    expected = f"0 또는 {FIRST_YEAR}–{LAST_YEAR}"
    values, counts = np.unique(data[(data != 0) & ~_settled(data)], return_counts=True)
    total = int(counts.sum())
    if total == 0:
        return make_check(
            "values",
            "pass",
            0,
            expected,
            f"화소 값이 모두 0 또는 {FIRST_YEAR}–{LAST_YEAR}입니다.",
        )
    return make_check(
        "values",
        "fail",
        total,
        expected,
        f"0과 {FIRST_YEAR}–{LAST_YEAR}가 아닌 값의 화소가 {total:,}개 있습니다.",
        [
            f"{value} ×{count}"
            for value, count in zip(values.tolist(), counts.tolist(), strict=True)
        ],
    )


def _check_overlap(conflicts: int) -> QualityCheck:
    expected = "겹치는 화소의 값이 같음"
    if conflicts == 0:
        return make_check(
            "overlap", "pass", 0, expected, "타일이 겹치는 화소의 값이 모두 같습니다."
        )
    return make_check(
        "overlap",
        "warn",
        conflicts,
        expected,
        f"타일이 겹치는 화소 {conflicts:,}개의 값이 다릅니다. 먼저 적은 타일의 값을 썼습니다.",
    )


def _check_built_up_inside(
    data: NDArray[Any], transform: Affine, boundary: BaseGeometry
) -> QualityCheck:
    """`boundary`(경위도) 안에 화소 중심이 있는 시가지 화소의 수."""
    inside = rasterio.features.geometry_mask(
        [boundary], out_shape=data.shape, transform=transform, invert=True
    )
    count = int((inside & _settled(data)).sum())
    city = region.current().names.ko
    message = (
        f"{city} 경계 안에 시가지 화소가 {count:,}개 있습니다."
        if count
        else f"{city} 경계 안에 시가지 화소가 없습니다."
    )
    return make_check("built_up_inside", "pass" if count else "fail", count, "1개 이상", message)


def run_settlement_checks(
    data: NDArray[Any],
    covered: NDArray[np.bool_],
    transform: Affine,
    *,
    requested: Bounds,
    conflicts: int,
    boundary: BaseGeometry,
) -> list[QualityCheck]:
    """`conflicts`는 타일이 겹치는 곳에서 값이 달랐던 화소 수, `boundary`는 경위도 시 경계다."""
    return [
        _check_values(data),
        _check_coverage(covered, transform, requested),
        _check_overlap(conflicts),
        _check_built_up_inside(data, transform, boundary),
    ]
