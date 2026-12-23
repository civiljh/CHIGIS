import itertools
import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, read_manifest
from chigis.catalog.quality import QualityCheck
from chigis.ingest.errors import (
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
    SourceRefusedError,
)
from chigis.ingest.khs_attributes import detail_url, fetch_attributes, list_url
from chigis.ingest.khs_boundary import fetch_boundary
from tests.data_support import (
    ENTITY_XML,
    FIXED_NOW,
    HTML_BLOCK_PAGE,
    DetailSpec,
    ListEntry,
    Rig,
    Site,
    World,
    build_world,
    default_sites,
    detail_xml,
    fake_code,
    list_page_xml,
    make_rig,
)

ATTRIBUTES_ID = "khs_heritage_attributes"
INHERITED_AT = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def world() -> World:
    return build_world()


@pytest.fixture
def rig(tmp_path: Path, world: World) -> Iterator[Rig]:
    made = make_rig(tmp_path, world)
    yield made
    made.close()


def folder_of(rig: Rig) -> Path:
    return rig.data_dir / "raw" / ATTRIBUTES_ID


def files_in(folder: Path) -> list[str]:
    if not folder.exists():
        return []
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def prepare(rig: Rig) -> None:
    fetch_boundary(rig.new_run())
    rig.server.seen.clear()


def attributes(rig: Rig) -> dict[str, dict[str, object]]:
    text = (folder_of(rig) / "attributes.json").read_text(encoding="utf-8")
    return json.loads(text)  # type: ignore[no-any-return]


def manifest_of(rig: Rig) -> Manifest:
    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    return manifest


def check(manifest: Manifest, check_id: str) -> QualityCheck:
    return next(entry for entry in manifest.quality if entry.check_id == check_id)


def cache_detail(rig: Rig, code: str, data: bytes) -> Path:
    path = folder_of(rig) / "detail" / f"{code}.xml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (INHERITED_AT.timestamp(), INHERITED_AT.timestamp()))
    return path


def test_urls_are_built_from_the_code_parts() -> None:
    assert list_url(2) == (
        "https://www.khs.go.kr/cha/SearchKindOpenapiList.do"
        "?pageUnit=2500&pageIndex=2&ccbaCtcd=37&ccbaCncl=N"
    )
    assert detail_url("11900000000000137") == (
        "https://www.khs.go.kr/cha/SearchKindOpenapiDt.do"
        "?ccbaKdcd=11&ccbaAsno=9000000000001&ccbaCtcd=37"
    )


def test_requires_the_boundary_first(rig: Rig) -> None:
    with pytest.raises(PrerequisiteError, match="chigis fetch --only khs_designated_boundary"):
        fetch_attributes(rig.new_run())

    assert rig.server.seen == []
    assert files_in(folder_of(rig)) == []


def test_fetch_requests_one_list_and_one_detail_per_boundary_code(rig: Rig, world: World) -> None:
    prepare(rig)

    outcome = fetch_attributes(rig.new_run())

    assert (outcome.state, outcome.record_count, outcome.requests) == ("fetched", 3, 4)
    assert [seen.kind for seen in rig.server.seen] == ["list", "detail", "detail", "detail"]
    assert rig.server.detail_codes() == world.codes
    assert all(seen.user_agent == "geo-data-fetcher/0.1" for seen in rig.server.seen)
    assert files_in(folder_of(rig)) == [
        "attributes.json",
        *[f"detail/{code}.xml" for code in world.codes],
        "downloads.jsonl",
        "list/page-001.xml",
        MANIFEST_FILENAME,
    ]


def test_requests_are_spaced_by_at_least_one_and_a_half_seconds(rig: Rig) -> None:
    prepare(rig)

    fetch_attributes(rig.new_run())

    seen = rig.server.seen
    assert len(seen) == 4
    for earlier, later in itertools.pairwise(seen):
        assert later.start - earlier.end >= 1.5 - 1e-9
    assert rig.clock.sleeps.count(1.5) == 3


def test_attribute_records_hold_type_era_and_flags_without_trusting_coordinates(
    rig: Rig, world: World
) -> None:
    prepare(rig)
    fetch_attributes(rig.new_run())

    data = attributes(rig)

    assert list(data) == world.codes
    assert data[world.codes[0]] == {
        "name": "시험용 유산 1",
        "designation_name": "국보",
        "category_major": "유적건조물",
        "category_mid": "종교신앙",
        "category_minor": "불교",
        "category_detail": "탑",
        "era": "시험용 시대",
        "address": "경북 경주시 시험로 1",
        "designated_on": "1962-12-20",
        "relocated": False,
        "source_updated_at": "2025-12-15T10:00:00",
        "api_lon": 129.2,
        "api_lat": 35.8,
    }
    assert data[world.codes[1]]["relocated"] is True
    assert data[world.codes[2]]["source_updated_at"] == "2025-12-17T10:00:00"
    assert "시험용 유산 1" in (folder_of(rig) / "attributes.json").read_text(encoding="utf-8")


def test_manifest_records_files_inputs_and_quality(rig: Rig, world: World) -> None:
    prepare(rig)
    fetch_attributes(rig.new_run())

    manifest = manifest_of(rig)

    assert (manifest.record_count, manifest.counts, manifest.retrieved_at) == (
        3,
        {"records": 3},
        FIXED_NOW,
    )
    assert [entry.path for entry in manifest.files] == [
        "list/page-001.xml",
        *[f"detail/{code}.xml" for code in world.codes],
        "attributes.json",
    ]
    assert {entry.origin for entry in manifest.files[:-1]} == {"downloaded"}
    assert manifest.files[0].url == list_url(1)
    assert manifest.files[1].url == detail_url(world.codes[0])
    assert list(manifest.inputs) == ["khs_designated_boundary.heritage_codes"]
    assert [entry.check_id for entry in manifest.quality] == [
        "not_empty",
        "required_fields",
        "unique_code",
        "code_format",
        "count_change",
        "attribute_join",
    ]
    assert {entry.status for entry in manifest.quality} == {"pass"}
    assert manifest.details["relocated_codes"] == [world.codes[1]]
    assert manifest.details["list_total_count"] == 3
    assert manifest.details["source_updated_at_max"] == "2025-12-17T10:00:00"
    assert any("분석에는 쓰지 않는다" in note for note in manifest.notes)
    assert not any("이어받았다" in note for note in manifest.notes)


def test_second_run_makes_no_request(rig: Rig) -> None:
    prepare(rig)
    fetch_attributes(rig.new_run())
    before = {name: (folder_of(rig) / name).read_bytes() for name in files_in(folder_of(rig))}
    rig.server.seen.clear()

    outcome = fetch_attributes(rig.new_run())

    assert outcome.state == "skipped"
    assert rig.server.seen == []
    assert {n: (folder_of(rig) / n).read_bytes() for n in files_in(folder_of(rig))} == before


def test_force_requests_only_the_list_again_and_keeps_detail_files(rig: Rig) -> None:
    prepare(rig)
    fetch_attributes(rig.new_run())
    rig.server.seen.clear()

    outcome = fetch_attributes(rig.new_run(force=True))

    assert outcome.requests == 1
    assert [seen.kind for seen in rig.server.seen] == ["list"]


def test_details_received_before_this_tool_existed_are_reused_and_marked_inherited(
    rig: Rig, world: World
) -> None:
    prepare(rig)
    cache_detail(rig, world.codes[0], world.details[world.codes[0]])
    cache_detail(rig, world.codes[1], world.details[world.codes[1]])

    outcome = fetch_attributes(rig.new_run())

    assert outcome.requests == 2
    assert rig.server.detail_codes() == [world.codes[2]]
    manifest = manifest_of(rig)
    by_path = {entry.path: entry for entry in manifest.files}
    for code in world.codes[:2]:
        inherited = by_path[f"detail/{code}.xml"]
        assert (inherited.origin, inherited.retrieved_at) == ("inherited", INHERITED_AT)
        assert inherited.url == detail_url(code)
    assert by_path[f"detail/{world.codes[2]}.xml"].origin == "downloaded"
    assert any("2건은" in note and "이어받았다" in note for note in manifest.notes)
    assert manifest.retrieved_at == FIXED_NOW


def test_cached_details_outside_the_boundary_are_ignored(rig: Rig, world: World) -> None:
    prepare(rig)
    stray = fake_code("13", 77)
    cache_detail(rig, stray, detail_xml(DetailSpec(stray)))

    fetch_attributes(rig.new_run())

    assert stray not in attributes(rig)
    assert f"detail/{stray}.xml" not in [entry.path for entry in manifest_of(rig).files]
    assert stray not in rig.server.detail_codes()


def test_refusal_stops_at_once_and_keeps_what_was_received(rig: Rig, world: World) -> None:
    prepare(rig)
    rig.server.refuse_from = 3  # 목록, 첫 상세는 받고 두 번째 상세에서 거부
    context = rig.new_run()

    with pytest.raises(SourceRefusedError) as caught:
        fetch_attributes(context)

    assert len(rig.server.seen) == 3
    assert context.stats.saved_files == 2
    assert caught.value.host == "www.khs.go.kr"
    assert files_in(folder_of(rig)) == [
        f"detail/{world.codes[0]}.xml",
        "downloads.jsonl",
        "list/page-001.xml",
    ]


@pytest.mark.parametrize("style", ["429", "403", "connect", "read", "remote_protocol"])
def test_every_kind_of_refusal_ends_the_run_without_retry(rig: Rig, style: str) -> None:
    prepare(rig)
    rig.server.refuse_from = 2
    rig.server.refusal_style = style  # type: ignore[assignment]

    with pytest.raises(SourceRefusedError):
        fetch_attributes(rig.new_run())

    assert len(rig.server.seen) == 2
    assert rig.clock.sleeps.count(10.0) == 0


def test_next_run_continues_with_only_the_missing_details(rig: Rig, world: World) -> None:
    prepare(rig)
    rig.server.refuse_from = 3
    with pytest.raises(SourceRefusedError):
        fetch_attributes(rig.new_run())
    rig.server.refuse_from = None
    already = len(rig.server.seen)

    outcome = fetch_attributes(rig.new_run())

    second_run = rig.server.seen[already:]
    assert [seen.kind for seen in second_run] == ["detail", "detail"]
    assert [seen.code for seen in second_run] == world.codes[1:]
    assert outcome.requests == 2
    assert len(rig.server.of_kind("list")) == 1
    assert manifest_of(rig).record_count == 3
    assert {entry.origin for entry in manifest_of(rig).files[:-1]} == {"downloaded"}


@pytest.mark.parametrize(
    "bad",
    [ENTITY_XML, HTML_BLOCK_PAGE, b"", b"<result><ccbaKdcd>11"],
    ids=["entity", "html", "empty", "truncated"],
)
def test_invalid_detail_response_is_not_stored_and_stops_the_run(
    rig: Rig, world: World, bad: bytes
) -> None:
    prepare(rig)
    rig.server.details[world.codes[1]] = bad

    with pytest.raises(InvalidDownloadError):
        fetch_attributes(rig.new_run())

    assert rig.server.detail_codes() == world.codes[:2]
    stored = files_in(folder_of(rig))
    assert f"detail/{world.codes[0]}.xml" in stored
    assert f"detail/{world.codes[1]}.xml" not in stored
    assert not any(name.endswith(".part") for name in stored)
    assert MANIFEST_FILENAME not in stored


def test_response_for_a_different_heritage_is_rejected(rig: Rig, world: World) -> None:
    prepare(rig)
    other = fake_code("13", 42)
    rig.server.details[world.codes[0]] = detail_xml(DetailSpec(world.codes[0], report_code=other))

    with pytest.raises(InvalidDownloadError, match="유산 코드가 요청"):
        fetch_attributes(rig.new_run())

    assert f"detail/{world.codes[0]}.xml" not in files_in(folder_of(rig))


def test_stored_file_that_cannot_be_used_is_set_aside_and_requested_again(
    rig: Rig, world: World
) -> None:
    prepare(rig)
    broken = cache_detail(rig, world.codes[0], ENTITY_XML)

    fetch_attributes(rig.new_run())

    assert broken.read_bytes() == world.details[world.codes[0]]
    assert broken.with_name(broken.name + ".invalid").read_bytes() == ENTITY_XML
    assert rig.server.detail_codes()[0] == world.codes[0]
    assert any("다시 받습니다" in warning for warning in rig.reporter.warnings)


def test_response_without_an_item_means_no_attributes_and_is_not_requested_again(
    rig: Rig, world: World
) -> None:
    prepare(rig)
    rig.server.details[world.codes[2]] = detail_xml(DetailSpec(world.codes[2], with_item=False))

    outcome = fetch_attributes(rig.new_run())

    assert outcome.record_count == 2
    assert world.codes[2] not in attributes(rig)
    manifest = manifest_of(rig)
    assert manifest.details["codes_without_item"] == [world.codes[2]]
    join = check(manifest, "attribute_join")
    assert (join.status, join.items) == ("warn", [world.codes[2]])
    rig.server.seen.clear()
    fetch_attributes(rig.new_run(force=True))
    assert rig.server.detail_codes() == []


def test_all_responses_empty_fails_and_writes_no_result(rig: Rig, world: World) -> None:
    prepare(rig)
    for code in world.codes:
        rig.server.details[code] = detail_xml(DetailSpec(code, with_item=False))

    with pytest.raises(QualityFailedError) as caught:
        fetch_attributes(rig.new_run())

    assert [c.check_id for c in caught.value.checks if c.status == "fail"] == ["not_empty"]
    stored = files_in(folder_of(rig))
    assert "attributes.json" not in stored
    assert MANIFEST_FILENAME not in stored


def test_zero_coordinates_are_stored_as_null_and_counted(rig: Rig, world: World) -> None:
    prepare(rig)
    rig.server.details[world.codes[0]] = detail_xml(DetailSpec(world.codes[0], lon="0", lat="0"))
    rig.server.details[world.codes[1]] = detail_xml(
        DetailSpec(world.codes[1], lon="", lat="", address="경북 경주시 시험로 2")
    )

    fetch_attributes(rig.new_run())

    data = attributes(rig)
    assert [data[c]["api_lon"] for c in world.codes[:2]] == [None, None]
    assert [data[c]["api_lat"] for c in world.codes[:2]] == [None, None]
    assert data[world.codes[2]]["api_lon"] == 129.2
    assert manifest_of(rig).details["zero_coordinate_count"] == 1


def test_unparsable_designation_date_becomes_null_and_is_listed(rig: Rig, world: World) -> None:
    prepare(rig)
    rig.server.details[world.codes[0]] = detail_xml(
        DetailSpec(world.codes[0], designated_on="20201345")
    )
    rig.server.details[world.codes[1]] = detail_xml(
        DetailSpec(world.codes[1], designated_on=None, address="경북 경주시 시험로 2")
    )

    fetch_attributes(rig.new_run())

    data = attributes(rig)
    assert data[world.codes[0]]["designated_on"] is None
    assert data[world.codes[1]]["designated_on"] is None
    assert manifest_of(rig).details["invalid_designated_on"] == [world.codes[0]]
    assert check(manifest_of(rig), "required_fields").status == "warn"


def test_list_is_followed_across_pages_and_other_cities_are_ignored(tmp_path: Path) -> None:
    extras = [
        ListEntry(fake_code("13", 8), city="경주시"),
        ListEntry(fake_code("13", 9), city="시험시"),
    ]
    world = build_world(extra_list_entries=extras, page_size=2)
    rig = make_rig(tmp_path, world)
    try:
        prepare(rig)

        fetch_attributes(rig.new_run())

        assert [seen.query["pageIndex"] for seen in rig.server.of_kind("list")] == ["1", "2", "3"]
        assert {"list/page-001.xml", "list/page-002.xml", "list/page-003.xml"} <= set(
            files_in(folder_of(rig))
        )
        assert all(attributes(rig)[code]["source_updated_at"] for code in world.codes)
        details = manifest_of(rig).details
        assert (details["list_total_count"], details["list_city_count"]) == (5, 4)
        assert details["boundary_code_count"] == 3
        assert rig.server.detail_codes() == world.codes
    finally:
        rig.close()


def test_incomplete_list_is_rejected(tmp_path: Path) -> None:
    world = build_world()
    pages = [
        list_page_xml([ListEntry(world.codes[0])], total=10, page=1),
        list_page_xml([], total=10, page=2),
    ]
    rig = make_rig(tmp_path, world)
    try:
        prepare(rig)
        rig.server.list_pages = pages

        with pytest.raises(InvalidDownloadError, match="끝까지 받지 못했습니다"):
            fetch_attributes(rig.new_run())

        assert rig.server.detail_codes() == []
    finally:
        rig.close()


def test_list_with_entity_declaration_is_rejected_and_not_stored(rig: Rig) -> None:
    prepare(rig)
    rig.server.list_pages = [ENTITY_XML]

    with pytest.raises(InvalidDownloadError):
        fetch_attributes(rig.new_run())

    assert files_in(folder_of(rig)) == []


def test_duplicate_list_entries_keep_the_latest_update_time(tmp_path: Path) -> None:
    world = build_world()
    later = ListEntry(world.codes[0], reg_dt="2026-01-01 00:00:00")
    rig = make_rig(tmp_path, build_world(extra_list_entries=[later]))
    try:
        prepare(rig)

        fetch_attributes(rig.new_run())

        assert attributes(rig)[world.codes[0]]["source_updated_at"] == "2026-01-01T00:00:00"
        assert check(manifest_of(rig), "unique_code").status == "warn"
    finally:
        rig.close()


def test_changed_boundary_makes_the_next_run_fetch_only_the_new_code(tmp_path: Path) -> None:
    sites = default_sites()
    world = build_world(sites)
    rig = make_rig(tmp_path, world)
    try:
        prepare(rig)
        fetch_attributes(rig.new_run())
        added = Site(
            fake_code("13", 5), "시험용 사적 라", "시도지정유산", "13", "사적", x=1_154_400.0
        )
        bigger = build_world([*sites, added])
        rig.server.boundary_zip = bigger.boundary_zip
        rig.server.details.update(bigger.details)
        fetch_boundary(rig.new_run(force=True))
        rig.server.seen.clear()

        outcome = fetch_attributes(rig.new_run())

        assert rig.server.detail_codes() == [added.code]
        assert [seen.kind for seen in rig.server.seen] == ["detail"]
        assert (outcome.state, outcome.record_count) == ("fetched", 4)
    finally:
        rig.close()


def test_unreadable_boundary_file_stops_before_any_request(rig: Rig) -> None:
    prepare(rig)
    (rig.data_dir / "raw" / "khs_designated_boundary" / "boundary.gpkg").write_bytes(b"not a gpkg")

    with pytest.raises(PrerequisiteError, match="읽을 수 없습니다"):
        fetch_attributes(rig.new_run())

    assert rig.server.seen == []
