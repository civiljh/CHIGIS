"""`khs_heritage_descriptions` 수집.

유산과 글은 모두 지어낸 시험용이며 실제 서버에 접속하지 않는다.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.ingest.errors import (
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
    SourceRefusedError,
)
from chigis.ingest.khs_attributes import detail_url, fetch_attributes
from chigis.ingest.khs_boundary import fetch_boundary
from chigis.ingest.khs_descriptions import (
    DESCRIPTIONS_ID,
    clean_text,
    english_url,
    fetch_descriptions,
    mostly_hangul,
)
from tests.data_support import (
    DetailSpec,
    ListEntry,
    Rig,
    World,
    build_world,
    detail_xml,
    fake_code,
    make_rig,
)
from tests.i18n.test_producers import assert_checks_translate

# 경계가 없는 유산(받은 목록에만 있다)과 다른 시의 유산
EXTRA = fake_code("31", 4)
ELSEWHERE = fake_code("11", 5)


def english_spec(code: str, **values: object) -> DetailSpec:
    fields: dict[str, object] = {
        "name": f"Test heritage {code[-6:]}",
        "designation_name": "Test designation",
        "era": "Test era",
        "address": "Test road 1",
        "content": "Test text.",
        "cpno": "9" + code[3:15],
    }
    fields.update(values)
    return DetailSpec(code, **fields)  # type: ignore[arg-type]


def korean_spec(code: str, **values: object) -> DetailSpec:
    fields: dict[str, object] = {"name": "시험용 무형유산", "cpno": "9" + code[3:15]}
    fields.update(values)
    return DetailSpec(code, **fields)  # type: ignore[arg-type]


@dataclass
class Prepared:
    rig: Rig
    world: World

    @property
    def codes(self) -> list[str]:
        """도시(경주시)의 유산 코드."""
        return sorted([*self.world.codes, EXTRA])

    @property
    def folder(self) -> Path:
        return self.rig.data_dir / "raw" / DESCRIPTIONS_ID

    def result(self) -> Any:
        return json.loads((self.folder / "descriptions.json").read_text(encoding="utf-8"))

    def manifest(self) -> Manifest:
        manifest = read_manifest(self.folder / MANIFEST_FILENAME)
        assert manifest is not None
        return manifest

    def requests(self) -> list[tuple[str, str | None]]:
        """설명문 수집이 보낸 요청(속성·경계를 받은 뒤의 것)."""
        return [(seen.kind, seen.code) for seen in self.rig.server.seen[self.before :]]

    before: int = 0


@pytest.fixture
def prepared(tmp_path: Path) -> Iterator[Prepared]:
    world = build_world(extra_list_entries=[ListEntry(EXTRA), ListEntry(ELSEWHERE, city="영천시")])
    rig = make_rig(tmp_path, world)
    server = rig.server
    server.details[EXTRA] = detail_xml(korean_spec(EXTRA, content="시험용 첫 문단\n\n둘째  문단"))
    server.english = {code: detail_xml(english_spec(code)) for code in [*world.codes, EXTRA]}
    fetch_boundary(rig.new_run())
    fetch_attributes(rig.new_run())
    yield Prepared(rig, world, before=len(server.seen))
    rig.close()


def heritages(document: Any) -> dict[str, Any]:
    return {h["code"]: h for h in document["heritages"]}


def test_fetch_builds_one_record_for_each_heritage_of_the_city(prepared: Prepared) -> None:
    outcome = fetch_descriptions(prepared.rig.new_run())

    assert (outcome.state, outcome.record_count, outcome.requests) == ("fetched", 4, 5)
    document = prepared.result()
    assert list(document) == ["schema_version", "city", "heritages"]
    assert (document["schema_version"], document["city"]) == (1, "경주시")
    found = heritages(document)
    assert list(found) == prepared.codes  # 다른 시의 유산은 없다
    for heritage in found.values():
        assert list(heritage) == ["code", "detail_no", "has_boundary", "ko", "en"]
        for language in ("ko", "en"):
            assert list(heritage[language]) == [
                "name",
                "designation_name",
                "era",
                "address",
                "text",
            ]
    assert [found[code]["has_boundary"] for code in prepared.codes] == [True, True, True, False]
    extra = found[EXTRA]
    assert extra["detail_no"] == "9" + EXTRA[3:15]
    assert extra["ko"]["text"] == "시험용 첫 문단\n둘째 문단"
    assert extra["en"]["name"] == f"Test heritage {EXTRA[-6:]}"
    # 경계가 있는 유산의 한국어는 속성 자료가 받아 둔 것을 읽는다.
    first = found[prepared.world.codes[0]]
    assert first["ko"]["text"] == "시험용 설명"
    assert first["ko"]["address"] == "경북 경주시 시험로 1"
    manifest = prepared.manifest()
    assert manifest.record_count == 4
    assert manifest.counts == {"heritages": 4, "korean_texts": 4, "english_texts": 4}
    assert [check.status for check in manifest.quality] == ["pass"] * 7
    assert [entry.path for entry in manifest.files] == [
        f"ko/{EXTRA}.xml",
        *[f"en/{code}.xml" for code in prepared.codes],
        "descriptions.json",
    ]
    assert {entry.origin for entry in manifest.files[:-1]} == {"downloaded"}
    assert manifest.details["shared_korean_details"] == 3
    assert not changed_files(manifest, prepared.folder)
    assert_checks_translate(manifest.quality)


def test_only_the_missing_korean_and_all_english_are_requested(prepared: Prepared) -> None:
    attributes = prepared.rig.data_dir / "raw" / "khs_heritage_attributes"
    before = {path: path.stat().st_mtime_ns for path in attributes.rglob("*") if path.is_file()}

    fetch_descriptions(prepared.rig.new_run())

    requests = prepared.requests()
    assert requests == [("detail", EXTRA)] + [("detail_en", code) for code in prepared.codes]
    seen = prepared.rig.server.seen[prepared.before :]
    assert seen[0].url == detail_url(EXTRA)
    first = prepared.codes[0]
    assert seen[1].url == english_url(first) == f"{detail_url(first)}&lang=en"
    # 남의 폴더에는 아무것도 쓰지 않는다.
    after = {path: path.stat().st_mtime_ns for path in attributes.rglob("*") if path.is_file()}
    assert after == before


def test_a_second_run_sends_nothing_and_a_rebuild_writes_the_same_bytes(
    prepared: Prepared,
) -> None:
    fetch_descriptions(prepared.rig.new_run())
    first = (prepared.folder / "descriptions.json").read_bytes()
    sent = len(prepared.rig.server.seen)

    skipped = fetch_descriptions(prepared.rig.new_run())
    rebuilt = fetch_descriptions(prepared.rig.new_run(force=True))

    assert (skipped.state, rebuilt.state) == ("skipped", "rebuilt")
    assert len(prepared.rig.server.seen) == sent
    assert (prepared.folder / "descriptions.json").read_bytes() == first


def test_a_changed_attribute_response_rebuilds_without_requests(prepared: Prepared) -> None:
    fetch_descriptions(prepared.rig.new_run())
    sent = len(prepared.rig.server.seen)
    code = prepared.world.codes[0]
    detail = prepared.rig.data_dir / "raw" / "khs_heritage_attributes" / "detail" / f"{code}.xml"
    detail.write_bytes(detail_xml(korean_spec(code, content="시험용 바뀐 설명")))

    outcome = fetch_descriptions(prepared.rig.new_run())

    assert outcome.state == "rebuilt"
    assert len(prepared.rig.server.seen) == sent
    assert heritages(prepared.result())[code]["ko"]["text"] == "시험용 바뀐 설명"


def test_a_refused_run_is_resumed_by_the_next_one(prepared: Prepared) -> None:
    prepared.rig.server.refuse_from = prepared.before + 3  # 세 번째 설명문 요청부터 거부

    with pytest.raises(SourceRefusedError):
        fetch_descriptions(prepared.rig.new_run())

    assert not (prepared.folder / "descriptions.json").exists()
    assert not (prepared.folder / MANIFEST_FILENAME).exists()
    assert (prepared.folder / "ko" / f"{EXTRA}.xml").is_file()
    assert (prepared.folder / "en" / f"{prepared.codes[0]}.xml").is_file()
    prepared.rig.server.refuse_from = None
    sent = len(prepared.rig.server.seen)

    outcome = fetch_descriptions(prepared.rig.new_run())

    assert (outcome.state, outcome.requests) == ("fetched", 3)
    later = [(seen.kind, seen.code) for seen in prepared.rig.server.seen[sent:]]
    assert later == [("detail_en", code) for code in prepared.codes[1:]]


def test_a_response_of_another_heritage_is_not_saved(prepared: Prepared) -> None:
    code = prepared.codes[1]
    other = detail_xml(english_spec(code, report_code=fake_code("11", 9)))
    prepared.rig.server.english[code] = other

    with pytest.raises(InvalidDownloadError, match="유산 코드가 요청"):
        fetch_descriptions(prepared.rig.new_run())

    assert not (prepared.folder / "en" / f"{code}.xml").exists()
    assert not (prepared.folder / "descriptions.json").exists()


def test_missing_english_and_korean_are_listed_not_filled(prepared: Prepared) -> None:
    server = prepared.rig.server
    no_item, hangul, mixed, _ = prepared.codes
    server.english[no_item] = detail_xml(english_spec(no_item, with_item=False))
    server.english[hangul] = detail_xml(english_spec(hangul, content="시험용 한글 설명만 있다."))
    server.english[mixed] = detail_xml(english_spec(mixed, content="The 국보 pagoda."))
    server.details[EXTRA] = detail_xml(korean_spec(EXTRA, with_item=False))

    fetch_descriptions(prepared.rig.new_run())

    found = heritages(prepared.result())
    assert found[no_item]["en"] is None
    assert found[hangul]["en"]["text"] is None
    assert found[hangul]["en"]["name"] is not None
    assert found[mixed]["en"]["text"] == "The 국보 pagoda."
    empty = {"name": None, "designation_name": None, "era": None, "address": None, "text": None}
    assert found[EXTRA]["ko"] == empty
    checks = {check.check_id: check for check in prepared.manifest().quality}
    assert (checks["english_text"].status, checks["english_text"].items) == (
        "warn",
        [no_item, hangul],
    )
    assert (checks["korean_text"].status, checks["korean_text"].items) == ("warn", [EXTRA])
    details = prepared.manifest().details
    assert details["codes_without_english_item"] == [no_item]
    assert details["codes_with_english_text_in_hangul"] == [hangul]
    assert details["codes_without_korean_item"] == [EXTRA]
    assert_checks_translate(prepared.manifest().quality)


def test_the_tags_and_entities_that_were_removed_are_counted(prepared: Prepared) -> None:
    code = prepared.codes[0]
    content = "<b>시험</b> 첫 줄&lt;br/&gt;둘째 줄<br />&nbsp; 셋째 &#39;줄&#39; <고려사>"
    prepared.rig.server.english[code] = detail_xml(english_spec(code, content=content))

    fetch_descriptions(prepared.rig.new_run())

    details = prepared.manifest().details
    assert details["removed_tags"] == {"b": 2, "br": 2}
    assert details["replaced_entities"] == 5


@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        ("<b>가</b><br/>나<br>다<BR />라", "가\n나\n다\n라"),
        ("가&lt;br/&gt;&lt;b&gt;나&lt;/b&gt;", "가\n나"),
        ("  가\t\t나　다&nbsp;&nbsp;라 \r\n\r\n 마  ", "가 나 다 라\n마"),
        ("&#39;가&#39; &quot;나&quot; &amp; 다", "'가' \"나\" & 다"),
        ('<p class="x">가</p><span style="a">나</span>', "가\n나"),
        # 태그가 아닌 `<…>`는 그대로 둔다.
        ("널<관(棺)> <장니 천마도>", "널<관(棺)> <장니 천마도>"),
        ("<고려사> 최응현<崔應賢>", "<고려사> 최응현<崔應賢>"),
        ("&lt;포항 냉수리 신라비&gt;", "<포항 냉수리 신라비>"),
        ("see <A Record of Silla> and A&B < 3", "see <A Record of Silla> and A&B < 3"),
        ("   ", None),
        (None, None),
    ],
)
def test_text_is_tidied_without_changing_the_words(raw: str | None, cleaned: str | None) -> None:
    assert clean_text(raw, lines=True).text == cleaned


def test_other_fields_are_one_line() -> None:
    assert clean_text("경북\n  경주시<br>시험로", lines=False).text == "경북 경주시 시험로"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("시험용 글이다.", True),
        ("Silla 신라 text", False),
        ("가나다 ab", True),
        ("가 ab", False),
        ("1234 …", False),
    ],
)
def test_hangul_share_counts_letters_only(text: str, expected: bool) -> None:
    assert mostly_hangul(text) is expected


def test_the_list_and_the_boundary_must_be_downloaded_first(tmp_path: Path) -> None:
    rig = make_rig(tmp_path, build_world())
    fetch_boundary(rig.new_run())
    sent = len(rig.server.seen)

    with pytest.raises(PrerequisiteError, match="chigis fetch --only khs_heritage_attributes"):
        fetch_descriptions(rig.new_run())

    (rig.data_dir / "raw" / "khs_designated_boundary" / "boundary.gpkg").unlink()
    attributes = rig.data_dir / "raw" / "khs_heritage_attributes" / "list"
    attributes.mkdir(parents=True)
    (attributes / "page-001.xml").write_bytes(build_world().list_pages[0])
    with pytest.raises(PrerequisiteError, match="chigis fetch --only khs_designated_boundary"):
        fetch_descriptions(rig.new_run())
    assert len(rig.server.seen) == sent
    rig.close()


def test_a_list_without_city_items_saves_nothing(tmp_path: Path) -> None:
    world = build_world()
    rig = make_rig(tmp_path, world)
    fetch_boundary(rig.new_run())
    folder = rig.data_dir / "raw" / "khs_heritage_attributes" / "list"
    folder.mkdir(parents=True)
    page = build_world(sites=[], extra_list_entries=[ListEntry(ELSEWHERE, city="영천시")])
    (folder / "page-001.xml").write_bytes(page.list_pages[0])

    with pytest.raises(QualityFailedError) as failure:
        fetch_descriptions(rig.new_run())

    assert [c.check_id for c in failure.value.checks if c.status == "fail"] == ["not_empty"]
    assert not (rig.data_dir / "raw" / DESCRIPTIONS_ID / "descriptions.json").exists()
    assert_checks_translate(failure.value.checks)
    rig.close()


def test_an_unreadable_stored_response_is_set_aside_and_downloaded_again(
    prepared: Prepared,
) -> None:
    code = prepared.codes[0]
    stored = prepared.folder / "en" / f"{code}.xml"
    stored.parent.mkdir(parents=True)
    stored.write_bytes(b"<html>not xml")

    fetch_descriptions(prepared.rig.new_run())

    assert stored.with_name(f"{code}.xml.invalid").is_file()
    assert ("detail_en", code) in prepared.requests()


def test_a_server_error_page_stops_without_saving(prepared: Prepared) -> None:
    prepared.rig.server.override = lambda request: httpx.Response(200, content=b"<html/>")

    with pytest.raises(InvalidDownloadError, match="<result>"):
        fetch_descriptions(prepared.rig.new_run())

    assert not list(prepared.folder.rglob("*.xml"))
