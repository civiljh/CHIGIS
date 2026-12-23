"""설치된 지리 공간 패키지가 이 프로젝트의 용도로 실제로 쓸 만한지 확인하는 작은 검사.

import가 되는지만 보지 않고, 앞으로 쓸 경로(좌표 변환, GPKG/PMTiles 쓰기, 재투영, parquet)를
짧게 실행한다. 검사에 쓰는 좌표와 값은 모두 임의로 정한 것이며 실제 자료가 아니다.
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from pyproj import CRS, Transformer
from rasterio.transform import from_origin
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy.spatial import cKDTree
from shapely.geometry import Polygon, box

WGS84 = "EPSG:4326"
KOREA_UNIFIED_CS = "EPSG:5179"

# EPSG:5179(미터) 평면에서 경주시 일대에 해당하는 위치에 둔 100m 정사각형. 검사용이다.
CELL = box(1_150_000.0, 1_760_000.0, 1_150_100.0, 1_760_100.0)


def cell_frame() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame({"cell_id": ["test-cell"]}, geometry=[CELL], crs=KOREA_UNIFIED_CS)


def test_wgs84_to_korea_unified_cs_roundtrip_stays_within_1e8_degrees() -> None:
    lons = np.array([129.05, 129.20, 129.40])
    lats = np.array([35.70, 35.84, 36.05])
    forward = Transformer.from_crs(WGS84, KOREA_UNIFIED_CS, always_xy=True)
    inverse = Transformer.from_crs(KOREA_UNIFIED_CS, WGS84, always_xy=True)

    xs, ys = forward.transform(lons, lats)
    back_lons, back_lats = inverse.transform(xs, ys)

    assert np.max(np.abs(back_lons - lons)) < 1e-8
    assert np.max(np.abs(back_lats - lats)) < 1e-8
    # PROJ 데이터가 없거나 엉뚱한 좌표계를 쓰면 미터 좌표가 이 범위를 벗어난다.
    assert np.all((xs > 1_050_000) & (xs < 1_300_000))
    assert np.all((ys > 1_650_000) & (ys < 1_900_000))


def test_epsg_5179_is_a_projected_crs_in_metres() -> None:
    crs = CRS.from_user_input(KOREA_UNIFIED_CS)

    assert crs.to_epsg() == 5179
    assert crs.is_projected
    assert crs.axis_info[0].unit_name == "metre"


def test_gdal_can_write_gpkg_and_pmtiles() -> None:
    drivers = pyogrio.list_drivers()

    for name in ("GPKG", "PMTiles"):
        assert name in drivers, f"{name} 드라이버가 없다"
        assert "w" in drivers[name], f"{name} 드라이버가 쓰기를 지원하지 않는다"


def test_write_pmtiles_and_gpkg_and_read_gpkg_back_in_epsg_5179(tmp_path: Path) -> None:
    frame = cell_frame()
    gpkg = tmp_path / "cells.gpkg"
    pmtiles = tmp_path / "cells.pmtiles"

    frame.to_file(gpkg, driver="GPKG", layer="cells")
    # 타일은 z8~13으로 만든다(ADR-0001). PMTiles 쓰기는 입력을 웹 메르카토르로 바꿔 타일에 담는다.
    frame.to_file(pmtiles, driver="PMTiles", layer="cells", MINZOOM=8, MAXZOOM=13)

    reread = gpd.read_file(gpkg, layer="cells")
    assert reread.crs == CRS.from_epsg(5179)
    assert reread["cell_id"].tolist() == ["test-cell"]
    assert reread.geometry.iloc[0].equals_exact(CELL, tolerance=1e-6)
    header = pmtiles.read_bytes()[:8]
    assert header[:7] == b"PMTiles"
    assert header[7] == 3, "PMTiles 사양 버전 3이 아니다"


def test_rasterio_reprojects_a_geotiff_from_4326_to_5179(tmp_path: Path) -> None:
    values = np.arange(100, dtype="float32").reshape(10, 10)
    source_path = tmp_path / "source.tif"
    target_path = tmp_path / "target.tif"
    with rasterio.open(
        source_path,
        "w",
        driver="GTiff",
        height=10,
        width=10,
        count=1,
        dtype="float32",
        crs=WGS84,
        transform=from_origin(129.0, 36.0, 0.001, 0.001),
        nodata=-9999.0,
    ) as sink:
        sink.write(values, 1)

    with rasterio.open(source_path) as source:
        transform, width, height = calculate_default_transform(
            source.crs, KOREA_UNIFIED_CS, source.width, source.height, *source.bounds
        )
        profile = {
            **source.profile,
            "crs": KOREA_UNIFIED_CS,
            "transform": transform,
            "width": width,
            "height": height,
        }
        with rasterio.open(target_path, "w", **profile) as target:
            reproject(
                source=rasterio.band(source, 1),
                destination=rasterio.band(target, 1),
                src_transform=source.transform,
                src_crs=source.crs,
                dst_transform=transform,
                dst_crs=KOREA_UNIFIED_CS,
                resampling=Resampling.nearest,
            )

    with rasterio.open(target_path) as result:
        assert result.crs.to_epsg() == 5179
        # 0.001도가 미터 단위 셀로 바뀌었는지(도 단위 그대로면 0.001 근처가 된다).
        assert 50 < abs(result.transform.a) < 200
        assert 50 < abs(result.transform.e) < 200
        data = result.read(1)
        valid = data[data != result.nodata]
        assert valid.size > 0
        assert valid.min() >= 0
        assert valid.max() <= 99


def test_parquet_roundtrip_for_plain_table_and_geoparquet(tmp_path: Path) -> None:
    table = pd.DataFrame({"cell_id": ["a", "b", "c"], "score": [0.25, 0.5, 0.75]})
    table_path = tmp_path / "table.parquet"
    table.to_parquet(table_path, engine="pyarrow")
    pd.testing.assert_frame_equal(pd.read_parquet(table_path, engine="pyarrow"), table)

    frame = cell_frame()
    geo_path = tmp_path / "cells.parquet"
    frame.to_parquet(geo_path)
    reread = gpd.read_parquet(geo_path)
    assert reread.crs == frame.crs
    assert reread["cell_id"].tolist() == ["test-cell"]
    assert isinstance(reread.geometry.iloc[0], Polygon)
    assert reread.geometry.iloc[0].equals_exact(CELL, tolerance=1e-6)


def test_scipy_kdtree_finds_the_nearest_point() -> None:
    points = np.array([[0.0, 0.0], [100.0, 0.0], [0.0, 100.0]])

    distance, index = cKDTree(points).query([[90.0, 5.0]])

    assert index[0] == 1
    assert abs(distance[0] - np.hypot(10.0, 5.0)) < 1e-9
