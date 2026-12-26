"""창 맞추기: 가짜 지형의 등고선 그림에서 정한 이동량을 되찾고, 버리는 기준이 맞는지."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from chigis.georef import match
from chigis.georef.field import dem_field, map_field, read_dem
from chigis.georef.settings import SETTINGS
from chigis.histmap.render import Gray
from tests.georef.support import contour_image, make_sheet, write_dem

# 도곽 1,300화소면 창(줄인 화소 192)이 하나 들어간다.
SHEET = make_sheet("aa000aa0001", 1300, 1300)


@pytest.fixture(scope="module")
def dem(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("dem") / "dem.tif"
    write_dem(path, (SHEET,))
    return path


def matched(image: Gray, dem: Path) -> list[match.Window]:
    old = map_field(image, SETTINGS)
    new = dem_field(read_dem(dem, SETTINGS), SHEET, old.shape, SETTINGS)
    return match.match_windows(SHEET, old, new, SETTINGS)


@pytest.mark.parametrize("shift", [(0.0, 0.0), (10.0, -6.0)])
def test_a_known_shift_of_the_contours_is_found(shift: tuple[float, float], dem: Path) -> None:
    [window] = matched(contour_image(SHEET, shift), dem)

    assert (window.dx, window.dy) == pytest.approx(shift, abs=0.5)
    assert match.rejection_reasons([window], SETTINGS) == [None]
    # 창의 가운데: 줄인 화소 192칸(원본 768)의 한가운데.
    assert window.x % 1 == 0.5
    assert (window.row, window.col) == (1, 1)


def test_a_drawing_without_lines_is_weak(dem: Path) -> None:
    blank = np.full_like(contour_image(SHEET), 215)

    [window] = matched(blank, dem)

    assert (window.dx, window.dy, window.contrast) == (0.0, 0.0, 0.0)
    assert match.rejection_reasons([window], SETTINGS) == ["weak"]


def test_windows_stay_inside_the_neatline() -> None:
    settings = SETTINGS
    origins = match.window_origins(make_sheet("aa000aa0002", 2500, 2200), settings)
    half, reach = settings.window // 2, settings.search
    for _, _, x0, y0 in origins:
        assert x0 - reach >= 100 / settings.scale
        assert x0 + 2 * half + reach <= 2600 / settings.scale
        assert y0 - reach >= 100 / settings.scale
        assert y0 + 2 * half + reach <= 2300 / settings.scale
    # 차례는 (행, 열)이고 1부터다.
    assert [origin[:2] for origin in origins] == sorted(origin[:2] for origin in origins)
    assert origins[0][:2] == (1, 1)


def window(dx: float, dy: float, *, contrast: float = 12.0, second: float = 0.2) -> match.Window:
    return match.Window(1, 1, 0.5, 0.5, dx, dy, 0.6, second, contrast)


def test_one_shift_far_from_the_others_is_an_outlier() -> None:
    windows = [window(4.0 + n % 3, -2.0 + n % 2) for n in range(12)] + [window(60.0, -2.0)]

    reasons = match.rejection_reasons(windows, SETTINGS)

    assert reasons[-1] == "outlier"
    assert reasons[:-1] == [None] * 12


def test_the_reasons_are_given_in_order() -> None:
    windows = [
        window(0.0, 0.0, contrast=5.0, second=0.6),  # 둘 다 해당하면 weak
        window(0.0, 0.0, second=0.5),  # 0.6 / 0.5 = 1.2
        window(0.0, 0.0, second=0.49),
        window(0.0, 0.0, second=-0.1),
        window(0.0, 0.0),
        window(0.0, 0.0),
    ]

    assert match.rejection_reasons(windows, SETTINGS) == [
        "weak",
        "ambiguous",
        None,
        None,
        None,
        None,
    ]


def test_the_outlier_limit_uses_the_spread_and_the_half_pixel_floor() -> None:
    # 흩어짐이 0이면 (0 × 1.48 + 0.5) × 4 = 2화소까지는 남긴다.
    windows = [window(0.0, 0.0)] * 8 + [window(2.0, 0.0), window(0.0, -2.1)]

    assert match.rejection_reasons(windows, SETTINGS)[-2:] == [None, "outlier"]


def test_a_surface_of_a_known_offset_is_found_between_pixels() -> None:
    settings = replace(SETTINGS, search=6)
    score = np.zeros((13, 13))
    for dy in range(13):
        for dx in range(13):
            score[dy, dx] = 1.0 - 0.01 * ((dx - 6 - 1.3) ** 2 + (dy - 6 + 2.6) ** 2)

    peak = match.find_peak(score, settings.search, 2)

    assert (peak.dx, peak.dy) == pytest.approx((1.3, -2.6), abs=1e-6)
