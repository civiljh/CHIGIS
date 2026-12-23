import numpy as np
import pytest
from shapely.geometry import Polygon, box

from chigis.geo.crs import lonlat_to_analysis
from chigis.geo.errors import CoordinateError, GridError
from chigis.geo.grid import GridCell, GridExtent, GridSpec, cells_with_center_in, parse_cell_id

SPEC = GridSpec(100)
CHEOMSEONGDAE_ID = "100m_E1155200_N1761100"
BULGUKSA_ID = "100m_E1165500_N1756400"


def test_cell_id_uses_the_lower_left_corner() -> None:
    assert SPEC.cell_id(1_155_200, 1_761_100) == CHEOMSEONGDAE_ID


def test_cell_id_round_trip() -> None:
    cell = SPEC.parse(CHEOMSEONGDAE_ID)

    assert cell == GridCell(100, 1_155_200, 1_761_100)
    assert cell.cell_id == CHEOMSEONGDAE_ID
    assert SPEC.cell_id(cell.easting, cell.northing) == CHEOMSEONGDAE_ID
    assert cell.center == (1_155_250.0, 1_761_150.0)
    assert cell.bounds == (1_155_200, 1_761_100, 1_155_300, 1_761_200)


def test_parse_cell_id_reads_the_cell_size_from_the_id() -> None:
    assert parse_cell_id("50m_E1155250_N1761150") == GridCell(50, 1_155_250, 1_761_150)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "100m_E1155200",
        "100m_E1155200_N1761100x",
        " 100m_E1155200_N1761100",
        "100m_e1155200_n1761100",
        "100_E1155200_N1761100",
        "0m_E0_N0",
        "100m_E1155250_N1761100",  # 100m 배수가 아님
        "100m_E1155200_N1761150",
        "100m_E01155200_N1761100",  # 앞에 0을 붙인 형식
        "100m_E-100_N1761100",
        "100m_E１１５５２００_N1761100",  # 전각 숫자
        "100m_E1155200_N1761100\n",
    ],
)
def test_malformed_cell_ids_are_rejected(text: str) -> None:
    with pytest.raises(GridError):
        parse_cell_id(text)


def test_parse_with_a_spec_requires_the_same_cell_size() -> None:
    with pytest.raises(GridError, match="격자 크기가 다릅니다"):
        SPEC.parse("50m_E1155250_N1761150")


def test_parse_rejects_non_strings() -> None:
    with pytest.raises(GridError):
        parse_cell_id(None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("easting", "northing"),
    [(1_155_250, 1_761_100), (1_155_200, 1_761_150), (-100, 1_761_100), (1_155_200, -100)],
)
def test_cell_id_rejects_corners_off_the_grid(easting: int, northing: int) -> None:
    with pytest.raises(GridError):
        SPEC.cell_id(easting, northing)


@pytest.mark.parametrize("value", [1_155_200.0, True, "1155200"])
def test_cell_id_rejects_non_integer_coordinates(value: object) -> None:
    with pytest.raises(GridError, match="정수"):
        SPEC.cell_id(value, 1_761_100)  # type: ignore[arg-type]


@pytest.mark.parametrize("size", [0, -100, 100.5, True])
def test_grid_spec_rejects_invalid_cell_size(size: object) -> None:
    with pytest.raises(GridError):
        GridSpec(size)  # type: ignore[arg-type]


def test_cell_id_accepts_numpy_integers() -> None:
    assert SPEC.cell_id(np.int32(1_155_200), np.int64(1_761_100)) == CHEOMSEONGDAE_ID


# 격자 경계 위의 좌표: 왼쪽·아래 경계는 그 격자에, 오른쪽·위 경계는 다음 격자에 속한다.
@pytest.mark.parametrize(
    ("easting", "northing", "expected"),
    [
        (1_155_200.0, 1_761_100.0, "100m_E1155200_N1761100"),  # 왼쪽 아래 모서리
        (1_155_200.0, 1_761_199.999999, "100m_E1155200_N1761100"),  # 왼쪽 경계
        (1_155_299.999999, 1_761_100.0, "100m_E1155200_N1761100"),  # 아래 경계
        (1_155_299.999999, 1_761_199.999999, "100m_E1155200_N1761100"),  # 오른쪽 위 안쪽
        (1_155_300.0, 1_761_100.0, "100m_E1155300_N1761100"),  # 오른쪽 경계는 다음 격자
        (1_155_200.0, 1_761_200.0, "100m_E1155200_N1761200"),  # 위 경계는 다음 격자
        (1_155_300.0, 1_761_200.0, "100m_E1155300_N1761200"),
        (1_155_250.5, 1_761_150.5, "100m_E1155200_N1761100"),
    ],
)
def test_locate_boundary_points(easting: float, northing: float, expected: str) -> None:
    assert SPEC.locate(easting, northing).cell_id == expected


def test_locate_just_below_a_boundary_stays_in_the_lower_cell() -> None:
    just_below = float(np.nextafter(1_155_300.0, 0.0))

    assert SPEC.locate(just_below, 1_761_150.0).easting == 1_155_200


@pytest.mark.parametrize(
    ("lonlat", "expected"),
    [((129.21903, 35.83470), CHEOMSEONGDAE_ID), ((129.33200, 35.79010), BULGUKSA_ID)],
)
def test_locate_known_landmarks(lonlat: tuple[float, float], expected: str) -> None:
    assert SPEC.locate_lonlat(*lonlat).cell_id == expected


def test_locate_lonlat_rejects_swapped_coordinates() -> None:
    with pytest.raises(CoordinateError):
        SPEC.locate_lonlat(35.83470, 129.21903)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_locate_rejects_non_finite_coordinates(bad: float) -> None:
    with pytest.raises(CoordinateError):
        SPEC.locate(bad, 1_761_100.0)


def test_locate_rejects_negative_coordinates() -> None:
    with pytest.raises(GridError):
        SPEC.locate(-1.0, 1_761_100.0)


def test_locate_agrees_with_lonlat_conversion() -> None:
    easting, northing = lonlat_to_analysis(129.21903, 35.83470)

    assert SPEC.locate(easting, northing) == SPEC.locate_lonlat(129.21903, 35.83470)


def test_corners_and_cell_ids_for_arrays() -> None:
    values = np.array([1_155_200.0, 1_155_299.5, 1_155_300.0])

    corners = SPEC.corners(values)

    assert corners.tolist() == [1_155_200, 1_155_200, 1_155_300]
    assert SPEC.cell_ids(corners, np.full(3, 1_761_100, dtype=np.int64)) == [
        "100m_E1155200_N1761100",
        "100m_E1155200_N1761100",
        "100m_E1155300_N1761100",
    ]


def test_cell_ids_reject_off_grid_arrays() -> None:
    with pytest.raises(GridError, match="배수가 아닌"):
        SPEC.cell_ids(np.array([1_155_250]), np.array([1_761_100]))


def test_extent_covers_bounds_with_whole_cells() -> None:
    extent = GridExtent.covering(SPEC, (1_132_919.03, 1_739_303.8, 1_185_526.4, 1_788_392.9))

    assert (extent.easting_min, extent.northing_min) == (1_132_900, 1_739_300)
    assert (extent.easting_max, extent.northing_max) == (1_185_600, 1_788_400)
    assert (extent.ncols, extent.nrows) == (527, 491)


def test_extent_keeps_an_exact_multiple_without_adding_a_cell() -> None:
    extent = GridExtent.covering(SPEC, (1_000.0, 2_000.0, 1_300.0, 2_200.0))

    assert (extent.ncols, extent.nrows) == (3, 2)


def test_extent_expansion_and_pixel_shape() -> None:
    extent = GridExtent(SPEC, 1_000, 2_000, 3, 2)

    wide = extent.expanded(300)

    assert (wide.easting_min, wide.northing_min, wide.ncols, wide.nrows) == (700, 1_700, 9, 8)
    assert wide.pixel_shape(25) == (32, 36)
    with pytest.raises(GridError, match="배수"):
        extent.expanded(250)
    with pytest.raises(GridError, match="배수가 아닙니다"):
        extent.pixel_shape(30)


def test_extent_row_col_counts_rows_from_the_top() -> None:
    extent = GridExtent(SPEC, 1_000, 2_000, 3, 2)

    rows, cols = extent.row_col(np.array([1_000, 1_200, 1_000]), np.array([2_100, 2_100, 2_000]))

    assert rows.tolist() == [0, 0, 1]
    assert cols.tolist() == [0, 2, 0]
    with pytest.raises(GridError, match="범위 밖"):
        extent.row_col(np.array([1_300]), np.array([2_000]))


def test_cells_with_center_in_uses_the_cell_centre() -> None:
    # 동쪽 변이 x=150이다. 중심이 150인 격자(모서리 100)는 경계선 위라 포함하지 않는다.
    polygon = box(0, 0, 150, 100)

    cells = cells_with_center_in(polygon, SPEC)

    assert (cells.easting.tolist(), cells.northing.tolist()) == ([0], [0])


def test_cells_with_center_in_is_sorted_north_first_then_west_first() -> None:
    polygon = Polygon([(0, 0), (300, 0), (300, 300), (0, 300)])

    cells = cells_with_center_in(polygon, SPEC)

    assert len(cells) == 9
    pairs = list(zip(cells.northing.tolist(), cells.easting.tolist(), strict=True))
    assert pairs == sorted(pairs, key=lambda pair: (-pair[0], pair[1]))
    assert pairs[0] == (200, 0)
    assert pairs[-1] == (0, 200)


def test_cells_with_center_in_skips_notches() -> None:
    # ㄱ자: 북서쪽 모퉁이만 비어 있다.
    polygon = Polygon([(0, 0), (200, 0), (200, 200), (100, 200), (100, 300), (0, 300)])

    cells = cells_with_center_in(polygon, SPEC)

    assert set(zip(cells.easting.tolist(), cells.northing.tolist(), strict=True)) == {
        (0, 0),
        (100, 0),
        (0, 100),
        (100, 100),
        (0, 200),
    }
