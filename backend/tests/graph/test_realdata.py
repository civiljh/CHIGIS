"""실제 자료(data/)로 만들어 형식과 최소 기준을 본다. 자료가 없으면 건너뛴다.

`data/graph`는 쓰지 않고 임시 폴더에 쓴다. 데이터베이스는 쓰지 않는다.
"""

from datetime import date
from pathlib import Path

import pytest

from chigis.graph.__main__ import write_document
from chigis.graph.build import build_document
from chigis.graph.dictionary import load_dictionary
from chigis.graph.result import DIRNAME, DOCUMENT_NAME, GraphDocument

pytestmark = pytest.mark.realdata

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
REQUIRED = (
    DATA_DIR / "build" / "manifest.json",
    DATA_DIR / "build" / "context.gpkg",
    DATA_DIR / "raw" / "khs_heritage_attributes" / "attributes.json",
)


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> GraphDocument:
    missing = [str(path) for path in REQUIRED if not path.is_file()]
    if missing:
        pytest.skip("실제 자료가 없어 건너뜁니다: " + ", ".join(missing))
    folder = tmp_path_factory.mktemp("real-graph")
    made = build_document(DATA_DIR, database_url=None, created_at=date(2026, 12, 24))
    write_document(folder, made)
    return GraphDocument.model_validate_json((folder / DIRNAME / DOCUMENT_NAME).read_bytes())


def test_every_evidence_points_at_a_name_in_its_sentence(document: GraphDocument) -> None:
    forms = {e.id: {f.text for f in e.forms} for e in load_dictionary()[0].entities}
    codes = {h.code for h in document.heritage}
    for mention in document.mentions:
        assert mention.heritage in codes
        for o in mention.occurrences:
            sentence = document.sentences[mention.heritage][o.sentence]
            assert sentence[o.start : o.end] in forms[mention.entity]
    assert {r.a for r in document.relations} | {r.b for r in document.relations} <= codes


def test_enough_names_are_linked_and_regnal_years_mostly_fit(document: GraphDocument) -> None:
    summary = document.summary

    assert summary.regnal_checked >= 100
    assert summary.regnal_mismatched <= 0.05 * summary.regnal_checked
    assert len({m.heritage for m in document.mentions}) >= 100
