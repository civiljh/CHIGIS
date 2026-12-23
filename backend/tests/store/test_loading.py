"""결과 파일을 읽어 만든 스냅샷의 조회. 모든 값은 시험용 인공 값이다."""

import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from chigis.store import (
    AnalysisSnapshot,
    AnalysisStore,
    CellNotFoundError,
    DataNotReadyError,
    OutsideStudyAreaError,
    WaterCellError,
)
from tests.store import support


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("data")
    support.build_world(data_dir)
    return data_dir


@pytest.fixture(scope="module")
def snapshot(built: Path) -> AnalysisSnapshot:
    return AnalysisStore(built).current()


def test_analysis_information_comes_from_the_manifest(snapshot: AnalysisSnapshot) -> None:
    analysis = snapshot.analysis

    assert analysis.analysis_id == support.DEFAULT_ID
    assert analysis.created_at.isoformat() == "2026-12-22T00:00:00+00:00"
    assert analysis.model_version == "risk-1.0"
    assert analysis.feature_set_version == "features-1.0"
    assert analysis.data_status == "simulated"


def test_a_cell_is_found_by_id_with_the_stored_values(snapshot: AnalysisSnapshot) -> None:
    values = support.cell_values(1, 1)

    cell = snapshot.cell(support.cell_id(1, 1))

    assert cell.cell_id == support.cell_id(1, 1)
    assert (cell.easting, cell.northing) == (support.BASE_E + 100, support.BASE_N + 100)
    assert isinstance(cell.risk_score, np.float32)
    assert cell.risk_score == np.float32(values["risk_score"])
    assert cell.environment_score == np.float32(values["environment_score"])
    assert cell.confidence_score == np.float32(support.confidence_score(values))
    assert cell.uncertainty_score == np.float32(values["uncertainty_score"])
    assert cell.risk_level == support.level_of(values["risk_score"], support.RISK_BOUNDS)
    assert cell.deductions == {
        "tree": np.float32(values["tree"]),
        "built": np.float32(values["built"]),
        "distance": np.float32(values["distance"]),
    }
    for kind, score in values["score"].items():
        assert cell.type_scores[kind] == np.float32(score)
    assert cell.nearest_m["tomb"] == np.float32(values["nearest"]["tomb"])
    assert cell.features["elevation_m"] == np.float32(values["elevation_m"])
    assert cell.features["relief_500m"] == np.float32(values["relief_500m"])
    assert ("fortress", "environment") not in cell.component_scores
    assert ("fortress", "proximity") in cell.component_scores
    assert ("living", "rule") in cell.component_scores


def test_the_dominant_type_is_read_from_the_table(snapshot: AnalysisSnapshot) -> None:
    cell = snapshot.cell(support.cell_id(0, 0))

    assert cell.dominant_type == "buddhist"


def test_a_position_inside_a_cell_finds_that_cell(snapshot: AnalysisSnapshot) -> None:
    lon, lat = support.lonlat(support.BASE_E + 101.0, support.BASE_N + 199.0)

    assert snapshot.cell_at(lon, lat).cell_id == support.cell_id(1, 1)


@pytest.mark.parametrize(
    ("col", "row"),
    [(8, 0), (9, 0)],
)
def test_water_cells_are_reported_as_water(snapshot: AnalysisSnapshot, col: int, row: int) -> None:
    lon, lat = support.lonlat(*support.cell_center(col, row))

    with pytest.raises(WaterCellError):
        snapshot.cell_at(lon, lat)
    with pytest.raises(WaterCellError):
        snapshot.cell(support.cell_id(col, row))


def test_a_position_that_is_no_cell_is_outside_the_study_area(
    snapshot: AnalysisSnapshot,
) -> None:
    lon, lat = support.lonlat(support.BASE_E + 5000, support.BASE_N + 5000)

    with pytest.raises(OutsideStudyAreaError):
        snapshot.cell_at(lon, lat)


@pytest.mark.parametrize(
    ("lon", "lat"),
    [
        pytest.param(126.978, 37.5665, id="seoul"),
        pytest.param(-129.2, 35.8, id="western-hemisphere"),
        pytest.param(0.0, 0.0, id="null-island"),
        pytest.param(179.9, 89.9, id="far-corner"),
    ],
)
def test_positions_far_away_are_outside_the_study_area(
    snapshot: AnalysisSnapshot, lon: float, lat: float
) -> None:
    with pytest.raises(OutsideStudyAreaError):
        snapshot.cell_at(lon, lat)


@pytest.mark.parametrize(
    "wrong",
    [
        "",
        "nothing",
        "100m_E1_N1",
        "50m_E1155100_N1761100",
        "100m_E01155100_N1761100",
        "100m_E1155100_N1761100 ",
        "100m_E" + "9" * 5000 + "_N1761100",
    ],
)
def test_unknown_cell_ids_are_not_found(snapshot: AnalysisSnapshot, wrong: str) -> None:
    with pytest.raises(CellNotFoundError):
        snapshot.cell(wrong)


def test_tiles_are_served_with_their_hash(snapshot: AnalysisSnapshot, built: Path) -> None:
    for name in support.TILE_NAMES:
        tile = snapshot.tile(name)
        data = (built / "build" / "tiles" / name).read_bytes()
        assert tile.content == data
        assert tile.sha256 == hashlib.sha256(data).hexdigest()
        assert tile.version == hashlib.sha256(data).hexdigest()[:12]
    assert snapshot.tile("grid.pmtiles").media_type == "application/vnd.pmtiles"
    assert snapshot.tile("boundary.geojson").media_type == "application/geo+json"


def test_only_the_listed_tiles_exist(snapshot: AnalysisSnapshot) -> None:
    for name in ("manifest.json", "risk.parquet", "../manifest.json", "grid.pmtiles/x", ""):
        with pytest.raises(KeyError):
            snapshot.tile(name)


def test_the_zone_context_is_built_once_with_the_analysis_limitations(
    snapshot: AnalysisSnapshot,
) -> None:
    context = snapshot.zone_context

    assert snapshot.zone_context is context
    assert context.analysis == snapshot.analysis
    assert context.limitations[: len(support.LIMITATIONS)] == support.LIMITATIONS
    assert len(context.limitations) == len(set(context.limitations))
    assert len(context.limitations) > len(support.LIMITATIONS)
    assert context.source_ids == support.SOURCE_IDS
    assert len(context.cells.cell_id) == len(support.World().cells())


def test_a_limitation_that_the_zone_texts_repeat_appears_once(tmp_path: Path) -> None:
    from chigis.zone.texts import ZONE_LIMITATIONS

    world = support.World(limitations=("시험용 한계 문장 하나.", ZONE_LIMITATIONS[2]))
    support.build_world(tmp_path, world)

    limitations = AnalysisStore(tmp_path).current().zone_context.limitations

    assert limitations.count(ZONE_LIMITATIONS[2]) == 1
    assert limitations[0] == "시험용 한계 문장 하나."


def test_model_and_inputs_are_available(snapshot: AnalysisSnapshot) -> None:
    assert [t.key for t in snapshot.model.heritage_types] == list(support.TYPES)
    assert snapshot.validation is not None
    assert snapshot.validation.site_count == 232
    assert list(snapshot.inputs) == list(support.RETRIEVED)
    retrieved = snapshot.inputs["khs_designated_boundary"]
    assert retrieved is not None
    assert retrieved.isoformat() == "2026-12-20T07:03:49+00:00"
    assert snapshot.inputs["osm_gyeongju"] is None


def test_validation_is_optional(tmp_path: Path) -> None:
    support.build_world(tmp_path, support.World(validate=False))

    assert AnalysisStore(tmp_path).current().validation is None


def _corrupt(data_dir: Path, name: str, data: bytes) -> None:
    (data_dir / "build" / name).write_bytes(data)


def _rewrite_table(data_dir: Path, name: str, table: pa.Table) -> None:
    pq.write_table(table, data_dir / "build" / name)
    support.write_manifest(data_dir, support.World())


def _not_ready(data_dir: Path, caplog: pytest.LogCaptureFixture) -> str:
    with caplog.at_level(logging.ERROR), pytest.raises(DataNotReadyError):
        AnalysisStore(data_dir).current()
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(errors) == 1
    return errors[0].getMessage()


def test_no_analysis_result_is_not_ready_and_is_not_logged_as_an_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO), pytest.raises(DataNotReadyError):
        AnalysisStore(tmp_path).current()

    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


@pytest.mark.parametrize(
    "name",
    [
        "features.parquet",
        "excluded_cells.parquet",
        "risk.parquet",
        "risk_model.json",
        "validation.json",
        "context.gpkg",
        "tiles/grid.pmtiles",
        "tiles/heritage_points.geojson",
    ],
)
def test_a_file_that_differs_from_the_manifest_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / name
    path.write_bytes(path.read_bytes() + b" ")

    assert name.rsplit("/", 1)[-1] in _not_ready(tmp_path, caplog)


def test_a_same_size_change_is_noticed_by_the_hash(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / "tiles" / "grid.pmtiles"
    data = bytearray(path.read_bytes())
    data[-1] ^= 0xFF
    path.write_bytes(bytes(data))

    assert "grid.pmtiles" in _not_ready(tmp_path, caplog)


@pytest.mark.parametrize(
    "name", ["risk.parquet", "context.gpkg", "tiles/heritage.geojson", "validation.json"]
)
def test_a_listed_file_that_is_missing_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    support.build_world(tmp_path)
    (tmp_path / "build" / name).unlink()

    assert name.rsplit("/", 1)[-1] in _not_ready(tmp_path, caplog)


@pytest.mark.parametrize("name", ["context.gpkg", "tiles/grid.pmtiles", "risk.parquet"])
def test_a_manifest_without_a_needed_file_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    world = support.build_world(tmp_path)
    support.write_manifest(tmp_path, world, [n for n in support.outputs_of(tmp_path) if n != name])

    assert name.rsplit("/", 1)[-1] in _not_ready(tmp_path, caplog)


@pytest.mark.parametrize(
    "content",
    [b"{", b"[]", b'{"analysis_id": "x"}', b"\xff\xfe"],
)
def test_an_unreadable_manifest_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, content: bytes
) -> None:
    support.build_world(tmp_path)
    _corrupt(tmp_path, "manifest.json", content)

    assert "manifest" in _not_ready(tmp_path, caplog)


def test_a_model_of_another_analysis_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = support.build_world(tmp_path)
    model = support.read_json(tmp_path, "risk_model.json")
    model["analysis_id"] = "R1-ffffffffff"
    _corrupt(tmp_path, "risk_model.json", json.dumps(model).encode())
    support.write_manifest(tmp_path, world)

    assert "risk_model.json" in _not_ready(tmp_path, caplog)


def test_a_validation_of_another_analysis_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = support.build_world(tmp_path)
    document = support.read_json(tmp_path, "validation.json")
    document["analysis_id"] = "R1-ffffffffff"
    _corrupt(tmp_path, "validation.json", json.dumps(document).encode())
    support.write_manifest(tmp_path, world)

    assert "validation.json" in _not_ready(tmp_path, caplog)


def test_a_risk_table_in_another_row_order_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    table = pq.read_table(tmp_path / "build" / "risk.parquet")
    _rewrite_table(tmp_path, "risk.parquet", table.take(list(range(table.num_rows))[::-1]))

    assert "순서" in _not_ready(tmp_path, caplog)


def test_a_risk_table_with_fewer_cells_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    table = pq.read_table(tmp_path / "build" / "risk.parquet")
    _rewrite_table(tmp_path, "risk.parquet", table.slice(1))

    assert "격자 수" in _not_ready(tmp_path, caplog)


def test_both_tables_reordered_together_are_still_one_result(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    for name in ("features.parquet", "risk.parquet"):
        table = pq.read_table(tmp_path / "build" / name)
        _rewrite_table(tmp_path, name, table.take(list(range(table.num_rows))[::-1]))

    snapshot = AnalysisStore(tmp_path).current()

    values = support.cell_values(1, 1)
    assert snapshot.cell(support.cell_id(1, 1)).risk_score == np.float32(values["risk_score"])


def test_a_missing_column_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    table = pq.read_table(tmp_path / "build" / "risk.parquet")
    _rewrite_table(tmp_path, "risk.parquet", table.drop_columns(["rule_living"]))

    assert "rule_living" in _not_ready(tmp_path, caplog)


def test_a_broken_parquet_file_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = support.build_world(tmp_path)
    _corrupt(tmp_path, "features.parquet", b"not parquet")
    support.write_manifest(tmp_path, world)

    assert "features.parquet" in _not_ready(tmp_path, caplog)


def test_the_store_does_not_read_data_raw(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    (tmp_path / "raw").write_text("this is not a folder", encoding="utf-8")

    assert AnalysisStore(tmp_path).current().analysis.analysis_id == support.DEFAULT_ID


def test_a_model_without_the_boundary_note_of_factors_is_read(tmp_path: Path) -> None:
    """`environment_factors[].boundary`는 없어도 된다(응답에 넣지 않는 설명이다)."""
    world = support.build_world(tmp_path)
    model = support.read_json(tmp_path, "risk_model.json")
    for item in model["heritage_types"]:
        for factor in item["environment_factors"] or []:
            del factor["boundary"]
    _corrupt(tmp_path, "risk_model.json", json.dumps(model).encode())
    support.write_manifest(tmp_path, world)

    assert AnalysisStore(tmp_path).current().analysis.analysis_id == support.DEFAULT_ID


def test_an_unknown_dominant_type_stops_everything(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    table = pq.read_table(tmp_path / "build" / "risk.parquet")
    column = table.column_names.index("dominant_type")
    changed = table.set_column(
        column, "dominant_type", pa.array(["palace"] * table.num_rows, pa.string())
    )
    _rewrite_table(tmp_path, "risk.parquet", changed)

    assert "dominant_type" in _not_ready(tmp_path, caplog)
