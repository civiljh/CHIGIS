import math

import numpy as np
import pytest
from numpy.typing import NDArray
from scipy.ndimage import generic_filter

from chigis.geo.terrain import (
    disk_footprint,
    disk_min_mean,
    disk_runs,
    horn_slope_deg,
    relief_tpi,
)

PIXEL = 25.0


def tilted_plane(rows: int, cols: int, grade_e: float, grade_n: float) -> NDArray[np.float64]:
    """z = 100 + grade_e·동쪽 거리 + grade_n·북쪽 거리. 행 번호는 남쪽으로 늘어난다."""
    east = np.arange(cols) * PIXEL
    north = -np.arange(rows) * PIXEL
    return 100.0 + grade_e * east[None, :] + grade_n * north[:, None]


# --- 경사 (Horn) ---


@pytest.mark.parametrize(
    ("grade_e", "grade_n"), [(0.5, 0.0), (0.0, 0.5), (-0.5, 0.0), (0.3, 0.4), (-0.2, 0.1)]
)
def test_slope_of_a_tilted_plane_is_exact(grade_e: float, grade_n: float) -> None:
    plane = tilted_plane(20, 30, grade_e, grade_n)

    slope = horn_slope_deg(plane, PIXEL)

    expected = math.degrees(math.atan(math.hypot(grade_e, grade_n)))
    assert np.allclose(slope[1:-1, 1:-1], expected, atol=1e-9)


def test_slope_of_flat_ground_is_zero() -> None:
    slope = horn_slope_deg(np.full((10, 12), 55.0), PIXEL)

    assert np.all(slope[1:-1, 1:-1] == 0.0)


def test_slope_border_is_nan_not_zero() -> None:
    slope = horn_slope_deg(tilted_plane(8, 9, 0.5, 0.0), PIXEL)

    border = np.ones(slope.shape, dtype=bool)
    border[1:-1, 1:-1] = False
    assert np.isnan(slope[border]).all()


def test_slope_matches_a_hand_computed_horn_value() -> None:
    # z = [[1,2,3],[4,5,6],[7,8,9]], 화소 1m. Horn: dz/dx = 1, dz/dy = 3 → atan(√10)
    z = np.arange(1.0, 10.0).reshape(3, 3)

    slope = horn_slope_deg(z, 1.0)

    assert slope[1, 1] == pytest.approx(math.degrees(math.atan(math.sqrt(10.0))), abs=1e-12)
    assert slope[1, 1] == pytest.approx(72.4516, abs=1e-4)


def test_slope_of_a_too_small_array_is_all_nan() -> None:
    assert np.isnan(horn_slope_deg(np.ones((2, 5)), PIXEL)).all()


def test_slope_does_not_modify_its_input() -> None:
    z = tilted_plane(6, 6, 0.2, 0.1).astype(np.float32)
    before = z.copy()

    horn_slope_deg(z, PIXEL)

    assert np.array_equal(z, before)


# --- 원 안에 들어오는 화소 ---


def brute_force_disk(radius_px: int) -> set[tuple[int, int]]:
    return {
        (dy, dx)
        for dy in range(-radius_px - 2, radius_px + 3)
        for dx in range(-radius_px - 2, radius_px + 3)
        if dx * dx + dy * dy <= radius_px * radius_px
    }


def test_disk_footprint_for_500m_at_25m_is_the_closed_circle() -> None:
    footprint = disk_footprint(500, 25)

    assert footprint.shape == (41, 41)
    found = {(dy - 20, dx - 20) for dy, dx in zip(*np.nonzero(footprint), strict=True)}
    assert found == brute_force_disk(20)
    assert footprint.sum() == len(brute_force_disk(20))


@pytest.mark.parametrize(
    ("dy", "dx", "inside"),
    [
        (0, 20, True),  # 정확히 500m
        (20, 0, True),
        (12, 16, True),  # 12²+16²=400: 원 둘레 위(≤ 이므로 포함)
        (16, 12, True),
        (14, 14, True),  # 392
        (1, 20, False),  # 401
        (15, 14, False),  # 421
        (15, 15, False),  # 450
    ],
)
def test_disk_footprint_boundary_pixels(dy: int, dx: int, inside: bool) -> None:
    footprint = disk_footprint(500, 25)

    assert bool(footprint[20 + dy, 20 + dx]) is inside
    assert bool(footprint[20 - dy, 20 - dx]) is inside


def test_disk_footprint_is_symmetric() -> None:
    footprint = disk_footprint(500, 25)

    assert np.array_equal(footprint, footprint[::-1, :])
    assert np.array_equal(footprint, footprint[:, ::-1])
    assert np.array_equal(footprint, footprint.T)


def test_disk_runs_describe_the_same_pixels_as_the_footprint() -> None:
    runs = disk_runs(500, 25)

    assert len(runs) == 41
    assert runs[0] == (-20, 0)
    assert runs[20] == (0, 20)
    assert sum(2 * half + 1 for _, half in runs) == int(disk_footprint(500, 25).sum())


@pytest.mark.parametrize(("radius", "pixel"), [(0, 25), (-5, 25), (500, 0)])
def test_disk_runs_reject_non_positive_sizes(radius: float, pixel: float) -> None:
    with pytest.raises(ValueError, match="0보다"):
        disk_runs(radius, pixel)


# --- 평지·계단·경사면의 주변 고도 차이 ---


def test_flat_ground_has_zero_relief_and_tpi() -> None:
    z = np.full((60, 70), 123.4)

    relief, tpi = relief_tpi(z, 100, PIXEL)

    assert np.allclose(relief[4:-4, 4:-4], 0.0, atol=1e-9)
    assert np.allclose(tpi[4:-4, 4:-4], 0.0, atol=1e-9)


def test_tpi_of_a_plane_is_zero_and_relief_is_the_disk_extent() -> None:
    z = tilted_plane(60, 70, 0.2, 0.1)

    relief, tpi = relief_tpi(z, 100, PIXEL)

    # 반경 4화소 안에서 가장 낮은 점까지의 높이 차. 정수 오프셋을 모두 따져 구한다.
    reach = disk_runs(100, PIXEL)
    best = max(PIXEL * (0.2 * dx + 0.1 * dy) for dy, half in reach for dx in range(-half, half + 1))
    assert np.allclose(tpi[4:-4, 4:-4], 0.0, atol=1e-9)
    assert np.allclose(relief[4:-4, 4:-4], best, atol=1e-9)


def test_staircase_relief_only_near_the_step() -> None:
    # 왼쪽 50열은 10m, 오른쪽은 20m. 반경 100m(4화소).
    z = np.full((40, 100), 10.0)
    z[:, 50:] = 20.0

    relief, tpi = relief_tpi(z, 100, PIXEL)

    row = 20
    # 높은 쪽에서 원이 낮은 쪽(열 49 이하)에 닿으려면 열 53 이하여야 한다.
    for col in range(50, 54):
        assert relief[row, col] == pytest.approx(10.0), col
    for col in range(54, 90):
        assert relief[row, col] == pytest.approx(0.0), col
    # 낮은 쪽은 원 안 최저 표고가 자기 자신이므로 항상 0이다.
    assert np.allclose(relief[row, 4:50], 0.0)
    # 높은 쪽 TPI는 양수, 낮은 쪽 TPI는 음수다. 계단에서 멀면 0이다.
    assert tpi[row, 50] > 0 > tpi[row, 49]
    assert tpi[row, 70] == pytest.approx(0.0)
    assert tpi[row, 20] == pytest.approx(0.0)


def test_relief_and_tpi_at_a_step_match_a_hand_count() -> None:
    z = np.full((40, 100), 10.0)
    z[:, 50:] = 20.0
    fp = disk_footprint(100, PIXEL)
    dx_offsets = np.nonzero(fp)[1] - 4

    relief, tpi = relief_tpi(z, 100, PIXEL)

    # 열 50 화소: 원 안 화소 중 열 < 50(오프셋 < 0)은 10m, 나머지는 20m.
    low_count = int((dx_offsets < 0).sum())
    mean = (10.0 * low_count + 20.0 * (fp.sum() - low_count)) / fp.sum()
    assert tpi[20, 50] == pytest.approx(20.0 - mean)
    assert relief[20, 50] == pytest.approx(10.0)


def test_relief_and_tpi_border_is_nan() -> None:
    relief, tpi = relief_tpi(np.zeros((30, 30)), 100, PIXEL)

    for grid in (relief, tpi):
        assert np.isnan(grid[:4, :]).all()
        assert np.isnan(grid[-4:, :]).all()
        assert np.isnan(grid[:, :4]).all()
        assert np.isnan(grid[:, -4:]).all()
        assert np.isfinite(grid[4:-4, 4:-4]).all()


def test_array_smaller_than_the_disk_gives_all_nan() -> None:
    relief, tpi = relief_tpi(np.zeros((8, 8)), 100, PIXEL)

    assert np.isnan(relief).all()
    assert np.isnan(tpi).all()


def test_window_results_match_scipy_generic_filters() -> None:
    rng = np.random.default_rng(7)
    z = rng.uniform(0.0, 300.0, (37, 45))
    radius_px = 3
    footprint = disk_footprint(radius_px * PIXEL, PIXEL)

    lowest, mean = disk_min_mean(z, radius_px * PIXEL, PIXEL)

    expected_min = generic_filter(z, np.min, footprint=footprint, mode="constant", cval=np.nan)
    expected_mean = generic_filter(z, np.mean, footprint=footprint, mode="constant", cval=np.nan)
    inner = (slice(radius_px, -radius_px), slice(radius_px, -radius_px))
    assert np.allclose(lowest[inner], expected_min[inner], atol=1e-9)
    assert np.allclose(mean[inner], expected_mean[inner], atol=1e-9)


def test_float32_input_gives_the_same_result_as_float64() -> None:
    rng = np.random.default_rng(11)
    z32 = rng.uniform(0.0, 300.0, (30, 30)).astype(np.float32)

    low32, mean32 = disk_min_mean(z32, 75, PIXEL)
    low64, mean64 = disk_min_mean(z32.astype(np.float64), 75, PIXEL)

    assert np.array_equal(low32, low64, equal_nan=True)
    assert np.array_equal(mean32, mean64, equal_nan=True)


def test_missing_pixels_only_spoil_the_windows_that_touch_them() -> None:
    rng = np.random.default_rng(3)
    z = rng.uniform(0.0, 300.0, (40, 40))
    clean_low, clean_mean = disk_min_mean(z, 75, PIXEL)
    holed = z.copy()
    holed[20, 20] = np.nan

    low, mean = disk_min_mean(holed, 75, PIXEL)

    footprint = disk_footprint(75, PIXEL)
    touched = np.zeros(z.shape, dtype=bool)
    for dy, dx in zip(*np.nonzero(footprint), strict=True):
        touched[20 - (dy - 3), 20 - (dx - 3)] = True
    assert np.isnan(low[touched]).all()
    assert np.isnan(mean[touched]).all()
    valid = ~touched & ~np.isnan(clean_low)
    assert np.array_equal(low[valid], clean_low[valid])
    assert np.allclose(mean[valid], clean_mean[valid], atol=1e-9)


def test_infinite_pixels_are_treated_as_missing() -> None:
    z = np.zeros((30, 30))
    z[15, 15] = np.inf

    low, mean = disk_min_mean(z, 75, PIXEL)

    assert np.isnan(low[15, 15])
    assert np.isnan(mean[15, 15])
    assert low[8, 8] == 0.0


def test_a_missing_column_block_does_not_spoil_distant_windows() -> None:
    # 배열 오른쪽 가장자리가 비어 있는 상황(원본 래스터가 덮지 못한 가장자리)을 흉내 낸다.
    rng = np.random.default_rng(5)
    z = rng.uniform(0.0, 300.0, (40, 60))
    holed = z.copy()
    holed[:, 50:] = np.nan
    clean_low, clean_mean = disk_min_mean(z[:, :50], 75, PIXEL)

    low, mean = disk_min_mean(holed, 75, PIXEL)

    # 비어 있는 열에서 반경(3화소) 넘게 떨어진 자리는 그대로여야 한다.
    safe = (slice(3, -3), slice(3, 50 - 3))
    assert np.array_equal(low[safe], clean_low[safe])
    assert np.allclose(mean[safe], clean_mean[safe], atol=1e-9)
    assert np.isnan(low[:, 47:]).all()
