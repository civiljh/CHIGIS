"""`python -m chigis.embedding`: 만든 파일, `--check`, 멈추는 조건.

`chigis build`로 만든 인공 자료(tests/geo의 지형과 tests/risk의 유산)에 무작위 임베딩을 더한다.
지형이 작아 5km 블록이 하나뿐이라 분류기는 학습하지 않으며, 학습은 test_evaluate.py에서 확인한다.
"""

import json
import math
import shutil
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest
from chigis.catalog.store import raw_dir
from chigis.embedding import __main__ as command_line
from chigis.embedding.markdown import DOCUMENT_NAME as PAGE_NAME
from chigis.embedding.result import DIRNAME, DOCUMENT_NAME, EmbeddingDocument
from chigis.ingest import aef
from chigis.ingest.files import describe_output_file, write_manifest
from chigis.pipeline import run_build
from chigis.risk.analysis import RiskOptions
from tests.data_support import FIXED_NOW
from tests.embedding.support import write_raster
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn

COUNTS = {"tomb": 34, "buddhist": 6, "fortress": 3, "living": 30}
FAST = RiskOptions(uncertainty_runs=5, jobs=1)


def add_embedding(data_dir: Path) -> None:
    """격자와 둘레 500m를 덮는 무작위 임베딩과 그 받은 기록."""
    table = pq.read_table(data_dir / "build" / "features.parquet")
    east = table["easting"].to_numpy().astype(np.float64)
    north = table["northing"].to_numpy().astype(np.float64)
    x, y = aef.analysis_to_embedding(
        np.concatenate([east, east + 100]), np.concatenate([north, north + 100])
    )
    west = math.floor((x.min() - 600) / 10) * 10
    top = math.ceil((y.max() + 600) / 10) * 10
    width = math.ceil((x.max() + 600 - west) / 10)
    height = math.ceil((top - (y.min() - 600)) / 10)
    coarse = np.random.default_rng(1).integers(
        -127, 128, size=(aef.BAND_COUNT, height // 8 + 1, width // 8 + 1), dtype=np.int8
    )
    values = coarse.repeat(8, axis=1).repeat(8, axis=2)[:, :height, :width]
    folder = raw_dir(data_dir, aef.AEF_ID)
    folder.mkdir(parents=True, exist_ok=True)
    write_raster(folder / aef.OUTPUT_NAME, values, west=west, north=top)
    write_manifest(
        folder / MANIFEST_FILENAME,
        Manifest(
            manifest_version=1,
            dataset_id=aef.AEF_ID,
            retrieved_at=FIXED_NOW,
            record_count=width * height,
            counts={},
            files=[describe_output_file(folder, aef.OUTPUT_NAME)],
            inputs={},
            quality=[],
            notes=[],
            details={},
            tool_version="0.0-test",
        ),
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("embedding-build")
    raw = geo_syn.make_raw_dir(data_dir / "raw").root
    zones, attributes = risk_syn.layout(COUNTS, width=20, height=10)
    risk_syn.write_boundary(raw / "khs_designated_boundary" / "boundary.gpkg", zones)
    risk_syn.write_attributes(raw / "khs_heritage_attributes" / "attributes.json", attributes)
    run_build(data_dir, FAST, lambda line: None)
    add_embedding(data_dir)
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
    monkeypatch.setattr(command_line, "DOCS_DIR", path)
    return path


def run(*arguments: str) -> int:
    return command_line.main(list(arguments))


def build_files(data_dir: Path) -> dict[str, bytes]:
    folder = data_dir / "build"
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_writes_the_result_and_the_page_and_leaves_the_build_alone(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = build_files(data_dir)

    assert run("--jobs", "1") == 0

    assert build_files(data_dir) == before
    result = EmbeddingDocument.model_validate_json(
        (data_dir / DIRNAME / DOCUMENT_NAME).read_bytes()
    )
    manifest = json.loads(before["manifest.json"])
    assert result.analysis_id == manifest["analysis_id"]
    assert result.features.cells == manifest["cell_count"]
    assert result.features.zone_not_excluded_cells >= 0
    assert result.source.file_sha256 != "0" * 64
    page = (docs_dir / PAGE_NAME).read_text(encoding="utf-8")
    assert page.startswith("# 위성 임베딩 비교")
    assert manifest["analysis_id"] in page
    output = capsys.readouterr().out
    assert "validation.json과 모든 자리에서 같습니다" in output
    assert "블록 평가 5/5" in output
    assert run("--check") == 0


def test_check_finds_the_first_different_line(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("--jobs", "1") == 0
    path = docs_dir / PAGE_NAME
    path.write_text(
        path.read_text(encoding="utf-8").replace("## 7. 한계", "## 7. 한 계"), encoding="utf-8"
    )
    capsys.readouterr()

    assert run("--check") == 1

    assert "## 7. 한 계" in capsys.readouterr().err
    path.unlink()
    assert run("--check") == 1


def test_check_needs_a_result_of_the_current_analysis(
    data_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("--check") == 1
    assert "python -m chigis.embedding" in capsys.readouterr().err

    assert run("--jobs", "1") == 0
    path = data_dir / DIRNAME / DOCUMENT_NAME
    result = json.loads(path.read_bytes())
    path.write_text(json.dumps({**result, "analysis_id": "R1-old"}), encoding="utf-8")
    capsys.readouterr()
    assert run("--check") == 1
    assert "R1-old" in capsys.readouterr().err

    path.write_text(json.dumps({**result, "unexpected": 1}), encoding="utf-8")
    assert run("--check") == 1
    assert "unexpected" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("missing", "chigis fetch --only aef_embeddings_2021"),
        ("changed", "받은 기록과 다릅니다"),
        ("zones", "context.gpkg"),
    ],
)
def test_stops_when_an_input_is_not_what_it_should_be(
    data_dir: Path,
    docs_dir: Path,
    capsys: pytest.CaptureFixture[str],
    damage: str,
    message: str,
) -> None:
    folder = raw_dir(data_dir, aef.AEF_ID)
    if damage == "missing":
        (folder / MANIFEST_FILENAME).unlink()
    elif damage == "changed":
        with (folder / aef.OUTPUT_NAME).open("ab") as stream:
            stream.write(b"x")
    else:
        with (data_dir / "build" / "context.gpkg").open("ab") as stream:
            stream.write(b"x")

    assert run("--jobs", "1") == 1

    assert message in capsys.readouterr().err
    assert not (data_dir / DIRNAME).exists()
    assert not (docs_dir / PAGE_NAME).exists()
