import numpy as np
import pytest

from chigis.geo.crs import (
    analysis_to_lonlat,
    analysis_to_lonlat_array,
    check_lonlat,
    lonlat_to_analysis,
    lonlat_to_analysis_array,
)
from chigis.geo.errors import CoordinateError

# docs/DECISIONS/0002: 알려진 지점으로 시험한다. 두 지점의 격자는 test_grid.py에서 확인한다.
CHEOMSEONGDAE = (129.21903, 35.83470)
BULGUKSA = (129.33200, 35.79010)


def test_lonlat_to_analysis_gives_metres_in_the_expected_zone() -> None:
    easting, northing = lonlat_to_analysis(*CHEOMSEONGDAE)

    # 경주 시내는 EPSG:5179에서 easting 1.15백만, northing 1.76백만 부근이다.
    assert 1_155_200 <= easting < 1_155_300
    assert 1_761_100 <= northing < 1_761_200


def test_round_trip_error_is_within_one_centimetre() -> None:
    rng = np.random.default_rng(20261219)
    lon = rng.uniform(128.5, 130.0, 2000)
    lat = rng.uniform(35.0, 36.5, 2000)

    easting, northing = lonlat_to_analysis_array(lon, lat)
    back_lon, back_lat = analysis_to_lonlat_array(easting, northing)
    easting_again, northing_again = lonlat_to_analysis_array(back_lon, back_lat)

    assert np.max(np.abs(easting_again - easting)) < 0.01
    assert np.max(np.abs(northing_again - northing)) < 0.01
    assert np.max(np.abs(back_lon - lon)) < 1e-8
    assert np.max(np.abs(back_lat - lat)) < 1e-8


def test_scalar_round_trip_returns_python_floats() -> None:
    easting, northing = lonlat_to_analysis(*BULGUKSA)
    lon, lat = analysis_to_lonlat(easting, northing)

    assert isinstance(lon, float)
    assert lon == pytest.approx(BULGUKSA[0], abs=1e-9)
    assert lat == pytest.approx(BULGUKSA[1], abs=1e-9)


def test_swapped_lonlat_is_rejected_with_a_hint() -> None:
    lat_first = (CHEOMSEONGDAE[1], CHEOMSEONGDAE[0])

    with pytest.raises(CoordinateError, match="순서가 바뀐"):
        lonlat_to_analysis(*lat_first)


@pytest.mark.parametrize(
    ("lon", "lat"),
    [
        (127.99, 35.8),
        (131.01, 35.8),
        (129.2, 33.99),
        (129.2, 37.01),
        (0.0, 0.0),
        (np.nan, 35.8),
        (129.2, np.inf),
    ],
)
def test_lonlat_outside_the_gyeongju_range_is_rejected(lon: float, lat: float) -> None:
    with pytest.raises(CoordinateError):
        lonlat_to_analysis(lon, lat)


@pytest.mark.parametrize(("lon", "lat"), [(128.0, 34.0), (131.0, 37.0), (128.0, 37.0)])
def test_range_limits_are_inclusive(lon: float, lat: float) -> None:
    check_lonlat(np.array([lon]), np.array([lat]))


def test_one_bad_point_in_an_array_rejects_the_whole_array() -> None:
    lon = np.array([129.2, 129.3, 12.0])
    lat = np.array([35.8, 35.9, 35.8])

    with pytest.raises(CoordinateError, match=r"경도 12\.0"):
        lonlat_to_analysis_array(lon, lat)


def test_swapped_easting_northing_is_rejected() -> None:
    easting, northing = lonlat_to_analysis(*CHEOMSEONGDAE)

    with pytest.raises(CoordinateError, match="경주 주변 범위"):
        analysis_to_lonlat(northing, easting)


def test_non_finite_analysis_coordinates_are_rejected() -> None:
    with pytest.raises(CoordinateError, match="숫자가 아니거나"):
        analysis_to_lonlat(float("nan"), 1_761_100.0)
