"""좌표 변환, 도엽 안의 위치·나누기, 위치 확인. 도엽의 값은 실제 값을 쓰되 그림은 쓰지 않는다."""

import math
from dataclasses import replace

import numpy as np
import pytest

from chigis.histmap.checks import (
    PositionMismatchError,
    checkpoint_offsets,
    drawn_percent,
    position_check,
)
from chigis.histmap.georef import (
    NOT_DRAWN,
    locate,
    lonlat_to_mercator,
    mercator_to_lonlat,
    pixel_to_tokyo,
    pixel_to_uv,
    tokyo_to_wgs84,
    uv_to_pixel,
    wgs84_to_tokyo,
)
from chigis.histmap.sheets import ATLAS, SHEETS, Sheet
from tests.histmap.support import EAST, EAST_SHEET, MIDDLE, SOUTH, WEST_SHEET

BY_ID = {sheet.sheet_id: sheet for sheet in SHEETS}
GYEONGJU, MORYANG, JOYANG, YEONIL = SHEETS


def corner_in_wgs84(sheet: Sheet, corner: tuple[float, float]) -> tuple[float, float]:
    lon, lat = tokyo_to_wgs84(*pixel_to_tokyo(sheet, np.array([corner[0]]), np.array([corner[1]])))
    return round(float(lon[0]), 6), round(float(lat[0]), 6)


def one(lon: float, lat: float) -> tuple[str | None, float, float]:
    found = locate(SHEETS, np.array([lon]), np.array([lat]))
    number = int(found.sheet[0])
    name = None if number == NOT_DRAWN else SHEETS[number].sheet_id
    return name, float(found.x[0]), float(found.y[0])


def tokyo_at(sheet: Sheet, x: float, y: float) -> tuple[float, float]:
    """원본 화소의 도쿄 측지계 경위도."""
    lon, lat = pixel_to_tokyo(sheet, np.array([x]), np.array([y]))
    return float(lon[0]), float(lat[0])


def test_the_corners_land_where_the_brief_says() -> None:
    assert corner_in_wgs84(GYEONGJU, GYEONGJU.top_left) == (129.000624, 36.003005)
    assert corner_in_wgs84(GYEONGJU, GYEONGJU.bottom_right) == (129.250605, 35.836363)
    assert corner_in_wgs84(JOYANG, JOYANG.bottom_right) == (129.500587, 35.669721)


def test_tokyo_and_wgs84_undo_each_other() -> None:
    lon, lat = np.array([129.0, 129.5]), np.array([35.67, 36.0])

    back_lon, back_lat = wgs84_to_tokyo(*tokyo_to_wgs84(lon, lat))

    assert np.allclose(back_lon, lon, atol=1e-9)
    assert np.allclose(back_lat, lat, atol=1e-9)


def test_mercator_matches_the_web_map_formula_and_undoes_itself() -> None:
    lon, lat = np.array([180.0, 129.2]), np.array([0.0, 35.84])

    x, y = lonlat_to_mercator(lon, lat)

    assert x[0] == pytest.approx(20037508.342789244)
    assert y[1] == pytest.approx(
        6378137 * math.log(math.tan(math.pi / 4 + math.radians(35.84) / 2))
    )
    back_lon, back_lat = mercator_to_lonlat(x, y)
    assert np.allclose(back_lon, lon)
    assert np.allclose(back_lat, lat)


@pytest.mark.parametrize("sheet", SHEETS, ids=[s.name_ko for s in SHEETS])
def test_pixel_to_uv_is_the_inverse_of_the_four_corner_interpolation(sheet: Sheet) -> None:
    u = np.array([0.0, 1.0, 0.0, 1.0, 0.37, 1.05])
    v = np.array([0.0, 0.0, 1.0, 1.0, 0.81, 0.5])

    back_u, back_v = pixel_to_uv(sheet, *uv_to_pixel(sheet, u, v))

    assert np.allclose(back_u, u, atol=1e-9)
    assert np.allclose(back_v, v, atol=1e-9)


def test_a_point_belongs_to_exactly_one_sheet_at_the_joins() -> None:
    middle, north, center = GYEONGJU.east, GYEONGJU.north, GYEONGJU.south
    step = 1e-7

    assert one(middle - step, center + step)[0] == GYEONGJU.sheet_id
    assert one(middle + step, center + step)[0] == YEONIL.sheet_id
    assert one(middle - step, center - step)[0] == MORYANG.sheet_id
    assert one(middle + step, center - step)[0] == JOYANG.sheet_id
    # 경계선 위의 점은 서·남쪽 선을 가진 도엽의 것이다.
    assert one(middle, center)[0] == YEONIL.sheet_id
    assert one(GYEONGJU.west, center)[0] == GYEONGJU.sheet_id
    assert one(GYEONGJU.west - step, center + step)[0] is None
    assert one(middle, north)[0] is None


def test_pixels_stay_inside_the_neatline_by_the_inset() -> None:
    sheet = GYEONGJU
    name, x, y = one(sheet.west, sheet.north - 1e-9)

    assert name == sheet.sheet_id
    assert x == pytest.approx(sheet.top_left[0] + sheet.inset.left, abs=0.5)
    assert y == pytest.approx(sheet.top_left[1] + sheet.inset.top, abs=0.5)
    name, x, y = one(sheet.east - 1e-9, sheet.south)
    assert x == pytest.approx(sheet.bottom_right[0] - sheet.inset.right, abs=0.5)
    assert y == pytest.approx(sheet.bottom_right[1] - sheet.inset.bottom, abs=0.5)


@pytest.mark.parametrize("edge", ["south", "north", "west", "east"])
def test_near_an_edge_every_step_reads_a_new_source_position(edge: str) -> None:
    """도곽선에 다가가도 원본의 같은 줄을 되풀이하지 않는다(띠 모양 얼룩이 생기지 않는다)."""
    sheet = GYEONGJU
    across = edge in ("west", "east")
    height = sheet.bottom_left[1] - sheet.top_left[1]
    length = sheet.top_right[0] - sheet.top_left[0] if across else height
    # 도곽선에서 150px 안까지 1px 간격으로 다가간다.
    from_edge = np.arange(150, -1, -1) / length
    middle = np.full(from_edge.size, 0.5)
    v = {"south": 1 - from_edge, "north": from_edge}.get(edge, middle)
    u = {"east": 1 - from_edge, "west": from_edge}.get(edge, middle)
    lon = sheet.west + np.clip(u, 0, 1 - 1e-9) * (sheet.east - sheet.west)
    lat = sheet.north - np.clip(v, 1e-9, 1) * (sheet.north - sheet.south)

    found = locate(SHEETS, lon, lat)

    moved = np.abs(np.diff(found.x if across else found.y))
    assert set(found.sheet) == {0}
    assert moved.min() > 0.85
    assert moved.max() < 1.05
    side = {"south": "bottom", "north": "top", "west": "left", "east": "right"}[edge]
    inset = getattr(sheet.inset, side)
    nominal_x, nominal_y = uv_to_pixel(sheet, u, v)
    offset = np.abs(found.x - nominal_x) if across else np.abs(found.y - nominal_y)
    assert offset[-1] == pytest.approx(inset, abs=0.2)  # 도곽선에서는 여백만큼 안
    assert offset[0] == pytest.approx(0, abs=0.05)  # 100px보다 안쪽은 그대로


def test_only_the_coast_sheet_continues_east_and_only_where_it_is_drawn() -> None:
    def beyond(sheet: Sheet, pixels_east: float, y: float) -> str | None:
        neatline = sheet.top_right[0] + (sheet.bottom_right[0] - sheet.top_right[0]) * (
            (y - sheet.top_right[1]) / (sheet.bottom_right[1] - sheet.top_right[1])
        )
        return one(*tokyo_at(sheet, neatline + pixels_east, y))[0]

    assert JOYANG.extension is not None
    assert [s.name_ko for s in SHEETS if s.extension] == ["조양"]
    assert beyond(YEONIL, 3.0, 3000.0) is None
    assert beyond(JOYANG, 470.0, 1500.0) == JOYANG.sheet_id
    assert beyond(JOYANG, 490.0, 1500.0) is None
    # y 1955–2365 줄은 여백의 테두리선(x≈8625) 앞 8620까지만 쓴다.
    assert one(*tokyo_at(JOYANG, 8615.0, 2100.0))[0] == JOYANG.sheet_id
    assert one(*tokyo_at(JOYANG, 8625.0, 2100.0))[0] is None
    # 그 아래에는 도곽선이 다시 있다.
    assert beyond(JOYANG, 3.0, 2400.0) is None
    # 연장하는 줄에서는 도곽선 자리를 들여 놓지 않고 그대로 읽는다.
    name, x, _ = one(*tokyo_at(JOYANG, 8530.0, 1500.0))
    assert name == JOYANG.sheet_id
    assert x == pytest.approx(8530.0, abs=0.5)


def test_the_checkpoints_differ_by_32m_median_and_68m_at_most() -> None:
    east, north = checkpoint_offsets(ATLAS)
    check = position_check(ATLAS)

    assert (check.points, check.median_m, check.max_m) == (11, 32, 68)
    assert float(np.hypot(east, north).max()) == pytest.approx(68.2, abs=0.5)
    assert (round(float(east.mean())), round(float(north.mean()))) == (-7, -9)


def test_a_different_position_result_is_an_error() -> None:
    moved = replace(ATLAS, expected_median_m=20.0)

    with pytest.raises(PositionMismatchError, match=r"중앙값 31\.6m"):
        position_check(moved)


def test_the_drawn_percentage_counts_points_that_get_a_picture() -> None:
    sheets = (WEST_SHEET, EAST_SHEET)
    lon = np.array([MIDDLE - 0.005, MIDDLE + 0.005, EAST + 0.005])
    lat = np.full(3, SOUTH + 0.005)

    percent = drawn_percent(sheets, *tokyo_to_wgs84(lon, lat))

    assert percent == 66.7
