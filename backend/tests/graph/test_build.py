"""지어낸 data 폴더로 결과 문서를 만든다. 데이터베이스는 쓰지 않는다."""

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from chigis.graph.build import build_document
from chigis.graph.dictionary import load_dictionary
from chigis.graph.errors import GraphError
from chigis.graph.result import GraphDocument
from chigis.risk.outputs import json_bytes
from tests.graph.data import ANALYSIS_ID, SITES, code, write_data

DAY = date(2026, 12, 24)


def build(data_dir: Path, created_at: date = DAY) -> GraphDocument:
    return build_document(data_dir, database_url=None, created_at=created_at)


def encoded(document: GraphDocument) -> bytes:
    return json_bytes(document.model_dump(mode="json"))


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_data(tmp_path_factory.mktemp("graph") / "data")


@pytest.fixture(scope="module")
def document(data_dir: Path) -> GraphDocument:
    return build(data_dir)


def test_the_header_names_the_inputs_and_the_method(document: GraphDocument) -> None:
    assert (document.schema_version, document.analysis_id) == (1, ANALYSIS_ID)
    assert document.created_at == DAY
    assert document.spatial.model_dump() == {
        "near_distance_m": 500.0,
        "method": "shapely",
        "postgis_version": None,
        "verified": False,
    }
    inputs = document.inputs.model_dump()
    assert inputs.pop("dictionary_version") == 1
    assert all(len(value) == 64 for value in inputs.values())
    assert inputs["dictionary_sha256"] == load_dictionary()[1]


def test_every_site_is_listed_with_a_point_inside_it(document: GraphDocument) -> None:
    assert [h.code for h in document.heritage] == [code(n) for n in range(1, 7)]
    second = document.heritage[1]
    assert (second.name, second.type, second.era, second.relocated) == (
        "경주 시험 석불",
        "buddhist",
        None,
        True,
    )
    for heritage in document.heritage:
        assert 129.0 < heritage.lon < 130.0
        assert 35.5 < heritage.lat < 36.5


def test_names_and_descriptions_are_linked_with_their_evidence(document: GraphDocument) -> None:
    links = {(m.heritage, m.entity): m.via for m in document.mentions}

    assert links == {
        (code(1), "person:선덕여왕"): ["text"],
        (code(1), "person:원효"): ["text"],
        (code(1), "temple:분황사"): ["name"],
        (code(1), "text:삼국유사"): ["text"],
        (code(2), "person:선덕여왕"): ["text"],
        (code(2), "person:원효"): ["text"],
        (code(3), "person:경덕왕"): ["text"],
        (code(3), "person:김대성"): ["text"],
        (code(3), "text:삼국유사"): ["text"],
        (code(4), "person:조선 중종"): ["text"],
        (code(4), "temple:감은사"): ["name"],
        (code(5), "person:설총"): ["name"],
    }
    assert [(m.heritage, m.entity) for m in document.mentions] == sorted(links)
    assert [e.id for e in document.entities] == sorted({entity for _, entity in links})


def test_occurrences_point_at_the_name_in_the_stored_sentence(document: GraphDocument) -> None:
    forms = {e.id: {f.text for f in e.forms} for e in load_dictionary()[0].entities}
    checked = 0
    for mention in document.mentions:
        for occurrence in mention.occurrences:
            sentence = document.sentences[mention.heritage][occurrence.sentence]
            assert sentence[occurrence.start : occurrence.end] in forms[mention.entity]
            checked += 1
        assert bool(mention.occurrences) == ("text" in mention.via)
    assert checked == sum(len(m.occurrences) for m in document.mentions) > 0


def test_only_sentences_used_as_evidence_are_stored(document: GraphDocument) -> None:
    assert document.sentences == {
        code(1): [
            "신라 선덕여왕 3년(634)에 지었다고 적었다.",
            "삼국유사에는 원효가 머물렀다고 한다.",
        ],
        code(2): ["선덕여왕 때의 것이다.", "원효대사의 이야기가 있다."],
        code(3): ["삼국유사에 이 절의 이야기가 있다.", "경덕왕 10년(751) 김대성이 지었다."],
        code(4): ["1545년(중종 1년) 옮겼다."],
    }


def test_regnal_years_are_checked_and_ambiguous_names_counted(document: GraphDocument) -> None:
    checks = {
        (m.heritage, o.regnal_year, o.year, o.ok)
        for m in document.mentions
        for o in m.occurrences
        if o.regnal_year is not None
    }

    assert checks == {
        (code(1), 3, 634, True),
        (code(3), 10, 751, True),
        (code(4), 1, 1545, False),
    }
    assert [a.model_dump() for a in document.summary.ambiguous_names] == [
        {"name": "선덕왕", "count": 1}
    ]


def test_spatial_relations_and_the_summary(document: GraphDocument) -> None:
    relations = [(r.a, r.b, r.kind, r.value) for r in document.relations]

    assert relations == [
        (code(1), code(2), "overlap", 400.0),
        (code(1), code(3), "near", 50.0),
        (code(1), code(4), "near", 190.0),
        (code(2), code(1), "inside", None),
        (code(2), code(3), "near", 120.0),
        (code(2), code(4), "near", 260.0),
        (code(3), code(4), "near", 90.0),
    ]
    assert document.summary.model_dump(exclude={"ambiguous_names"}) == {
        "heritage_count": 6,
        "entity_count": 9,
        "mention_count": 12,
        "relation_count": 7,
        "regnal_checked": 3,
        "regnal_mismatched": 1,
        "heritage_without_mention": 1,
        "heritage_without_relation": 1,
    }
    assert any("위험도" in note for note in document.notes)


def test_the_same_inputs_give_the_same_bytes_except_the_day(data_dir: Path) -> None:
    first, second = encoded(build(data_dir)), encoded(build(data_dir, date(2027, 1, 2)))

    assert first != second
    assert first.replace(b'"2026-12-24"', b'"2027-01-02"') == second


def test_the_file_round_trips_and_holds_no_server_path(
    data_dir: Path, document: GraphDocument
) -> None:
    content = encoded(document)

    assert GraphDocument.model_validate_json(content) == document
    assert str(data_dir).encode() not in content
    assert str(data_dir.parent).encode() not in content
    occurrence = json.loads(content)["mentions"][0]["occurrences"][0]
    assert sorted(occurrence) == ["end", "ok", "regnal_year", "sentence", "start", "year"]


@pytest.mark.parametrize(
    ("missing", "hint"),
    [
        ("build/manifest.json", "uv run chigis build"),
        ("build/context.gpkg", "uv run chigis build"),
        ("raw/khs_heritage_attributes/attributes.json", "chigis fetch --only khs_heritage"),
        (f"raw/khs_heritage_attributes/detail/{code(3)}.xml", "chigis fetch --only khs_heritage"),
    ],
)
def test_a_missing_input_says_what_to_run_first(
    data_dir: Path, tmp_path: Path, missing: str, hint: str
) -> None:
    broken = tmp_path / "data"
    shutil.copytree(data_dir, broken)
    (broken / missing).unlink()

    with pytest.raises(GraphError, match=hint):
        build(broken)


@pytest.mark.parametrize(
    ("changed", "content"),
    [
        ("build/context.gpkg", b"other"),
        ("raw/khs_heritage_attributes/attributes.json", b"{}"),
        (f"raw/khs_heritage_attributes/detail/{code(3)}.xml", b"<result>"),
        (f"raw/khs_heritage_attributes/detail/{code(3)}.xml", b"<result></result>"),
        ("build/manifest.json", b"{}"),
    ],
)
def test_an_input_that_does_not_match_is_refused(
    data_dir: Path, tmp_path: Path, changed: str, content: bytes
) -> None:
    broken = tmp_path / "data"
    shutil.copytree(data_dir, broken)
    (broken / changed).write_bytes(content)

    with pytest.raises(GraphError):
        build(broken)


def test_the_attributes_of_every_site_are_needed(tmp_path: Path) -> None:
    data = write_data(tmp_path / "data")
    attributes = data / "raw" / "khs_heritage_attributes" / "attributes.json"
    document = json.loads(attributes.read_text(encoding="utf-8"))
    del document[code(2)]
    attributes.write_text(json.dumps(document), encoding="utf-8")
    write_manifest_for(data)

    with pytest.raises(GraphError, match="속성이 없습니다"):
        build(data)


def write_manifest_for(data: Path) -> None:
    """바꾼 속성 파일의 해시를 manifest에 다시 적는다."""
    import hashlib

    manifest_path = data / "build" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    attributes = data / "raw" / "khs_heritage_attributes" / "attributes.json"
    digest = hashlib.sha256(attributes.read_bytes()).hexdigest()
    manifest["inputs"]["khs_heritage_attributes"]["files"]["attributes.json"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def test_sites_without_any_text_still_build(tmp_path: Path) -> None:
    data = write_data(tmp_path / "data", SITES[5:])

    document = build(data)

    assert (document.mentions, document.entities, document.relations) == ([], [], [])
    assert document.sentences == {}
    assert document.summary.heritage_without_relation == 1
