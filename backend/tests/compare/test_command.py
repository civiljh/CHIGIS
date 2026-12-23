"""`chigis compare-models`: 만든 파일, `--check`, 멈추는 조건, `chigis build`와의 관계.

`chigis build`로 만든 인공 자료(tests/geo의 지형과 tests/risk의 유산)를 쓴다. 지형이 작아 5km
블록이 하나뿐이라 모델 학습까지 가지 않으며, 학습은 test_evaluate.py에서 확인한다.
"""

import json
import shutil
from pathlib import Path

import pytest

from chigis import cli
from chigis.cli import main
from chigis.compare import command
from chigis.compare.errors import MissingPackagesError
from chigis.compare.models import INSTALL_HINT
from chigis.compare.params import COMPARISON_FILE, DOCUMENT_NAME
from chigis.pipeline import run_build
from chigis.risk.analysis import RiskOptions
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn

COUNTS = {"tomb": 34, "buddhist": 6, "fortress": 3, "living": 30}
FAST = RiskOptions(uncertainty_runs=5, jobs=1)


def quiet(line: str) -> None:
    del line


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("compare-build")
    raw = geo_syn.make_raw_dir(data_dir / "raw").root
    zones, attributes = risk_syn.layout(COUNTS, width=20, height=10)
    risk_syn.write_boundary(raw / "khs_designated_boundary" / "boundary.gpkg", zones)
    risk_syn.write_attributes(raw / "khs_heritage_attributes" / "attributes.json", attributes)
    run_build(data_dir, FAST, quiet)
    return data_dir


@pytest.fixture
def data_dir(built: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    copied = Path(shutil.copytree(built, tmp_path / "data"))
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))
    return copied


@pytest.fixture
def docs_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "docs"
    path.mkdir()
    monkeypatch.setattr(cli, "DOCS_DIR", path)
    return path


def compare() -> int:
    return main(["compare-models", "--jobs", "1"])


def build_files(data_dir: Path) -> dict[str, bytes]:
    folder = data_dir / "build"
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_writes_the_result_and_the_document_and_nothing_else(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = build_files(data_dir)

    assert compare() == 0

    after = build_files(data_dir)
    assert set(after) == {*before, COMPARISON_FILE}
    assert all(after[name] == content for name, content in before.items())
    result = json.loads(after[COMPARISON_FILE])
    manifest = json.loads(before["manifest.json"])
    assert result["analysis_id"] == manifest["analysis_id"]
    document = (docs_dir / DOCUMENT_NAME).read_text(encoding="utf-8")
    assert document.startswith("# 모델 비교")
    assert manifest["analysis_id"] in document
    output = capsys.readouterr().out
    assert "validation.json과 모든 자리에서 같습니다" in output
    assert manifest["analysis_id"] in output
    assert main(["compare-models", "--check"]) == 0


def test_a_rebuild_leaves_the_comparison_alone(data_dir: Path, docs_dir: Path) -> None:
    assert compare() == 0
    written = (data_dir / "build" / COMPARISON_FILE).read_bytes()

    run_build(data_dir, FAST, quiet)

    assert (data_dir / "build" / COMPARISON_FILE).read_bytes() == written


def test_check_finds_the_first_different_line(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert compare() == 0
    path = docs_dir / DOCUMENT_NAME
    path.write_text(
        path.read_text(encoding="utf-8").replace("## 8. 한계", "## 8. 한 계"), encoding="utf-8"
    )
    capsys.readouterr()

    assert main(["compare-models", "--check"]) == 1

    assert "## 8. 한 계" in capsys.readouterr().err
    path.unlink()
    assert main(["compare-models", "--check"]) == 1


def test_check_needs_a_comparison_of_the_current_analysis(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["compare-models", "--check"]) == 1
    assert "uv run chigis compare-models" in capsys.readouterr().err

    assert compare() == 0
    path = data_dir / "build" / COMPARISON_FILE
    result = json.loads(path.read_bytes())
    path.write_text(json.dumps({**result, "analysis_id": "R1-old"}), encoding="utf-8")
    capsys.readouterr()

    assert main(["compare-models", "--check"]) == 1
    assert "R1-old" in capsys.readouterr().err


def test_stops_when_the_packages_are_missing(
    data_dir: Path,
    docs_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def missing() -> dict[str, str]:
        raise MissingPackagesError(
            f"모델 비교에 필요한 패키지를 가져올 수 없습니다. {INSTALL_HINT}"
        )

    monkeypatch.setattr(command, "require_packages", missing)

    assert compare() == 1

    error = capsys.readouterr().err
    assert "`uv sync`" in error
    assert not (data_dir / "build" / COMPARISON_FILE).exists()
    assert not (docs_dir / DOCUMENT_NAME).exists()


def test_stops_when_the_data_is_not_what_the_build_used(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = data_dir / "raw" / "khs_heritage_attributes" / "attributes.json"
    attributes = json.loads(path.read_text(encoding="utf-8"))
    attributes[next(iter(attributes))]["era"] = "바뀐 시대"
    path.write_text(json.dumps(attributes, ensure_ascii=False), encoding="utf-8")

    assert compare() == 1

    error = capsys.readouterr().err
    assert "uv run chigis build" in error
    assert not (data_dir / "build" / COMPARISON_FILE).exists()


def test_stops_without_the_published_validation(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (data_dir / "build" / "validation.json").unlink()

    assert compare() == 1

    assert "--skip-validation" in capsys.readouterr().err


def test_stops_when_the_published_files_do_not_belong_together(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = data_dir / "build" / "validation.json"
    path.write_bytes(path.read_bytes() + b"\n")

    assert compare() == 1

    assert "서로 맞지 않습니다" in capsys.readouterr().err


def test_stops_without_the_docs_folder(
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "DOCS_DIR", tmp_path / "no-docs")

    assert compare() == 1

    assert "docs 폴더가 없습니다" in capsys.readouterr().err
