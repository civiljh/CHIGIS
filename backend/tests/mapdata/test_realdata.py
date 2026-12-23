"""실제 자료로 만든 지도 자료를 그 입력 파일과 비교한다. 자료가 없으면 건너뛴다.

원자료가 바뀌면 점수와 격자 수도 바뀌므로 기준값을 고정하지 않고 `risk.parquet`,
`excluded_cells.parquet`, 유산 경계 파일과 맞춰 본다. 자료 폴더는 저장소의 data/raw이며
`REALDATA_RAW_DIR`로 다른 사본을 줄 수 있다.
"""

import json
import os
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyogrio
import pytest
import shapely
from numpy.typing import NDArray
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import lonlat_to_analysis_array
from chigis.pipeline import run_build
from chigis.risk.analysis import RiskOptions
from chigis.risk.inputs import HERITAGE_BOUNDARY, missing_files

pytestmark = pytest.mark.realdata

RAW_DIR = Path(
    os.environ.get("REALDATA_RAW_DIR") or Path(__file__).resolve().parents[3] / "data" / "raw"
).resolve()  # 상대 경로를 주면 아래 심볼릭 링크가 깨진다.
SCORE_COLUMNS = {
    "risk": "risk_score",
    "confidence": "data_confidence",
    "uncertainty": "prediction_uncertainty",
    "environment": "environment_score",
    "tomb": "score_tomb",
    "buddhist": "score_buddhist",
    "fortress": "score_fortress",
    "living": "score_living",
}


@pytest.fixture(scope="module")
def build_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    missing = missing_files(RAW_DIR)
    if missing:
        pytest.skip(
            "실제 자료가 없어 건너뜁니다: " + ", ".join(str(m.path(RAW_DIR)) for m in missing)
        )
    data_dir = tmp_path_factory.mktemp("real-maps")
    (data_dir / "raw").symlink_to(RAW_DIR, target_is_directory=True)  # 원자료는 읽기만 한다.
    run_build(data_dir, RiskOptions(uncertainty_runs=1, validate=False), lambda line: None)
    return data_dir / "build"


@pytest.fixture(scope="module")
def zones() -> gpd.GeoDataFrame:
    """유산 경계 원본."""
    return gpd.read_file(HERITAGE_BOUNDARY.path(RAW_DIR), layer="boundary")


def layer(build_dir: Path, name: str) -> list[dict[str, Any]]:
    payload = json.loads((build_dir / "tiles" / name).read_text(encoding="utf-8"))
    features: list[dict[str, Any]] = payload["features"]
    return features


def analysis_geometry(feature: dict[str, Any]) -> BaseGeometry:
    def convert(coords: NDArray[np.float64]) -> NDArray[np.float64]:
        easting, northing = lonlat_to_analysis_array(coords[:, 0], coords[:, 1])
        return np.column_stack([easting, northing])

    return shapely.transform(shape(feature["geometry"]), convert)


def test_the_point_layer_has_one_point_per_heritage_code(
    build_dir: Path, zones: gpd.GeoDataFrame
) -> None:
    codes = [f["properties"]["code"] for f in layer(build_dir, "heritage_points.geojson")]

    assert codes == sorted(set(zones.heritage_code.astype(str)))


def test_the_context_keeps_the_original_zone_areas(
    build_dir: Path, zones: gpd.GeoDataFrame
) -> None:
    context = gpd.read_file(build_dir / "context.gpkg", layer="heritage")

    assert len(context) == len(zones)
    for kind in ("designated", "protection"):
        expected = zones[zones.zone_kind == kind].area.sum()
        assert context[context.zone_kind == kind].area.sum() == pytest.approx(expected, abs=1e-6)


def test_the_screen_zones_keep_every_code_and_nearly_the_same_area(
    build_dir: Path, zones: gpd.GeoDataFrame
) -> None:
    features = layer(build_dir, "heritage.geojson")

    assert len(features) == len(zones)
    assert {f["properties"]["code"] for f in features} == set(zones.heritage_code.astype(str))
    for kind in ("designated", "protection"):
        screen = sum(analysis_geometry(f).area for f in features if f["properties"]["zone"] == kind)
        assert screen == pytest.approx(zones[zones.zone_kind == kind].area.sum(), rel=1e-3)


def test_the_excluded_layer_covers_exactly_the_excluded_cells(build_dir: Path) -> None:
    cells = pq.read_table(build_dir / "excluded_cells.parquet").to_pandas()
    merged = shapely.union_all([analysis_geometry(f) for f in layer(build_dir, "excluded.geojson")])

    assert shapely.contains_xy(merged, cells.easting + 50, cells.northing + 50).all()
    assert merged.area == pytest.approx(len(cells) * 100 * 100, rel=1e-3)


def test_the_tiles_carry_the_truncated_scores_of_every_cell(build_dir: Path) -> None:
    risk = pq.read_table(build_dir / "risk.parquet").to_pandas()
    corners = pq.read_table(build_dir / "features.parquet", columns=["easting", "northing"])
    expected = pd.DataFrame(
        {
            "e": corners.column("easting").to_numpy() // 100,
            "n": corners.column("northing").to_numpy() // 100,
            **{name: np.floor(risk[column]) for name, column in SCORE_COLUMNS.items()},
        }
    ).sort_values(["e", "n"], ignore_index=True)

    tiles = pyogrio.read_dataframe(
        build_dir / "tiles" / "grid.pmtiles", layer="grid", read_geometry=False, ZOOM_LEVEL=13
    )
    found = tiles[list(expected.columns)].drop_duplicates(["e", "n"])
    found = found.sort_values(["e", "n"], ignore_index=True)

    assert len(found) == len(expected) > 0
    for name in expected.columns:
        assert np.array_equal(found[name].to_numpy(), expected[name].to_numpy()), name
