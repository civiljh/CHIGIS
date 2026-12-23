import math
from pathlib import Path

import numpy as np
import pytest

from chigis.geo.errors import InputDataError
from chigis.geo.grid import GridExtent, GridSpec
from chigis.geo.rasters import (
    block_count,
    block_mean,
    landcover_counts,
    read_elevation,
    read_landcover,
)
from tests.geo import synthetic as syn

SPEC = GridSpec(100)
CANDIDATES = GridExtent.covering(SPEC, syn.boundary_polygon().bounds)
WORK = CANDIDATES.expanded(3000)


# --- 격자 단위 집계 ---


def test_block_mean_averages_each_block() -> None:
    values = np.arange(16.0).reshape(4, 4)

    result = block_mean(values, 2)

    assert result.tolist() == [[2.5, 4.5], [10.5, 12.5]]


def test_block_mean_with_a_missing_pixel_is_missing_not_averaged() -> None:
    values = np.ones((4, 4))
    values[0, 0] = np.nan

    result = block_mean(values, 2)

    assert np.isnan(result[0, 0])
    assert result[0, 1] == result[1, 0] == result[1, 1] == 1.0


def test_block_functions_reject_shapes_that_are_not_multiples() -> None:
    with pytest.raises(ValueError, match="배수"):
        block_mean(np.ones((5, 4)), 2)
    with pytest.raises(ValueError, match="배수"):
        block_count(np.ones((4, 5), dtype=bool), 2)


def test_block_count_counts_true_pixels() -> None:
    mask = np.zeros((4, 4), dtype=bool)
    mask[0, :2] = True
    mask[3, 3] = True

    assert block_count(mask, 2).tolist() == [[2, 0], [0, 1]]


def test_landcover_counts_per_class_no_data_and_unknown_codes() -> None:
    codes = np.full((20, 20), 30, dtype=np.uint8)
    codes[:10, :10] = 10  # 첫 격자: 수목 100개
    codes[:10, 10:] = 40
    codes[:5, 10:] = 50  # 둘째 격자: 경작지 50, 시가지 50
    codes[10:, :10] = 80
    codes[10:12, :10] = 0  # 셋째 격자: 수면 80, 값 없음 20
    codes[10, 10] = 77  # 넷째 격자: 알 수 없는 코드 1, 나머지는 초지(30)

    counts = landcover_counts(codes, 10)

    assert counts.pixels_per_cell == 100
    assert counts.by_fraction["tree_fraction"].tolist() == [[100, 0], [0, 0]]
    assert counts.by_fraction["crop_fraction"].tolist() == [[0, 50], [0, 0]]
    assert counts.by_fraction["built_fraction"].tolist() == [[0, 50], [0, 0]]
    assert counts.by_fraction["water_fraction"].tolist() == [[0, 0], [80, 0]]
    assert counts.no_data.tolist() == [[0, 0], [20, 0]]
    assert counts.unknown_code.tolist() == [[0, 0], [0, 1]]


def test_exactly_half_water_is_counted_as_fifty() -> None:
    codes = np.full((10, 10), 10, dtype=np.uint8)
    codes[:5, :] = 80

    counts = landcover_counts(codes, 10)

    assert counts.by_fraction["water_fraction"][0, 0] == 50


# --- 표고 변환 ---


def test_elevation_resampled_to_the_work_grid_matches_the_plane(tmp_path: Path) -> None:
    path = tmp_path / "dem.tif"
    syn.write_dem(path)

    elevation = read_elevation(path, WORK)

    assert elevation.dtype == np.float32
    assert elevation.shape == WORK.pixel_shape(25)
    rows, cols = np.mgrid[0 : elevation.shape[0] : 37, 0 : elevation.shape[1] : 41]
    east = WORK.easting_min + (cols + 0.5) * 25
    north = WORK.northing_max - (rows + 0.5) * 25
    # GDAL은 좌표 변환을 근사하므로(허용 오차 0.125화소) 경사면에서 0.1m 안팎의 차이가 난다.
    # 반 화소만 어긋나도 2.5m 차이가 나므로 0.3m면 위치 어긋남을 충분히 잡는다.
    assert np.allclose(elevation[rows, cols], syn.plane(east, north), atol=0.3)


def test_uncovered_pixels_stay_missing_not_zero(tmp_path: Path) -> None:
    path = tmp_path / "dem.tif"
    syn.write_dem(path, syn.margin_extent(1000))

    elevation = read_elevation(path, WORK)

    assert np.isnan(elevation[0, 0])
    assert np.isnan(elevation[-1, -1])
    centre = (elevation.shape[0] // 2, elevation.shape[1] // 2)
    assert np.isfinite(elevation[centre])
    assert not (elevation == 0).any()


def test_sea_level_zeros_are_valid_values(tmp_path: Path) -> None:
    def flatten(data: np.ndarray) -> None:
        data[:, :] = 0.0

    path = tmp_path / "dem.tif"
    syn.write_dem(path, edit=flatten)

    elevation = read_elevation(path, WORK)

    assert np.isfinite(elevation).all()
    assert (elevation == 0).all()


def test_declared_nodata_is_not_blended_into_values(tmp_path: Path) -> None:
    def punch(data: np.ndarray) -> None:
        data[100:110, 100:110] = -32768.0

    path = tmp_path / "dem.tif"
    syn.write_dem(path, edit=punch, nodata=-32768.0)

    elevation = read_elevation(path, WORK)

    assert np.nanmin(elevation) > -500
    assert np.isnan(elevation).any()  # 구멍은 NaN으로 남는다


def test_undeclared_sentinel_values_stop_the_run(tmp_path: Path) -> None:
    def punch(data: np.ndarray) -> None:
        data[100:110, 100:110] = -9999.0

    path = tmp_path / "dem.tif"
    syn.write_dem(path, edit=punch)

    with pytest.raises(InputDataError, match="표고로 볼 수 없는 값"):
        read_elevation(path, WORK)


def test_dem_without_a_crs_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "dem.tif"
    syn.write_dem(path, crs=None)

    with pytest.raises(InputDataError, match="좌표계 정보가 없습니다"):
        read_elevation(path, WORK)


def test_dem_in_another_crs_is_rejected_not_reinterpreted(tmp_path: Path) -> None:
    path = tmp_path / "dem.tif"
    syn.write_dem(path, crs="EPSG:5179")

    with pytest.raises(InputDataError, match="기대와 다릅니다"):
        read_elevation(path, WORK)


def test_missing_dem_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(InputDataError, match="열 수 없습니다"):
        read_elevation(tmp_path / "none.tif", WORK)


# --- 토지피복 변환 ---


def test_landcover_patches_land_on_the_right_cells(tmp_path: Path) -> None:
    path = tmp_path / "landcover.tif"
    syn.write_landcover(path)

    codes = read_landcover(path, CANDIDATES)

    assert codes.dtype == np.uint8
    assert codes.shape == CANDIDATES.pixel_shape(10)
    counts = landcover_counts(codes, 10)
    rows, cols = CANDIDATES.row_col(np.array([syn.E0 + 200]), np.array([syn.N0 + 100]))
    assert counts.by_fraction["crop_fraction"][rows[0], cols[0]] == 100  # 경작지 조각 한가운데
    rows, cols = CANDIDATES.row_col(np.array([syn.E0 + 800]), np.array([syn.N0 + 800]))
    assert counts.by_fraction["built_fraction"][rows[0], cols[0]] == 100
    rows, cols = CANDIDATES.row_col(np.array([syn.E0 + 1500]), np.array([syn.N0 + 400]))
    assert counts.by_fraction["water_fraction"][rows[0], cols[0]] == 100
    assert counts.no_data.sum() == 0


def test_uncovered_landcover_is_zero_which_means_no_data(tmp_path: Path) -> None:
    path = tmp_path / "landcover.tif"
    syn.write_landcover(path, (syn.E0 - 200, syn.N0 - 200, syn.E0 + 1000, syn.N0 + 1800))

    codes = read_landcover(path, CANDIDATES)

    counts = landcover_counts(codes, 10)
    assert counts.no_data[:, -1].min() == 100  # 가장 동쪽 열은 통째로 비어 있다
    assert counts.no_data[:, 0].max() == 0


def test_landcover_without_a_crs_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "landcover.tif"
    syn.write_landcover(path, crs=None)

    with pytest.raises(InputDataError, match="좌표계 정보가 없습니다"):
        read_landcover(path, CANDIDATES)


def test_landcover_in_another_crs_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "landcover.tif"
    syn.write_landcover(path, crs="EPSG:5179")

    with pytest.raises(InputDataError, match="기대와 다릅니다"):
        read_landcover(path, CANDIDATES)


def test_landcover_with_another_value_type_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "landcover.tif"
    syn.write_landcover(path, dtype="uint16")

    with pytest.raises(InputDataError, match="uint8이어야"):
        read_landcover(path, CANDIDATES)


def test_expected_slope_constant_is_consistent() -> None:
    expected = math.degrees(math.atan(math.sqrt(0.05)))

    assert expected == pytest.approx(syn.EXPECTED_SLOPE_DEG)
