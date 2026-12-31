"""`chigis build`: 인공 자료로 전 과정을 돌려 산출물, 재현성, 실패 처리를 확인한다.

모든 입력은 시험용으로 지어낸 것이다(tests/geo/synthetic.py의 지형과 tests/risk/synthetic.py의
유산). 지도 자료의 내용은 tests/mapdata에서 확인한다.
"""

import json
import shutil
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely

from chigis import pipeline
from chigis.api.health import is_data_ready
from chigis.catalog.manifest import sha256_of
from chigis.cli import main
from chigis.geo import build as geo_build
from chigis.geo.features import FEATURE_DEFINITIONS, FeatureStatus
from chigis.mapdata import __main__ as map_cli
from chigis.mapdata.build import MAP_OUTPUTS
from chigis.region import active
from chigis.risk import document
from chigis.risk.analysis import RiskOptions, analysis_id
from chigis.risk.errors import OutputCheckError, RiskInputError
from chigis.risk.inputs import load_inputs, missing_files
from chigis.risk.levels import CONFIDENCE, RISK, UNCERTAINTY, levels_of
from chigis.risk.outputs import check_risk_table
from chigis.risk.params import CITY_DEDUCTIONS
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn

COUNTS = {"tomb": 34, "buddhist": 6, "fortress": 3, "living": 30}
FAST = RiskOptions(uncertainty_runs=5, jobs=1)
ANALYSIS_OUTPUTS = (
    "features.parquet",
    "excluded_cells.parquet",
    "features.json",
    "risk.parquet",
    "risk_model.json",
    "validation.json",
)
OUTPUTS = (*ANALYSIS_OUTPUTS, *MAP_OUTPUTS)
# context.gpkg는 저장 시각이 남아 바이트 대신 내용을 비교한다.
DETERMINISTIC = (
    "risk.parquet",
    "risk_model.json",
    "validation.json",
    *(name for name in MAP_OUTPUTS if name != "context.gpkg"),
)


def make_data_dir(root: Path) -> Path:
    """geo의 인공 지형 위에 유산 73건을 흩어 놓은 data 폴더."""
    raw = geo_syn.make_raw_dir(root / "raw").root
    zones, attributes = risk_syn.layout(COUNTS, width=20, height=10)
    risk_syn.write_boundary(raw / "khs_designated_boundary" / "boundary.gpkg", zones)
    risk_syn.write_attributes(raw / "khs_heritage_attributes" / "attributes.json", attributes)
    return root


def quiet(line: str) -> None:
    del line


def build_files(data_dir: Path) -> dict[str, bytes]:
    """build 폴더의 모든 파일(하위 폴더 포함)."""
    folder = data_dir / "build"
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def assert_same_context(first: Path, second: Path) -> None:
    for layer in ("boundary", "heritage"):
        a = gpd.read_file(first / "build" / "context.gpkg", layer=layer)
        b = gpd.read_file(second / "build" / "context.gpkg", layer=layer)
        assert a.drop(columns="geometry").equals(b.drop(columns="geometry"))
        assert shapely.equals_exact(a.geometry, b.geometry, tolerance=0).all()


def build(data_dir: Path, options: RiskOptions = FAST) -> dict[str, Any]:
    return pipeline.run_build(data_dir, options, quiet)


def read_json(data_dir: Path, name: str) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads((data_dir / "build" / name).read_text(encoding="utf-8"))
    return payload


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[str]]:
    data_dir = make_data_dir(tmp_path_factory.mktemp("pipeline"))
    lines: list[str] = []
    pipeline.run_build(data_dir, FAST, lines.append)
    return data_dir, lines


@pytest.fixture
def copied(built: tuple[Path, list[str]], tmp_path: Path) -> Path:
    """시험에서 바꿔도 되는 사본."""
    return Path(shutil.copytree(built[0], tmp_path / "data"))


# --- 산출물 -------------------------------------------------------------------------------------


def test_build_writes_every_output_and_a_matching_manifest(built: tuple[Path, list[str]]) -> None:
    data_dir, lines = built
    manifest = read_json(data_dir, "manifest.json")

    assert sorted(build_files(data_dir)) == sorted([*OUTPUTS, "manifest.json"])
    assert sorted(manifest["outputs"]) == sorted(OUTPUTS)
    for name, entry in manifest["outputs"].items():
        path = data_dir / "build" / name
        assert entry == {"sha256": sha256_of(path), "size_bytes": path.stat().st_size}
    assert manifest["analysis_id"].startswith("R1-")
    assert len(manifest["analysis_id"]) == 13
    assert manifest["model_version"] == "risk-1.0"
    assert manifest["feature_set_version"] == "features-1.0"
    assert manifest["data_status"] == "experimental"
    assert set(manifest["inputs"]) == {
        "khs_designated_boundary",
        "khs_heritage_attributes",
        "osm_gyeongju",
        "cop_dem_glo30",
        "esa_worldcover_2021",
    }
    assert manifest["inputs"]["cop_dem_glo30"]["retrieved_at"] is None  # 수집 기록이 없으면 null
    assert set(manifest["inputs"]["osm_gyeongju"]["files"]) == {"boundary.gpkg", "waterways.gpkg"}
    assert is_data_ready(data_dir)
    assert [line for line in lines if line.startswith("[") and "끝" in line]
    assert any("불확실성 5/5회" in line for line in lines)


def test_risk_table_has_separate_metrics_and_consistent_levels(
    built: tuple[Path, list[str]],
) -> None:
    data_dir, _ = built
    build_dir = data_dir / "build"
    table = pq.read_table(build_dir / "risk.parquet").to_pandas()
    features = pq.read_table(build_dir / "features.parquet").to_pandas()

    assert table.cell_id.tolist() == features.cell_id.tolist()
    for metric in (RISK, CONFIDENCE, UNCERTAINTY):
        values = table[metric.column].to_numpy()
        assert values.dtype == np.float32
        assert np.array_equal(table[metric.level_column], levels_of(values, metric.bounds))
    assert not np.array_equal(table.risk_score, table.data_confidence)
    assert not np.array_equal(table.risk_score, table.prediction_uncertainty)
    assert np.array_equal(
        table.environment_level, levels_of(table.environment_score.to_numpy(), RISK.bounds)
    )
    nearest = table[[f"nearest_{k}_m" for k in ("tomb", "buddhist", "fortress", "living")]]
    assert np.array_equal(nearest.min(axis=1), table.nearest_site_m)
    # 감점의 합은 100 − 신뢰도와 정확히 같다(시 전체 감점 30점 포함).
    tenths = sum(
        np.rint(table[name].to_numpy(np.float64) * 10)
        for name in ("deduct_tree", "deduct_built", "deduct_distance")
    )
    assert np.array_equal(tenths + 300, 1000 - np.rint(table.data_confidence.to_numpy() * 10.0))


def test_components_follow_the_sample_size(built: tuple[Path, list[str]]) -> None:
    data_dir, _ = built
    model = read_json(data_dir, "risk_model.json")
    table = pq.read_table(data_dir / "build" / "risk.parquet")
    types = {item["key"]: item for item in model["heritage_types"]}

    assert types["tomb"]["site_count"] >= 20
    assert types["living"]["site_count"] >= 20
    assert types["fortress"]["components"] == ["proximity"]
    assert types["fortress"]["small_sample"] is True
    assert types["fortress"]["environment_factors"] is None
    assert types["living"]["components"] == ["environment", "proximity", "rule"]
    assert sum(item["weight"] for item in types.values()) == pytest.approx(1.0, abs=1e-5)
    columns = set(table.column_names)
    for key, item in types.items():
        for component, prefix in (("environment", "env"), ("proximity", "prox"), ("rule", "rule")):
            assert (f"{prefix}_{key}" in columns) == (component in item["components"])
    for factor in types["tomb"]["environment_factors"]:
        assert sum(b["area_percent"] for b in factor["bins"]) == pytest.approx(100, abs=1e-4)
        assert sum(b["site_percent"] for b in factor["bins"]) == pytest.approx(100, abs=1e-4)
        assert factor["bins"][0]["range_min"] is None
        assert factor["bins"][-1]["range_max"] is None


def test_model_document_carries_what_the_api_needs(built: tuple[Path, list[str]]) -> None:
    data_dir, _ = built
    model = read_json(data_dir, "risk_model.json")
    validation = read_json(data_dir, "validation.json")
    manifest = read_json(data_dir, "manifest.json")

    assert model["analysis_id"] == validation["analysis_id"] == manifest["analysis_id"]
    assert [m["key"] for m in model["metrics"]] == ["risk", "confidence", "uncertainty"]
    assert all(len(m["classes"]) == 5 for m in model["metrics"])
    assert model["environment"]["is_metric"] is False
    assert model["environment"]["column"] == "environment_score"
    assert model["grid"]["cell_count"] == manifest["cell_count"]
    assert model["study_area"]["name"] == "경주시"
    assert model["study_area"]["land_area_m2"] == manifest["cell_count"] * 10_000
    west, south, east, north = model["study_area"]["bounds"]
    assert 128 < west < east < 131
    assert 34 < south < north < 37
    assert [d["key"] for d in model["confidence"]["city_deductions"]] == [
        "survey_history",
        "geology",
        "history_map",
    ]
    assert [d["key"] for d in model["confidence"]["cell_deductions"]] == [
        "tree",
        "built",
        "distance",
    ]
    assert [t["key"] for t in model["terrain"]] == [
        "elevation_m",
        "slope_deg",
        "relief_500m",
        "dist_water_m",
    ]
    missing = [d.name for d in FEATURE_DEFINITIONS if d.status is FeatureStatus.MISSING]
    assert [m["key"] for m in model["missing_inputs"]] == missing
    assert [f["feature"] for f in model["rule"]["features"]] == [
        "elevation_m",
        "slope_deg",
        "dist_water_m",
    ]
    assert len(model["sites"]) == sum(COUNTS.values())
    assert {s["code"] for s in model["sites"] if s["used"]} <= {s["code"] for s in model["sites"]}
    assert all(s["designated_year"] is not None for s in model["sites"])
    assert any("확률" in text for text in model["limitations"])
    assert any("3km" in text for text in model["limitations"])
    assert model["parameters"]["uncertainty"]["runs"] == 5
    assert [c["b"] for c in validation["rank_correlations"]] == [
        "confidence",
        "uncertainty",
        "uncertainty",
        "environment",
    ]


# --- 재현성과 분석 ID ----------------------------------------------------------------------------


def test_same_inputs_give_identical_results_and_id(
    built: tuple[Path, list[str]], tmp_path: Path
) -> None:
    first, _ = built
    second = make_data_dir(tmp_path / "again")
    for item in ("osm_gyeongju", "cop_dem_glo30", "esa_worldcover_2021"):
        shutil.rmtree(second / "raw" / item)
        shutil.copytree(first / "raw" / item, second / "raw" / item)
    for item in ("khs_designated_boundary", "khs_heritage_attributes"):
        shutil.rmtree(second / "raw" / item)
        shutil.copytree(first / "raw" / item, second / "raw" / item)

    manifest = build(second, RiskOptions(uncertainty_runs=5, jobs=2))

    assert manifest["analysis_id"] == read_json(first, "manifest.json")["analysis_id"]
    for name in DETERMINISTIC:
        assert (second / "build" / name).read_bytes() == (first / "build" / name).read_bytes()
    assert_same_context(first, second)


@pytest.mark.parametrize(
    "options",
    [
        RiskOptions(uncertainty_runs=6, jobs=1),
        RiskOptions(uncertainty_runs=5, jobs=1, validate=False),
    ],
)
def test_changed_parameters_change_the_analysis_id(copied: Path, options: RiskOptions) -> None:
    before = read_json(copied, "manifest.json")["analysis_id"]

    assert build(copied, options)["analysis_id"] != before


def test_rewording_the_shown_sentences_does_not_change_the_analysis_id(
    built: tuple[Path, list[str]], copied: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """화면에 보이는 문장만 고치면 같은 분석이다. 문장은 분석 ID에 들어가지 않는다."""
    reworded = tuple((key, "바꾼 감점 이유", points) for key, _, points in CITY_DEDUCTIONS)
    definitions = tuple(replace(d, description="바꾼 피처 설명") for d in FEATURE_DEFINITIONS)
    monkeypatch.setattr(document, "CITY_DEDUCTIONS", reworded)
    monkeypatch.setattr(document, "LIMITATIONS", ("바꾼 한계 문장",))
    monkeypatch.setattr(document, "FEATURE_DEFINITIONS", definitions)
    monkeypatch.setattr(geo_build, "FEATURE_DEFINITIONS", definitions)

    manifest = build(copied)

    assert manifest["analysis_id"] == read_json(built[0], "manifest.json")["analysis_id"]
    # 바꾼 문장이 실제로 산출물에 적혔는지 확인한다(그렇지 않으면 이 시험은 아무것도 보지 않는다).
    model = read_json(copied, "risk_model.json")
    assert model["limitations"] == ["바꾼 한계 문장"]
    assert {d["label"] for d in model["confidence"]["city_deductions"]} == {"바꾼 감점 이유"}
    features = read_json(copied, "features.json")["features"]
    assert {d["description"] for d in features} == {"바꾼 피처 설명"}


def test_analysis_id_depends_on_inputs_and_parameters() -> None:
    base = analysis_id({"a": "1"}, {"x": 1})

    assert base == analysis_id({"a": "1"}, {"x": 1})
    assert base != analysis_id({"a": "2"}, {"x": 1})
    assert base != analysis_id({"a": "1"}, {"x": 2})


def test_skipping_validation_removes_the_old_result(copied: Path) -> None:
    manifest = build(copied, RiskOptions(uncertainty_runs=5, jobs=1, validate=False))

    assert not (copied / "build" / "validation.json").exists()
    assert "validation.json" not in manifest["outputs"]
    assert read_json(copied, "risk_model.json")["rank_correlations"]


# --- 실패 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "stage", ["build_features", "compute_risk", "run_validation", "build_map_data"]
)
def test_a_failure_in_any_stage_leaves_no_manifest(
    copied: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise OutputCheckError("시험용 실패")

    monkeypatch.setattr(pipeline, stage, fail)

    with pytest.raises(OutputCheckError, match="시험용 실패"):
        build(copied)
    assert not (copied / "build" / "manifest.json").exists()
    assert not is_data_ready(copied)


def test_missing_input_stops_before_anything_changes(copied: Path) -> None:
    before = build_files(copied)
    (copied / "raw" / "khs_heritage_attributes" / "attributes.json").unlink()

    with pytest.raises(RiskInputError) as error:
        build(copied)

    assert "attributes.json" in str(error.value)
    assert "uv run chigis fetch --only khs_heritage_attributes" in str(error.value)
    assert build_files(copied) == before
    assert [item.name for item in missing_files(copied / "raw")] == ["attributes.json"]


def test_an_unknown_city_name_stops_before_anything_changes(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    before = build_files(copied)
    assert "manifest.json" in before
    monkeypatch.setattr(active, "_loaded", None)
    monkeypatch.setenv("CHIGIS_REGION", "nowhere")
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))

    assert main(["build"]) == 1

    error = capsys.readouterr().err
    assert "모르는 도시 이름입니다: 'nowhere'" in error
    assert "이전 분석 결과는 그대로 있습니다" in error
    assert build_files(copied) == before


def test_features_built_from_other_files_are_rejected(copied: Path) -> None:
    geo_syn.write_waterways(
        copied / "raw" / "osm_gyeongju" / "waterways.gpkg",
        [("river", geo_syn.default_lines()[0][1])],
    )

    with pytest.raises(RiskInputError, match="바뀌었습니다"):
        load_inputs(copied / "raw", copied / "build")


def table_with(table: pa.Table, name: str, values: np.ndarray) -> pa.Table:
    position = table.column_names.index(name)
    return table.set_column(position, name, pa.array(values, type=table.schema.types[position]))


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("risk_level", lambda v: np.where(v == 1, 2, 1).astype(np.int8), "risk_level"),
        ("environment_level", lambda v: np.where(v == 1, 2, 1).astype(np.int8), "environment"),
        ("deduct_tree", lambda v: (v + 0.1).astype(np.float32), "감점"),
        ("nearest_site_m", lambda v: (v + 1.0).astype(np.float32), "nearest_site_m"),
        ("risk_score", lambda v: np.full(v.shape, np.nan, np.float32), "risk_score"),
        ("data_confidence", lambda v: np.full(v.shape, 101.0, np.float32), "data_confidence"),
    ],
)
def test_output_check_rejects_inconsistent_tables(
    built: tuple[Path, list[str]], name: str, change: Any, message: str
) -> None:
    table = pq.read_table(built[0] / "build" / "risk.parquet")
    cell_ids = table.column("cell_id").to_pylist()
    check_risk_table(table, cell_ids)
    values = table.column(name).to_numpy()

    with pytest.raises(OutputCheckError, match=message):
        check_risk_table(table_with(table, name, change(values)), cell_ids)


def test_output_check_rejects_a_different_row_order(built: tuple[Path, list[str]]) -> None:
    table = pq.read_table(built[0] / "build" / "risk.parquet")

    with pytest.raises(OutputCheckError, match="순서"):
        check_risk_table(table, table.column("cell_id").to_pylist()[::-1])


# --- 지도 자료만 다시 만들기 ----------------------------------------------------------------------


def test_the_map_stage_alone_gives_the_same_tiles_and_keeps_the_creation_time(
    built: tuple[Path, list[str]], copied: Path
) -> None:
    manifest_path = copied / "build" / "manifest.json"
    manifest = read_json(copied, "manifest.json")
    manifest["created_at"] = "2001-02-03T04:05:06Z"  # 다시 만들어도 이어 써야 한다.
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    analysis = {name: build_files(copied)[name] for name in ANALYSIS_OUTPUTS}
    (copied / "build" / "tiles" / "grid.pmtiles").unlink()
    lines: list[str] = []

    result = pipeline.run_map_build(copied, lines.append)

    assert result["created_at"] == "2001-02-03T04:05:06Z"
    assert result["analysis_id"] == manifest["analysis_id"]
    assert sorted(result["outputs"]) == sorted(OUTPUTS)
    assert {name: build_files(copied)[name] for name in ANALYSIS_OUTPUTS} == analysis
    for name in DETERMINISTIC:
        assert (copied / "build" / name).read_bytes() == (built[0] / "build" / name).read_bytes()
    assert_same_context(built[0], copied)
    assert lines[0] == "[1/2] 지도 자료"
    assert lines[-1].startswith("[2/2] manifest 기록 끝")
    assert is_data_ready(copied)


def test_the_map_stage_recovers_a_build_that_stopped_before_the_manifest(copied: Path) -> None:
    (copied / "build" / "manifest.json").unlink()

    result = pipeline.run_map_build(copied, quiet)

    assert sorted(result["outputs"]) == sorted(OUTPUTS)
    assert is_data_ready(copied)


def test_the_map_stage_refuses_an_analysis_file_changed_after_the_manifest(copied: Path) -> None:
    path = copied / "build" / "risk.parquet"
    table = pq.read_table(path)
    values = table.column("risk_score").to_numpy()
    pq.write_table(table_with(table, "risk_score", np.flip(values)), path)
    before = build_files(copied)

    with pytest.raises(RiskInputError, match=r"risk\.parquet"):
        pipeline.run_map_build(copied, quiet)

    assert build_files(copied) == before


def test_the_map_stage_needs_the_analysis_and_its_validation(copied: Path) -> None:
    (copied / "build" / "validation.json").unlink()
    with pytest.raises(RiskInputError, match=r"validation\.json"):
        pipeline.run_map_build(copied, quiet)

    (copied / "build" / "risk_model.json").unlink()
    with pytest.raises(RiskInputError, match=r"분석 결과가 없습니다: risk_model\.json"):
        pipeline.run_map_build(copied, quiet)


def test_the_map_command_reports_the_result_and_failures(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))

    assert map_cli.main([]) == 0
    assert read_json(copied, "manifest.json")["analysis_id"] in capsys.readouterr().out

    (copied / "raw" / "osm_gyeongju" / "boundary.gpkg").unlink()
    assert map_cli.main([]) == 1
    error = capsys.readouterr().err
    assert "boundary.gpkg" in error
    assert "이전 분석 결과는 그대로 있습니다." in error
    assert is_data_ready(copied)


def test_the_map_command_accepts_results_from_raw_files_saved_at_another_time(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """저장 시각만 다른 원자료로 만든 결과는 분석 ID가 같고 지도 단계를 통과한다."""
    before = read_json(copied, "manifest.json")["analysis_id"]
    for path in sorted((copied / "raw").glob("*/*.gpkg")):
        original = sha256_of(path)
        connection = sqlite3.connect(path)
        with connection:  # GeoPackage가 남기는 저장 시각만 바꾼다.
            connection.execute("UPDATE gpkg_contents SET last_change = '2001-02-03T04:05:06.000Z'")
        connection.close()
        assert sha256_of(path) != original

    assert build(copied)["analysis_id"] == before

    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))
    assert map_cli.main([]) == 0
    assert before in capsys.readouterr().out


# --- 명령행 --------------------------------------------------------------------------------------


def test_cli_build_reports_progress_and_result(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))

    assert main(["build", "--uncertainty-runs", "3", "--skip-validation"]) == 0

    output = capsys.readouterr().out
    assert "[1/5] 격자 피처" in output
    assert "[4/5] 지도 자료 끝" in output
    assert "[5/5] manifest 기록 끝" in output
    assert read_json(copied, "manifest.json")["analysis_id"] in output
    assert read_json(copied, "risk_model.json")["parameters"]["uncertainty"]["runs"] == 3


def test_cli_build_explains_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "empty"))

    assert main(["build"]) == 1

    error = capsys.readouterr().err
    assert "입력 파일이 없습니다" in error
    assert "uv run chigis fetch --only" in error
    assert "manifest.json이 없으므로" in error
    assert "이전 분석 결과" not in error


def test_cli_says_the_previous_result_is_kept_when_nothing_changed(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))
    (copied / "raw" / "cop_dem_glo30" / "dem.tif").unlink()

    assert main(["build"]) == 1

    error = capsys.readouterr().err
    assert "이전 분석 결과는 그대로 있습니다." in error
    assert "manifest.json이 없으므로" not in error
    assert is_data_ready(copied)


def test_cli_says_there_is_no_result_after_a_failed_stage(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise OutputCheckError("시험용 실패")

    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))
    monkeypatch.setattr(pipeline, "compute_risk", fail)

    assert main(["build"]) == 1

    error = capsys.readouterr().err
    assert "시험용 실패" in error
    assert "manifest.json이 없으므로" in error
    assert "이전 분석 결과" not in error
    assert not is_data_ready(copied)


@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_cli_rejects_invalid_run_counts(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["build", "--uncertainty-runs", value])

    assert error.value.code == 2
    assert "1 이상의 정수" in capsys.readouterr().err
