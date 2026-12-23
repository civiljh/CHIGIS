"""입력 읽기와 분석 일치 확인(시험용 인공 자료)."""

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pyarrow.parquet as pq
import pytest
import shapely
from shapely.geometry import LineString

from chigis.mapdata.inputs import MapInputs, load_map_inputs
from chigis.risk.errors import OutputCheckError, RiskInputError
from tests.geo import synthetic as geo_syn
from tests.mapdata import support
from tests.risk import synthetic as risk_syn


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    support.write_world(tmp_path)
    return tmp_path


def load(data_dir: Path) -> MapInputs:
    return load_map_inputs(data_dir / "raw", data_dir / "build")


def edit_model(data_dir: Path, **changes: Any) -> None:
    path = data_dir / "build" / "risk_model.json"
    model = json.loads(path.read_text(encoding="utf-8"))
    model.update(changes)
    support.write_json(path, model)


def renew_model(data_dir: Path, world: support.World) -> None:
    """지금 디스크의 입력으로 risk_model.json을 다시 쓴다(분석 ID도 다시 계산)."""
    support.write_json(
        data_dir / "build" / "risk_model.json", support.model_document(data_dir, world)
    )


def test_the_inputs_are_read(data_dir: Path) -> None:
    inputs = load(data_dir)

    assert inputs.table.num_rows == inputs.easting.size == 48
    assert inputs.excluded_reasons == ["water"] * 3
    assert inputs.excluded_easting.tolist() == [
        support.E0 + 800,
        support.E0 + 800,
        support.E0 + 900,
    ]
    assert inputs.city_name == "시험용 경계"
    assert shapely.equals(inputs.city, geo_syn.boundary_polygon())
    assert [(w.kind, w.name) for w in inputs.waterways] == [
        ("river", None),
        ("stream", None),
        ("stream", None),
    ]


def test_each_heritage_zone_becomes_one_shape(data_dir: Path) -> None:
    shapes = {(s.code, s.zone_kind): s for s in load(data_dir).shapes}

    codes = support.CODES
    assert set(shapes) == {
        (codes[0], "designated"),
        (codes[0], "protection"),
        (codes[1], "protection"),
        (codes[2], "designated"),
        (codes[3], "designated"),
    }
    first = shapes[(codes[0], "protection")]
    assert (first.name, first.designation, first.type, first.era) == (
        "시험용 고분",
        "사적",
        "tomb",
        "시험용 시대",
    )
    assert shapes[(codes[1], "protection")].era is None
    assert shapes[(codes[2], "designated")].type is None  # 자연유산
    assert shapes[(codes[2], "designated")].era is None  # 빈 문자열


def test_a_missing_raw_file_is_named(data_dir: Path) -> None:
    support.raw_files(data_dir)["osm_gyeongju/waterways.gpkg"].unlink()

    with pytest.raises(RiskInputError, match=r"waterways\.gpkg"):
        load(data_dir)


def test_a_raw_file_changed_after_the_analysis_is_refused(data_dir: Path) -> None:
    path = support.raw_files(data_dir)["osm_gyeongju/waterways.gpkg"]
    path.unlink()
    geo_syn.write_waterways(path, support.default_lines()[:2])

    with pytest.raises(RiskInputError, match=r"바뀌었습니다.*osm_gyeongju/waterways\.gpkg"):
        load(data_dir)


def test_a_result_of_another_analysis_is_refused(data_dir: Path) -> None:
    edit_model(data_dir, analysis_id="R1-0000000000")

    with pytest.raises(RiskInputError, match="다른 분석"):
        load(data_dir)


def test_a_grid_rebuilt_after_the_analysis_is_refused(data_dir: Path) -> None:
    """격자 표와 features.json이 함께 바뀌어 verify_outputs는 통과해도 분석 ID가 다르다."""
    support.write_world(data_dir / "other", support.World(water=[(9, 1)]))
    for name in ("features.parquet", "features.json", "excluded_cells.parquet"):
        (data_dir / "build" / name).write_bytes((data_dir / "other" / "build" / name).read_bytes())

    with pytest.raises(RiskInputError, match="다른 분석"):
        load(data_dir)


def test_a_risk_table_in_another_order_is_refused(data_dir: Path) -> None:
    path = data_dir / "build" / "risk.parquet"
    table = pq.read_table(path)
    pq.write_table(table.take(list(range(table.num_rows))[::-1]), path)

    with pytest.raises(OutputCheckError, match="순서"):
        load(data_dir)


def test_a_risk_table_with_fewer_cells_is_refused(data_dir: Path) -> None:
    path = data_dir / "build" / "risk.parquet"
    pq.write_table(pq.read_table(path).slice(1), path)

    with pytest.raises(RiskInputError, match="행 수"):
        load(data_dir)


def test_a_heritage_code_unknown_to_the_analysis_is_refused(data_dir: Path) -> None:
    sites = [{"code": code, "type": kind} for code, kind in support.default_types().items()]
    edit_model(data_dir, sites=sites[1:])

    with pytest.raises(RiskInputError, match=support.CODES[0]):
        load(data_dir)


def test_a_heritage_without_a_name_is_refused(tmp_path: Path) -> None:
    zones = support.default_zones()
    zones[2] = risk_syn.Zone(zones[2].code, "protection", zones[2].geometry, "보물", "")
    attributes = support.default_attributes()
    attributes[support.CODES[1]]["name"] = None
    support.write_world(tmp_path, support.World(zones=zones, attributes=attributes))

    with pytest.raises(RiskInputError, match="이름"):
        load(tmp_path)


def test_a_city_boundary_without_a_name_is_refused(data_dir: Path) -> None:
    path = support.raw_files(data_dir)["osm_gyeongju/boundary.gpkg"]
    frame = gpd.read_file(path, layer="boundary")
    path.unlink()
    frame.drop(columns="name").to_file(path, layer="boundary", driver="GPKG")
    renew_model(data_dir, support.World())

    with pytest.raises(RiskInputError, match="이름"):
        load(data_dir)


def test_a_zone_that_is_not_a_polygon_is_refused(data_dir: Path) -> None:
    path = support.raw_files(data_dir)["khs_designated_boundary/boundary.gpkg"]
    frame = gpd.read_file(path, layer="boundary")
    frame.loc[0, "geometry"] = LineString([(support.E0, support.N0), (support.E0 + 9, support.N0)])
    path.unlink()
    frame.to_file(path, layer="boundary", driver="GPKG")
    renew_model(data_dir, support.World())

    with pytest.raises(RiskInputError, match="면이 아닙니다"):
        load(data_dir)
