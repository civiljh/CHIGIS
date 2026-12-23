"""실제 분석 결과로 확인한다. `realdata` 표시가 붙는다.

`CHIGIS_DATA_DIR`(없으면 저장소의 data)에 `build/manifest.json`이 없으면 건너뛴다. 저장소의
conftest가 시험 중에 `CHIGIS_*` 환경변수를 지우므로 모듈을 읽을 때 읽어 둔다. 자료를 바꾸지 않는다.
원자료가 바뀌면 점수와 격자 수가 달라지므로 값은 정해 두지 않고 `build`의 표와 비교한다.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from chigis.api.cell_detail import build_cell_response, deduction_items, type_order
from chigis.compare.params import COMPARISON_FILE
from chigis.display import display_measure, display_score
from chigis.geo.crs import lonlat_to_analysis
from chigis.geo.grid import GridSpec
from chigis.store import AnalysisSnapshot, AnalysisStore, WaterCellError
from tests.api.support import assert_same_shape, client_for, strict_json
from tests.store import support
from tests.zone.support import api_json_blocks

REPO_ROOT: Final = Path(__file__).resolve().parents[3]
DATA_DIR: Final = Path(os.environ.get("CHIGIS_DATA_DIR") or REPO_ROOT / "data")
BUILD: Final = DATA_DIR / "build"

pytestmark = [
    pytest.mark.realdata,
    pytest.mark.skipif(
        not (BUILD / "manifest.json").is_file(), reason=f"분석 결과가 없습니다: {BUILD}"
    ),
]

CHEOMSEONGDAE: Final = (129.21903, 35.83470)
# 지시서의 보문호 좌표. 호숫가라서 그 격자가 수면인지는 수면 비율(지금 47%)에 달려 있다.
BOMUN_LAKE: Final = (129.2833, 35.8440)
SEOUL: Final = (126.9780, 37.5665)


@pytest.fixture(scope="module")
def client() -> TestClient:
    return client_for(DATA_DIR)


@pytest.fixture(scope="module")
def snapshot() -> AnalysisSnapshot:
    return AnalysisStore(DATA_DIR).current()


def _get(client: TestClient, url: str, **params: Any) -> Any:
    response = client.get(url, params=params or None)
    assert response.status_code == 200, response.text
    return strict_json(response.text)


def _error(client: TestClient, url: str, **params: Any) -> str:
    response = client.get(url, params=params or None)
    assert response.status_code == 404, response.text
    return str(response.json()["error"]["code"])


def _column(name: str, column: str) -> np.ndarray:
    """build 표의 열. 저장한 형식(float32 등) 그대로 돌려준다."""
    return np.asarray(pq.read_table(BUILD / name, columns=[column]).column(column).to_numpy())


def _water_corners() -> set[tuple[int, int]]:
    easting = _column("excluded_cells.parquet", "easting").tolist()
    northing = _column("excluded_cells.parquet", "northing").tolist()
    return set(zip(easting, northing, strict=True))


def _sea_point() -> tuple[str, float, float]:
    """주위 8칸도 모두 수면인 가장 동쪽의 수면 격자(시 경계 안의 바다)."""
    water = _water_corners()
    open_water = [
        (e, n)
        for e, n in water
        if all((e + de, n + dn) in water for de in (-100, 0, 100) for dn in (-100, 0, 100))
    ]
    e, n = max(open_water)
    lon, lat = support.lonlat(e + 50, n + 50)
    return f"100m_E{e}_N{n}", lon, lat


def test_meta_matches_the_document_and_the_manifest(client: TestClient) -> None:
    manifest = json.loads((BUILD / "manifest.json").read_bytes())

    body = _get(client, "/api/v1/meta")

    assert body["analysis"]["analysis_id"] == manifest["analysis_id"]
    assert body["grid"]["cell_count"] == manifest["cell_count"]
    assert [s["dataset_id"] for s in body["sources"]] == list(manifest["inputs"])
    assert (body["validation"] is None) == ("validation.json" not in manifest["outputs"])
    assert [t["key"] for t in body["heritage_types"]] == list(support.TYPES)
    # 비교 결과는 `chigis compare-models`를 실행했는지에 따라 있거나 null이다. 모양 검사는 예시의
    # null 자리에 어떤 값이든 받으므로, 있고 없음은 여기서 따로 확인한다.
    comparison = BUILD / COMPARISON_FILE
    current = comparison.is_file() and (
        json.loads(comparison.read_bytes())["analysis_id"] == manifest["analysis_id"]
    )
    assert (body["model_comparison"] is not None) == current
    # 분석에 넣지 못한 입력: 키·이름·순서는 risk_model.json, 이유는 features.json의 설명 그대로다.
    model = json.loads((BUILD / "risk_model.json").read_bytes())
    record = json.loads((BUILD / "features.json").read_bytes())
    reasons = {f["name"]: f["description"] for f in record["features"] if f["status"] == "missing"}
    assert body["missing_inputs"] == [
        {**item, "reason": reasons[item["key"]]} for item in model["missing_inputs"]
    ]
    assert len(reasons) == len(model["missing_inputs"])
    example = api_json_blocks(3)[0]
    for comparison in example["validation"]["comparisons"]:
        for captured in comparison["captured"]:
            captured["low"] = captured["high"] = None
    example["sources"][0]["attribution"] = []
    example["sources"][0]["retrieved_at"] = None
    example["model_comparison"] = None  # 내용은 test_model_comparison.py가 시험한다
    assert_same_shape(example, body)


def test_cheomseongdae_is_inside_a_designated_zone(client: TestClient) -> None:
    lon, lat = CHEOMSEONGDAE

    body = _get(client, "/api/v1/cells/at", lon=lon, lat=lat)

    assert body["cell_id"] == "100m_E1155200_N1761100"
    assert body["heritage"]["nearest"]["distance_m"] == 0.0
    assert "designated" in {m["zone"] for m in body["heritage"]["overlaps"]}
    assert body == _get(client, "/api/v1/cells/100m_E1155200_N1761100")
    assert body["types"][0]["key"] == body["risk"]["dominant_type"]


def test_the_lake_and_the_sea_are_water(client: TestClient) -> None:
    x, y = lonlat_to_analysis(*BOMUN_LAKE)
    water = _water_corners()
    lake_e, lake_n = min(water, key=lambda c: (c[0] + 50 - x) ** 2 + (c[1] + 50 - y) ** 2)
    assert max(abs(lake_e + 50 - x), abs(lake_n + 50 - y)) < 300, "보문호의 수면 격자"
    lake = support.lonlat(lake_e + 50, lake_n + 50)
    sea_id, sea_lon, sea_lat = _sea_point()
    assert sea_lon > 129.45, "경주의 바다는 동쪽에 있다"

    for lon, lat in (lake, (sea_lon, sea_lat)):
        assert _error(client, "/api/v1/cells/at", lon=lon, lat=lat) == "water_cell"
    assert _error(client, f"/api/v1/cells/{sea_id}") == "water_cell"

    # 지시서의 좌표는 표에서 그 격자가 빠졌으면 수면, 아니면 분석 격자로 답한다.
    at_point = GridSpec(100).locate(x, y)
    lon, lat = BOMUN_LAKE
    response = client.get("/api/v1/cells/at", params={"lon": lon, "lat": lat})
    if (at_point.easting, at_point.northing) in water:
        assert response.json()["error"]["code"] == "water_cell"
    else:
        assert response.json()["cell_id"] == at_point.cell_id


def test_cells_report_the_values_of_the_tables(client: TestClient) -> None:
    ids = _column("features.parquet", "cell_id")
    features = {
        name: _column("features.parquet", name)
        for name in ("elevation_m", "slope_deg", "relief_500m", "dist_water_m")
    }
    risk = {
        name: _column("risk.parquet", name) for name in pq.read_schema(BUILD / "risk.parquet").names
    }
    assert list(risk["cell_id"]) == list(ids)

    for row in range(0, len(ids), 1009):
        body = _get(client, f"/api/v1/cells/{ids[row]}")

        for key, score, level in (
            ("risk", "risk_score", "risk_level"),
            ("environment", "environment_score", "environment_level"),
            ("confidence", "data_confidence", "confidence_level"),
            ("uncertainty", "prediction_uncertainty", "uncertainty_level"),
        ):
            assert body[key]["score"] == display_score(risk[score][row]), (ids[row], key)
            assert body[key]["level"] == risk[level][row], (ids[row], key)
        assert body["risk"]["dominant_type"] == risk["dominant_type"][row]
        cell_points = {d["key"]: d["points"] for d in body["confidence"]["deductions"]}
        for key in ("tree", "built", "distance"):
            assert cell_points[key] == round(float(risk[f"deduct_{key}"][row]), 1)
        for item in body["types"]:
            kind = item["key"]
            assert item["score"] == display_score(risk[f"score_{kind}"][row])
            proximity = next(c for c in item["components"] if c["key"] == "proximity")
            assert proximity["nearest_site_m"] == display_measure(risk[f"nearest_{kind}_m"][row])
        for item in body["terrain"]:
            assert item["value"] == display_measure(features[item["key"]][row])


def test_counts_match_the_tables(client: TestClient, snapshot: AnalysisSnapshot) -> None:
    analysed = len(_column("features.parquet", "cell_id"))
    water = _column("excluded_cells.parquet", "cell_id")

    assert _get(client, "/api/v1/meta")["grid"]["cell_count"] == analysed
    assert len(snapshot.cells) == analysed
    for cell_id in water:
        with pytest.raises(WaterCellError):
            snapshot.cell(str(cell_id))


def test_seoul_is_outside(client: TestClient) -> None:
    lon, lat = SEOUL

    assert _error(client, "/api/v1/cells/at", lon=lon, lat=lat) == "outside_study_area"


def test_a_zone_around_cheomseongdae(client: TestClient) -> None:
    lon, lat = CHEOMSEONGDAE
    d_lon, d_lat = 0.00166, 0.00135  # 가로세로 약 300m
    ring = [
        [lon - d_lon, lat - d_lat],
        [lon + d_lon, lat - d_lat],
        [lon + d_lon, lat + d_lat],
        [lon - d_lon, lat + d_lat],
        [lon - d_lon, lat - d_lat],
    ]
    body = api_json_blocks(6)[0]
    body["geometry"] = {"type": "Polygon", "coordinates": [ring]}

    response = client.post("/api/v1/zones/analyze", json=body)

    assert response.status_code == 200, response.text
    result = strict_json(response.text)
    assert result["zone"]["area_m2"] == pytest.approx(90_000, rel=0.02)
    assert result["heritage"]["overlaps"]


def test_every_map_file_is_served(client: TestClient) -> None:
    layers = _get(client, "/api/v1/meta")["layers"]

    for layer in layers.values():
        name = layer["url"].removeprefix("/tiles/").partition("?")[0]
        digest = hashlib.sha256((BUILD / "tiles" / name).read_bytes()).hexdigest()
        assert layer["url"] == f"/tiles/{name}?v={digest[:12]}"
        response = client.get(layer["url"])
        assert response.status_code == 200
        assert response.headers["cache-control"].endswith("immutable")
    head = client.get(layers["grid"]["url"], headers={"Range": "bytes=0-6"})
    assert (head.status_code, head.content) == (206, b"PMTiles")


def test_every_cell_keeps_the_documented_rules(snapshot: AnalysisSnapshot) -> None:
    """모든 격자: 첫 유형 = dominant_type, 감점의 합 = 100 − 신뢰도, 감점은 6개."""
    ids = pq.read_table(BUILD / "features.parquet", columns=["cell_id"]).column(0).to_pylist()
    wrong_first: list[str] = []
    wrong_sum: list[str] = []
    for cell_id in ids:
        cell = snapshot.cell(cell_id)
        if type_order(cell)[0] != cell.dominant_type:
            wrong_first.append(cell_id)
        deductions = deduction_items(cell, snapshot.model)
        total = sum(round(d.points * 10) for d in deductions)
        score = display_score(cell.confidence_score)
        if len(deductions) != 6 or total != 1000 - round(score * 10):
            wrong_sum.append(cell_id)

    assert (len(ids), wrong_first[:5], wrong_sum[:5]) == (len(snapshot.cells), [], [])


def test_many_cells_build_a_response(snapshot: AnalysisSnapshot) -> None:
    ids = pq.read_table(BUILD / "features.parquet", columns=["cell_id"]).column(0).to_pylist()

    for cell_id in ids[::211]:
        body = build_cell_response(snapshot, snapshot.cell(cell_id)).model_dump_json()
        strict_json(body)


def test_the_synthetic_world_has_the_real_formats(tmp_path: Path) -> None:
    """시험용 자료의 열·키가 실제 산출물과 같아야 다른 시험이 실제를 대신할 수 있다."""
    support.build_world(tmp_path)
    fake = tmp_path / "build"
    for name in ("features.parquet", "excluded_cells.parquet", "risk.parquet"):
        real = pq.read_schema(BUILD / name)
        made = pq.read_schema(fake / name)
        assert sorted(made.names) == sorted(real.names), name
        for column in made.names:
            assert made.field(column).type == real.field(column).type, f"{name}.{column}"

    for layer in ("boundary", "heritage"):
        real_layer = gpd.read_file(BUILD / "context.gpkg", layer=layer, rows=1)
        made_layer = gpd.read_file(fake / "context.gpkg", layer=layer, rows=1)
        assert list(made_layer.columns) == list(real_layer.columns)
        assert made_layer.crs == real_layer.crs

    real_record = json.loads((BUILD / "features.json").read_bytes())
    made_record = json.loads((fake / "features.json").read_bytes())
    assert set(made_record) <= set(real_record)
    assert set(made_record["features"][0]) <= set(real_record["features"][0])

    real_model = json.loads((BUILD / "risk_model.json").read_bytes())
    made_model = json.loads((fake / "risk_model.json").read_bytes())
    for key in ("study_area", "grid", "rule"):
        assert set(made_model[key]) <= set(real_model[key]), key
    for key in ("metrics", "components", "heritage_types", "terrain", "missing_inputs"):
        assert set(made_model[key][0]) <= set(real_model[key][0]), key
    assert set(made_model["confidence"]["cell_deductions"][0]) <= set(
        real_model["confidence"]["cell_deductions"][0]
    )
    real_factors = real_model["heritage_types"][0]["environment_factors"]
    assert set(made_model["heritage_types"][0]["environment_factors"][0]) - {"boundary"} <= set(
        real_factors[0]
    )
    if (BUILD / "validation.json").is_file():
        real_validation = json.loads((BUILD / "validation.json").read_bytes())
        made_validation = json.loads((fake / "validation.json").read_bytes())
        assert set(made_validation) <= set(real_validation)
        for key in ("by_distance", "by_year", "comparisons"):
            assert set(made_validation[key][0]) <= set(real_validation[key][0]), key


def test_scores_are_stored_as_float32(snapshot: AnalysisSnapshot) -> None:
    cell = snapshot.cell("100m_E1155200_N1761100")

    assert isinstance(cell.risk_score, np.float32)
    assert all(isinstance(v, np.float32) for v in cell.type_scores.values())
