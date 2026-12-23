"""실제 자료(data/raw)로 만든 결과를 기준값과 비교한다. 자료가 없으면 검사를 건너뛴다.

기준값은 같은 입력을 Opus가 별도 프로토타입으로 계산한 값이다(작업 지시서 GEO-001).
값이 어긋나면 정의를 고치지 말고 원인을 찾아 보고한다.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from chigis.geo.build import FeatureBuild, build_features, verify_outputs
from chigis.geo.features import AVAILABLE_FEATURES
from chigis.geo.grid import GridSpec

pytestmark = pytest.mark.realdata

RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"
REQUIRED = (
    RAW_DIR / "osm_gyeongju" / "boundary.gpkg",
    RAW_DIR / "osm_gyeongju" / "waterways.gpkg",
    RAW_DIR / "cop_dem_glo30" / "dem.tif",
    RAW_DIR / "esa_worldcover_2021" / "landcover.tif",
)

CHEOMSEONGDAE = (129.21903, 35.83470, "100m_E1155200_N1761100")
BULGUKSA = (129.33200, 35.79010, "100m_E1165500_N1756400")


@pytest.fixture(scope="module")
def result(tmp_path_factory: pytest.TempPathFactory) -> FeatureBuild:
    missing = [str(path) for path in REQUIRED if not path.is_file()]
    if missing:
        pytest.skip("실제 자료가 없어 건너뜁니다: " + ", ".join(missing))
    return build_features(RAW_DIR, tmp_path_factory.mktemp("real-build"))


@pytest.fixture(scope="module")
def features(result: FeatureBuild) -> pd.DataFrame:
    table: pd.DataFrame = pq.read_table(result.features_path).to_pandas()
    return table


@pytest.fixture(scope="module")
def excluded(result: FeatureBuild) -> pd.DataFrame:
    table: pd.DataFrame = pq.read_table(result.excluded_path).to_pandas()
    return table


def test_cell_counts_match_the_reference(result: FeatureBuild) -> None:
    assert result.boundary_cell_count == pytest.approx(140_025, abs=20)
    assert result.cell_count == pytest.approx(131_355, abs=50)
    assert result.boundary_cell_count == result.cell_count + result.water_excluded_count
    assert result.land_area_km2 == pytest.approx(result.cell_count * 0.01)


def test_median_features_match_the_reference(features: pd.DataFrame) -> None:
    reference = {
        "elevation_m": 167.0,
        "slope_deg": 16.2,
        "relief_500m": 64.1,
        "dist_water_m": 614.8,
        "dist_river_m": 1683.6,
    }
    for name, expected in reference.items():
        assert float(features[name].median()) == pytest.approx(expected, rel=0.01), name


def test_mean_landcover_fractions_match_the_reference(features: pd.DataFrame) -> None:
    reference = {"tree_fraction": 0.716, "crop_fraction": 0.150, "built_fraction": 0.071}
    for name, expected in reference.items():
        assert float(features[name].mean()) == pytest.approx(expected, abs=0.005), name


@pytest.mark.parametrize(
    ("landmark", "elevation", "elevation_tolerance", "slope"),
    [(CHEOMSEONGDAE, 43.9, 0.5, 1.2), (BULGUKSA, 246.1, 1.0, 8.9)],
    ids=["첨성대", "불국사"],
)
def test_landmark_cells_match_the_reference(
    features: pd.DataFrame,
    landmark: tuple[float, float, str],
    elevation: float,
    elevation_tolerance: float,
    slope: float,
) -> None:
    lon, lat, expected_id = landmark
    cell_id = GridSpec().locate_lonlat(lon, lat).cell_id
    assert cell_id == expected_id

    row = features[features["cell_id"] == cell_id]

    assert len(row) == 1
    assert float(row["elevation_m"].iloc[0]) == pytest.approx(elevation, abs=elevation_tolerance)
    # 경사의 허용 차이는 첨성대 ±0.5, 불국사 ±1이다(표고와 같은 값).
    assert float(row["slope_deg"].iloc[0]) == pytest.approx(slope, abs=elevation_tolerance)


def test_excluded_cells_are_water_cells_inside_the_boundary(
    result: FeatureBuild, features: pd.DataFrame, excluded: pd.DataFrame
) -> None:
    assert len(excluded) == result.water_excluded_count > 0
    assert len(features) + len(excluded) == result.boundary_cell_count
    assert set(features["cell_id"]).isdisjoint(excluded["cell_id"])
    assert (excluded["reason"] == "water").all()
    assert float(excluded["water_fraction"].min()) >= 0.5
    assert float(features["water_fraction"].max()) < 0.5


def test_every_feature_is_finite_and_within_its_range(features: pd.DataFrame) -> None:
    assert features["cell_id"].is_unique
    for name in AVAILABLE_FEATURES:
        assert np.isfinite(features[name].to_numpy()).all(), name
    for name in ("tree_fraction", "crop_fraction", "built_fraction", "water_fraction"):
        assert features[name].between(0.0, 1.0).all(), name
    assert features["slope_deg"].between(0.0, 90.0).all()
    assert (features["dist_water_m"] >= 0).all()
    assert (features["dist_river_m"] >= features["dist_water_m"]).all()
    assert (features["relief_500m"] >= 0).all()


def test_metadata_and_outputs_agree(result: FeatureBuild, features: pd.DataFrame) -> None:
    metadata = verify_outputs(result.features_path.parent)

    assert metadata["boundary_cell_count"] == result.boundary_cell_count
    assert metadata["outputs"]["features"]["rows"] == len(features)
    assert metadata["outputs"]["excluded_cells"]["rows"] == result.water_excluded_count
    assert json.loads(result.metadata_path.read_text(encoding="utf-8")) == metadata
