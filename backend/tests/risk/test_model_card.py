"""`chigis model-card`: 산출물에서 모델 카드를 만든다. 자료는 모두 지어낸 것이다."""

import copy
import json
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from chigis import cli
from chigis.cli import main
from chigis.geo.build import EXCLUDED_FILE, FEATURES_FILE, METADATA_FILE, build_features
from chigis.risk.analysis import RiskOptions, compute_risk
from chigis.risk.document import model_document, parameters, rank_correlations, score_columns
from chigis.risk.errors import RiskInputError
from chigis.risk.inputs import SOURCE_IDS, load_inputs
from chigis.risk.manifest import write_manifest
from chigis.risk.model_card import (
    CardSources,
    first_difference,
    load_card_sources,
    render_model_card,
)
from chigis.risk.outputs import (
    MODEL_FILE,
    RISK_FILE,
    VALIDATION_FILE,
    json_bytes,
    parquet_bytes,
    risk_table,
    write_files,
)
from chigis.risk.validation import run_validation
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn

COUNTS = {"tomb": 34, "buddhist": 6, "fortress": 3, "living": 30}
SMALL_SAMPLE_NOTE = "표본이 적어 참고만"


def write_catalog(data_dir: Path, dataset_ids: tuple[str, ...]) -> None:
    entries = [
        {
            "dataset_id": dataset_id,
            "title": f"시험용 {dataset_id}",
            "source_org": "시험 기관",
            "source_url": None,
            "license": None,
            "license_status": "unconfirmed",
            "attribution": None,
            "valid_time": None,
            "crs": None,
            "geometry_type": None,
            "record_unit": "건",
            "spatial_resolution": None,
            "data_status": "simulated",
            "sensitive_level": "public",
            "spatial_extent": "시험용 범위",
            "processing_crs": None,
            "processing": "시험용 처리 과정",
            "position_error": None,
            "in_analysis": True,
            "purpose": "시험용 쓰임",
            "exclusion_reason": None,
            "notes": None,
        }
        for dataset_id in dataset_ids
    ]
    path = data_dir / "catalog" / "datasets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {"schema_version": 1, "datasets": entries}
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def build_outputs(data_dir: Path) -> None:
    """`chigis build`의 분석 단계를 같은 함수로 실행한다(지도 단계는 빼고)."""
    raw, build = data_dir / "raw", data_dir / "build"
    build_features(raw, build)
    inputs = load_inputs(raw, build)
    options = RiskOptions(uncertainty_runs=5, jobs=1)
    result = compute_risk(inputs, parameters(options), options)
    model = model_document(inputs, result)
    write_files(
        build,
        {
            RISK_FILE: parquet_bytes(risk_table(inputs.cell_ids, result)),
            MODEL_FILE: json_bytes(model),
        },
    )
    validation = {
        "analysis_id": result.analysis_id,
        **run_validation(result.scoring, result.selection.sites),
        "rank_correlations": rank_correlations(score_columns(result)),
        "rank_correlation_note": "시험용",
    }
    write_files(build, {VALIDATION_FILE: json_bytes(validation)})
    write_manifest(
        build,
        [FEATURES_FILE, EXCLUDED_FILE, METADATA_FILE, RISK_FILE, MODEL_FILE, VALIDATION_FILE],
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("model-card")
    geo_syn.make_raw_dir(data_dir / "raw")
    zones, attributes = risk_syn.layout(COUNTS, width=20, height=10)
    risk_syn.write_boundary(data_dir / "raw" / "khs_designated_boundary" / "boundary.gpkg", zones)
    risk_syn.write_attributes(
        data_dir / "raw" / "khs_heritage_attributes" / "attributes.json", attributes
    )
    build_outputs(data_dir)
    write_catalog(data_dir, SOURCE_IDS)
    return data_dir


@pytest.fixture
def data_dir(built: Path, tmp_path: Path) -> Path:
    return Path(shutil.copytree(built, tmp_path / "data"))


@pytest.fixture(scope="module")
def sources(built: Path) -> CardSources:
    return load_card_sources(built)


@pytest.fixture(scope="module")
def card(sources: CardSources) -> str:
    return render_model_card(sources)


def edited(sources: CardSources) -> CardSources:
    """시험에서 값을 바꿔도 되는 사본."""
    return replace(
        sources,
        model=copy.deepcopy(sources.model),
        validation=copy.deepcopy(sources.validation),
        manifest=copy.deepcopy(sources.manifest),
        features=copy.deepcopy(sources.features),
    )


def section(text: str, heading: str) -> str:
    start = text.index(f"\n{heading}\n")
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def rows_starting_with(text: str, prefix: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith(f"| {prefix}")]


# --- 구성 ---------------------------------------------------------------------------------------


def test_the_card_has_the_same_sections_and_names_the_analysis(
    sources: CardSources, card: str
) -> None:
    headings = [line for line in card.splitlines() if line.startswith("## ")]
    analysis_id = sources.manifest["analysis_id"]

    assert card.startswith("# 모델 카드 — CHIGIS 위험도 지수 `risk-1.0`\n")
    assert [h.split(". ")[0] for h in headings] == [f"## {n}" for n in range(1, 10)]
    assert f"분석 ID `{analysis_id}`" in card
    assert "`experimental`" in card
    assert "유적 발견 확률이 아니다" in card
    assert card.endswith("\n")


def test_the_validation_section_links_the_model_comparison(card: str) -> None:
    line = "기계학습 모델과의 비교는 [MODEL_COMPARISON.md](MODEL_COMPARISON.md)에 있다."

    assert card.count(line) == 1
    start = card.index("\n## 4. 검증")
    assert start < card.index(line) < card.index("\n## 5.")


def test_dataset_titles_come_from_the_catalog(card: str) -> None:
    for dataset_id in SOURCE_IDS:
        assert f"| `{dataset_id}` | 시험용 {dataset_id} |" in card


def test_small_sample_types_and_rule_types_are_named_from_the_results(card: str) -> None:
    # 인공 자료에서는 불교유산(6건)과 성곽·관아(3건)가 20건 미만이다.
    assert "20건 미만이면 환경 유사도를 쓰지 않는다(불교유산, 성곽·관아)." in card
    assert "생활·생산·기타에만)." in card


def test_the_city_deductions_are_not_all_called_missing_data(card: str) -> None:
    # 과거 지도는 화면에서 볼 수 있게 되지만 계산에 넣지 않는다. "없는 자료"라고 하면 어긋난다.
    assert "점에서 시 전체 감점(" in card
    assert "없는 자료의 감점" not in card


def test_the_reproduction_section_explains_what_is_the_same(card: str) -> None:
    text = section(card, "## 9. 재현 방법")

    assert "분석에 쓰는 내용과 매개변수가 같으면 분석 ID" in text
    assert "`risk.parquet`, `validation.json`이 같다" in text
    assert "`risk_model.json`과 `manifest.json`에는 원본 파일의 SHA-256과 수집일" in text
    assert "uv run chigis model-card" in text


# --- 수치는 산출물에서 온다 ----------------------------------------------------------------------


def test_numbers_follow_the_documents(sources: CardSources) -> None:
    changed = edited(sources)
    changed.model["grid"]["cell_count"] = 1234567
    changed.model["parameters"] |= {
        "alpha": 7.0,
        "decay_m": 1500.0,
        "cluster_radius_m": 300.0,
        "min_sample_for_environment": 25,
    }
    changed.model["parameters"]["uncertainty"]["runs"] = 77
    changed.model["parameters"]["uncertainty"]["spread_percentiles"] = [5.0, 80.0]
    changed.model["parameters"]["confidence"] |= {
        "distance_free_m": 500.0,
        "distance_full_m": 2500.0,
    }
    changed.features["processing"]["neighborhood_radius_m"] = 700
    changed.features["land_area_km2"] = 1234.5
    changed.validation["representative_buffer_m"] = 2000
    changed.validation["block_size_m"] = 4000
    changed.validation["bootstrap_runs"] = 3000
    changed.validation["interval_percent"] = 80
    changed.validation["other_buffers"] = [
        dict(item) for item in changed.validation["other_buffers"]
    ]

    text = render_model_card(changed)

    for expected in (
        "1,234,567개",
        "가상 표본 7건",
        "exp(−d ÷ 1.5km)",
        "같은 유형이 300m 안에",
        "25건 미만이면",
        "77번 다시 계산한",
        "상위 20%와 하위 5%",
        "(0.5–2.5km, 최대 20점)",
        "반경 700m 최저점",
        "1,234.5km²",
        "4km 블록을 하나씩 빼기",
        "완충 2km (대표)",
        "3,000번 복원 추출해",
        "80% 범위",
    ):
        assert expected in text, expected


# --- 부호와 빈 값 -------------------------------------------------------------------------------


def differences_of(changed: CardSources, key: str) -> list[dict[str, Any]]:
    found = next(d for d in changed.validation["differences"] if d["key"] == key)
    entries: list[dict[str, Any]] = found["captured"]
    return entries


def test_negative_values_use_the_minus_sign_and_differences_carry_a_sign(
    sources: CardSources,
) -> None:
    changed = edited(sources)
    entries = differences_of(changed, "proximity_only")
    entries[0] |= {"difference": -1.84, "low": -5.5, "high": 2.6}
    entries[1] |= {"difference": 0.04, "low": -0.04, "high": 0.0}
    entries[2] |= {"difference": 9.9, "low": 2.9, "high": 22.2}
    changed.validation["rank_correlations"] = [
        {"a": "risk", "b": "confidence", "spearman": -0.0827},
        {"a": "risk", "b": "uncertainty", "spearman": -0.001},
        {"a": "confidence", "b": "uncertainty", "spearman": 0.7699},
    ]

    text = render_model_card(changed)

    row = rows_starting_with(text, "근접도만 쓴 경우 |")[-1]
    assert row.startswith(
        "| 근접도만 쓴 경우 | −1.8 (−5.5~+2.6) | 0.0 (0.0~0.0) | +9.9 (+2.9~+22.2) |"
    )
    assert "| 위험도 – 데이터 신뢰도 | −0.08 |" in text
    assert "| 위험도 – 예측 불확실성 | 0.00 |" in text
    assert "| 데이터 신뢰도 – 예측 불확실성 | 0.77 |" in text
    assert "-" not in row.replace("---", "")


def test_missing_values_are_shown_as_a_dash(sources: CardSources) -> None:
    changed = edited(sources)
    empty = [
        {"area_percent": percent, "site_percent": None, "low": None, "high": None}
        for percent in (5, 15, 35, 65)
    ]
    year = changed.validation["by_year"][0]
    year["later_apart"] |= {"site_count": 0, "block_count": 0, "full": empty}
    changed.validation["rank_correlations"][0]["spearman"] = None

    text = render_model_card(changed)

    apart = rows_starting_with(section(text, "## 6. 지정 연도 기준 시험"), "1975년까지")[-1]
    assert apart.endswith(f"| 0건 (0블록) | — | — | — | — | {SMALL_SAMPLE_NOTE} |")
    very_low = section(text, "## 6. 지정 연도 기준 시험").split("\n매우 낮음:\n")[1]
    assert rows_starting_with(very_low, "1975년 · 1km 밖 0건 | —")
    assert "| 위험도 – 데이터 신뢰도 | — |" in text


@pytest.mark.parametrize(("sites", "noted"), [(19, True), (20, False)])
def test_rows_with_few_test_sites_are_marked(sources: CardSources, sites: int, noted: bool) -> None:
    changed = edited(sources)
    changed.validation["by_year"][0]["later"]["site_count"] = sites

    text = render_model_card(changed)

    rows = rows_starting_with(section(text, "## 6. 지정 연도 기준 시험"), "1975년")
    later = [row for row in rows if f"{sites}건" in row]
    assert later
    assert all((SMALL_SAMPLE_NOTE in row) == noted for row in later)


# --- 산출물 확인 --------------------------------------------------------------------------------


def rewrite_json(data_dir: Path, name: str, **changes: object) -> None:
    path = data_dir / "build" / name
    document = json.loads(path.read_text(encoding="utf-8")) | changes
    path.write_bytes(json_bytes(document))


@pytest.mark.parametrize("name", ["manifest.json", "risk_model.json", "validation.json"])
def test_documents_from_different_analyses_are_rejected(data_dir: Path, name: str) -> None:
    rewrite_json(data_dir, name, analysis_id="R1-0000000000")

    with pytest.raises(RiskInputError, match="분석 ID가 서로 다릅니다") as error:
        load_card_sources(data_dir)

    assert "R1-0000000000" in str(error.value)
    assert name in str(error.value)


@pytest.mark.parametrize("name", ["features.json", "risk_model.json", "validation.json"])
def test_a_file_that_the_manifest_does_not_record_is_rejected(data_dir: Path, name: str) -> None:
    path = data_dir / "build" / name
    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(RiskInputError, match=name):
        load_card_sources(data_dir)


def test_without_validation_the_reason_is_explained(data_dir: Path) -> None:
    (data_dir / "build" / "validation.json").unlink()

    with pytest.raises(RiskInputError, match=r"validation\.json") as error:
        load_card_sources(data_dir)

    assert "--skip-validation" in str(error.value)


def test_a_dataset_without_a_catalog_title_is_an_error(data_dir: Path) -> None:
    write_catalog(data_dir, SOURCE_IDS[1:])

    with pytest.raises(RiskInputError, match=SOURCE_IDS[0]):
        load_card_sources(data_dir)


# --- 명령 ---------------------------------------------------------------------------------------


@pytest.fixture
def docs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> Path:
    folder = tmp_path / "docs"
    folder.mkdir()
    monkeypatch.setattr(cli, "DOCS_DIR", folder)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data_dir))
    return folder


def test_the_command_writes_the_card_and_check_accepts_it(
    docs: Path, data_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["model-card"]) == 0

    written = (docs / "MODEL_CARD.md").read_bytes()
    assert written == render_model_card(load_card_sources(data_dir)).encode("utf-8")
    assert "R1-" in capsys.readouterr().out
    assert main(["model-card", "--check"]) == 0
    assert (docs / "MODEL_CARD.md").read_bytes() == written


def test_check_reports_the_first_different_line_and_changes_nothing(
    docs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["model-card"]) == 0
    path = docs / "MODEL_CARD.md"
    lines = path.read_text(encoding="utf-8").split("\n")
    lines[2] += " (손으로 고침)"
    lines[5] = "손으로 고친 다른 줄"
    path.write_text("\n".join(lines), encoding="utf-8")
    edited_bytes = path.read_bytes()
    capsys.readouterr()

    assert main(["model-card", "--check"]) == 1

    message = capsys.readouterr().err
    assert "3번째 줄" in message
    assert "(손으로 고침)" in message
    assert "손으로 고친 다른 줄" not in message
    assert path.read_bytes() == edited_bytes


def test_check_without_a_document_fails(docs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["model-card", "--check"]) == 1

    assert "MODEL_CARD.md" in capsys.readouterr().err
    assert not (docs / "MODEL_CARD.md").exists()


def test_without_the_docs_folder_the_command_says_why(
    docs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "DOCS_DIR", docs / "없는 폴더")

    assert main(["model-card"]) == 1

    assert "docs" in capsys.readouterr().err
    assert not (docs / "없는 폴더").exists()


def test_a_command_error_is_reported_in_korean_without_writing(
    docs: Path, data_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (data_dir / "build" / "validation.json").unlink()

    assert main(["model-card"]) == 1

    assert capsys.readouterr().err.startswith("오류: validation.json")
    assert not (docs / "MODEL_CARD.md").exists()


# --- 다른 줄 찾기 -------------------------------------------------------------------------------


def test_first_difference_of_equal_texts_is_none() -> None:
    assert first_difference("가\n나\n", "가\n나\n") is None
    assert first_difference("가\r\n나\r\n", "가\n나\n") is None


@pytest.mark.parametrize(
    ("current", "expected", "line"),
    [
        ("가\n나\n", "가\n다\n", "2번째 줄"),
        ("가\n", "가\n나\n", "2번째 줄"),
        ("가\n나\n", "가\n", "2번째 줄"),
    ],
)
def test_first_difference_names_the_line(current: str, expected: str, line: str) -> None:
    message = first_difference(current, expected)

    assert message is not None
    assert line in message
