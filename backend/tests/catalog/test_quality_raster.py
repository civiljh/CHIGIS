"""표고·토지피복의 품질 검사. 값은 작은 가짜 배열이다."""

from typing import Any

import numpy as np
import pytest
from rasterio.transform import Affine

from chigis.catalog.quality import QualityCheck
from chigis.catalog.quality_raster import run_dem_checks, run_landcover_checks

# 첨성대(129.21903, 35.83470)가 가운데 근처에 오는 작은 격자
STEP = 0.001
WEST, NORTH = 129.20, 35.85
HEIGHT, WIDTH = 30, 40
TRANSFORM = Affine(STEP, 0.0, WEST, 0.0, -STEP, NORTH)
BOUNDS = (WEST, NORTH - HEIGHT * STEP, WEST + WIDTH * STEP, NORTH)
REQUESTED = (129.205, 35.825, 129.235, 35.845)
CHEOMSEONGDAE_PIXEL = (15, 19)  # (행, 열): (35.85-35.8347)/0.001, (129.21903-129.2)/0.001


def elevation(value: float = 45.0) -> np.ndarray[Any, np.dtype[np.float32]]:
    return np.full((HEIGHT, WIDTH), value, dtype=np.float32)


def landcover(value: int = 50) -> np.ndarray[Any, np.dtype[np.uint8]]:
    return np.full((HEIGHT, WIDTH), value, dtype=np.uint8)


def dem_checks(
    data: np.ndarray[Any, Any] | None = None,
    *,
    covered: np.ndarray[Any, np.dtype[np.bool_]] | None = None,
    requested: tuple[float, float, float, float] = REQUESTED,
    required: tuple[float, float, float, float] = REQUESTED,
) -> dict[str, QualityCheck]:
    checks = run_dem_checks(
        elevation() if data is None else data,
        np.ones((HEIGHT, WIDTH), dtype=np.bool_) if covered is None else covered,
        TRANSFORM,
        requested=requested,
        required=required,
    )
    return {check.check_id: check for check in checks}


def landcover_checks(
    data: np.ndarray[Any, Any] | None = None,
    *,
    covered: np.ndarray[Any, np.dtype[np.bool_]] | None = None,
    requested: tuple[float, float, float, float] = REQUESTED,
) -> dict[str, QualityCheck]:
    checks = run_landcover_checks(
        landcover() if data is None else data,
        np.ones((HEIGHT, WIDTH), dtype=np.bool_) if covered is None else covered,
        TRANSFORM,
        requested=requested,
    )
    return {check.check_id: check for check in checks}


def test_a_good_elevation_model_passes_every_check() -> None:
    checks = dem_checks()

    assert list(checks) == [
        "coverage",
        "margin_3km",
        "empty_values",
        "value_range",
        "cheomseongdae",
    ]
    assert {check.status for check in checks.values()} == {"pass"}
    assert all(check.message for check in checks.values())
    assert checks["cheomseongdae"].value == 45.0
    assert checks["value_range"].value == {"min": 45.0, "max": 45.0}


def test_pixels_without_a_tile_fail_the_coverage_check() -> None:
    covered = np.ones((HEIGHT, WIDTH), dtype=np.bool_)
    covered[:, -3:] = False
    data = elevation()
    data[:, -3:] = np.nan

    checks = dem_checks(data, covered=covered)

    assert checks["coverage"].status == "fail"
    assert checks["coverage"].value == pytest.approx(1 - 3 / WIDTH)
    assert checks["empty_values"].status == "fail"
    assert checks["empty_values"].value == 3 * HEIGHT


@pytest.mark.parametrize(
    "requested",
    [
        (BOUNDS[0] - 0.001, REQUESTED[1], REQUESTED[2], REQUESTED[3]),
        (REQUESTED[0], BOUNDS[1] - 0.001, REQUESTED[2], REQUESTED[3]),
        (REQUESTED[0], REQUESTED[1], BOUNDS[2] + 0.001, REQUESTED[3]),
        (REQUESTED[0], REQUESTED[1], REQUESTED[2], BOUNDS[3] + 0.001),
    ],
)
def test_a_window_smaller_than_the_requested_range_fails(
    requested: tuple[float, float, float, float],
) -> None:
    assert dem_checks(requested=requested)["coverage"].status == "fail"
    assert landcover_checks(requested=requested)["coverage"].status == "fail"


def test_a_gap_inside_the_range_the_grid_needs_fails_the_margin_check() -> None:
    covered = np.ones((HEIGHT, WIDTH), dtype=np.bool_)
    covered[HEIGHT // 2, WIDTH // 2] = False

    checks = dem_checks(covered=covered)

    assert checks["margin_3km"].status == "fail"
    assert checks["margin_3km"].value == 1


def test_a_gap_outside_the_range_the_grid_needs_fails_only_the_coverage_check() -> None:
    covered = np.ones((HEIGHT, WIDTH), dtype=np.bool_)
    covered[:, -3:] = False

    checks = dem_checks(covered=covered)

    assert checks["coverage"].status == "fail"
    assert checks["margin_3km"].status == "pass"


def test_the_range_the_grid_needs_must_be_inside_the_window() -> None:
    needed = (REQUESTED[0], REQUESTED[1], BOUNDS[2] + 0.002, REQUESTED[3])

    check = dem_checks(required=needed)["margin_3km"]

    assert check.status == "fail"
    assert "3km" in check.message


@pytest.mark.parametrize(
    ("value", "status"), [(-50.0, "pass"), (-50.5, "fail"), (1_500.0, "pass"), (1_501.0, "fail")]
)
def test_elevations_must_be_plausible(value: float, status: str) -> None:
    data = elevation()
    data[0, 0] = value

    assert dem_checks(data)["value_range"].status == status


def test_an_empty_model_is_not_reported_as_passing() -> None:
    data = elevation(np.nan)

    checks = dem_checks(data)

    assert checks["value_range"].status == "warn"
    assert checks["cheomseongdae"].status == "fail"


@pytest.mark.parametrize(
    ("around", "status"), [(30.0, "pass"), (60.0, "pass"), (29.9, "fail"), (60.1, "fail")]
)
def test_the_ground_around_cheomseongdae_must_be_30_to_60_m(around: float, status: str) -> None:
    row, col = CHEOMSEONGDAE_PIXEL
    data = elevation()
    data[row - 1 : row + 2, col - 1 : col + 2] = around
    # 주변의 다른 화소는 판정에 쓰지 않는다.
    data[row - 3, col] = 900.0

    assert dem_checks(data)["cheomseongdae"].status == status


def test_a_window_that_misses_cheomseongdae_fails_that_check() -> None:
    checks = run_dem_checks(
        elevation(),
        np.ones((HEIGHT, WIDTH), dtype=np.bool_),
        Affine(STEP, 0.0, 129.5, 0.0, -STEP, 36.0),
        requested=(129.5, 35.98, 129.52, 35.99),
        required=(129.5, 35.98, 129.52, 35.99),
    )

    check = next(c for c in checks if c.check_id == "cheomseongdae")
    assert check.status == "fail"
    assert check.value is None


def test_good_land_cover_passes_and_records_the_nodata_share() -> None:
    data = landcover()
    data[0, :10] = 0

    checks = landcover_checks(data)

    assert list(checks) == ["coverage", "known_codes", "nodata_ratio"]
    assert {check.status for check in checks.values()} == {"pass"}
    assert checks["nodata_ratio"].value == pytest.approx(10 / (HEIGHT * WIDTH), abs=1e-6)


def test_codes_outside_the_worldcover_table_fail() -> None:
    data = landcover()
    data[0, :3] = 55
    data[1, :2] = 1

    check = landcover_checks(data)["known_codes"]

    assert check.status == "fail"
    assert check.items == ["코드 1: 2화소", "코드 55: 3화소"]


def test_all_the_worldcover_codes_are_accepted() -> None:
    codes = [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100]
    data = landcover()
    data[0, : len(codes)] = codes

    assert landcover_checks(data)["known_codes"].status == "pass"
