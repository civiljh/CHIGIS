"""`chigis check-updates`의 처리. 가짜 서버만 쓴다. 유산·좌표·이름은 모두 시험용 가짜다."""

import json
import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from chigis.catalog.manifest import sha256_of
from chigis.ingest.errors import (
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
    SourceRefusedError,
)
from chigis.ingest.http import PoliteClient
from chigis.ingest.khs_attributes import fetch_attributes
from chigis.ingest.khs_boundary import fetch_boundary
from chigis.ingest.refresh import CheckOutcome, check_updates
from tests.data_support import (
    HTML_BLOCK_PAGE,
    ListEntry,
    RecordingReporter,
    Rig,
    Site,
    build_boundary_zip,
    build_empty_region_zip,
    build_world,
    default_sites,
    fake_code,
    list_page_xml,
    make_rig,
)

C1, C2, C3 = fake_code("11", 1), fake_code("12", 2), fake_code("21", 3)
C4 = fake_code("13", 4)
UNZONED = fake_code("31", 9)  # 경주시 목록에 있지만 경계가 없는 항목(소장 유물 등)
ELSEWHERE = fake_code("31", 10)  # 다른 시의 항목
EXTRA = (ListEntry(UNZONED), ListEntry(ELSEWHERE, city="시험군"))
START = datetime(2026, 12, 20, 9, 0, 0, tzinfo=UTC)

# 시험용 좌표(EPSG:5179의 동 115만, 북 176만 부근)가 글자에 섞여 있는지 본다.
COORDINATE = re.compile(r"(?<![0-9a-f])(1[01][0-9]{5}|17[5-9][0-9]{4})(?![0-9a-f])")


def list_bytes(
    *,
    times: Mapping[str, str] | None = None,
    drop: Collection[str] = (),
    add: Sequence[ListEntry] = (),
    cities: Mapping[str, str] | None = None,
) -> list[bytes]:
    """`build_world`가 만드는 목록(경계의 세 유산 + 두 항목)을 바꿔 만든다."""
    base = [
        ListEntry(C1, reg_dt="2025-12-15 10:00:00"),
        ListEntry(C2, reg_dt="2025-12-16 10:00:00"),
        ListEntry(C3, reg_dt="2025-12-17 10:00:00"),
        *EXTRA,
    ]
    entries = [
        replace(
            entry,
            reg_dt=(times or {}).get(entry.code, entry.reg_dt),
            city=(cities or {}).get(entry.code, entry.city),
        )
        for entry in base
        if entry.code not in drop
    ]
    entries.extend(add)
    return [list_page_xml(entries, total=len(entries))]


def site(code: str) -> Site:
    """시험용 지정구역(기본 세계에서 그 코드의 지정구역)."""
    return next(s for s in default_sites() if s.code == code and s.layer.endswith("유산"))


def sites_with(*changed: Site, drop: Collection[str] = (), add: Sequence[Site] = ()) -> list[Site]:
    """기본 세계에서 지정구역 몇 개를 바꾸고, 빼고, 더한 목록."""
    replacements = {(s.code, s.layer): s for s in changed}
    kept = [replacements.get((s.code, s.layer), s) for s in default_sites() if s.code not in drop]
    return [*kept, *add]


def reshaped(code: str, shape: BaseGeometry) -> Site:
    return replace(site(code), shape=shape)


def new_site(code: str = C4) -> Site:
    return Site(code, "시험용 사적 라", "국가지정유산", "13", "사적", x=1_154_200.0)


def snapshot(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): sha256_of(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


@dataclass
class Now:
    value: datetime = START

    def __call__(self) -> datetime:
        return self.value


@dataclass
class Setup:
    rig: Rig
    now: Now = field(default_factory=Now)
    reporter: RecordingReporter = field(default_factory=RecordingReporter)

    @property
    def data_dir(self) -> Path:
        return self.rig.data_dir

    @property
    def updates(self) -> Path:
        return self.data_dir / "updates"

    def client(self) -> PoliteClient:
        return PoliteClient(
            transport=httpx.MockTransport(self.rig.server),
            clock=self.rig.clock.monotonic,
            sleep=self.rig.clock.sleep,
            now=self.now,
        )

    def check(self, *, again: bool = False) -> CheckOutcome:
        """확인 한 번. 무슨 일이 있어도 `data/raw`는 바이트까지 그대로여야 한다."""
        before = snapshot(self.data_dir / "raw")
        try:
            with self.client() as client:
                return check_updates(self.data_dir, client, self.reporter, "0.0-test", again=again)
        finally:
            assert snapshot(self.data_dir / "raw") == before

    def fetch(self, *, force: bool = False) -> None:
        ctx = self.rig.new_run(force=force)
        fetch_boundary(ctx)
        fetch_attributes(ctx)

    def kinds(self) -> list[str]:
        return [seen.kind for seen in self.rig.server.seen]


@pytest.fixture
def setup(tmp_path: Path) -> Iterator[Setup]:
    """처음 수집을 마친 상태. 서버에 보낸 요청 기록은 비워 둔다."""
    rig = make_rig(tmp_path, build_world(extra_list_entries=EXTRA))
    prepared = Setup(rig)
    prepared.fetch()
    rig.server.seen.clear()
    yield prepared
    rig.close()


def codes(items: Sequence[object]) -> list[str]:
    return [item.heritage_code for item in items]  # type: ignore[attr-defined]


# --- 바뀌지 않음 --------------------------------------------------------------------------------


def test_the_same_data_means_no_changes_after_two_requests(setup: Setup) -> None:
    outcome = setup.check()

    record = outcome.record
    assert not record.changed
    assert not outcome.cached
    assert setup.kinds() == ["boundary", "list"]
    assert record.requests == 2
    assert record.folder == "20261220T090000Z"
    assert record.warnings == []
    assert record.detail_files == []
    folder = setup.updates / record.folder
    assert (folder / "source.zip").read_bytes() == setup.rig.server.boundary_zip
    assert (folder / "list" / "page-001.xml").read_bytes() == setup.rig.server.list_pages[0]
    assert not list(setup.updates.rglob("*.part"))
    stored = json.loads((setup.updates / "latest.json").read_text(encoding="utf-8"))
    assert stored["checked_at"] == "2026-12-20T09:00:00Z"
    assert stored["boundary"]["previous_count"] == stored["boundary"]["current_count"] == 5
    assert stored["listing"]["used_count"] == 3


def test_a_zip_with_another_hash_but_the_same_content_is_not_a_change(setup: Setup) -> None:
    setup.rig.server.boundary_zip = build_boundary_zip(list(reversed(default_sites())))
    stored = setup.data_dir / "raw" / "khs_designated_boundary" / "source.zip"
    assert setup.rig.server.boundary_zip != stored.read_bytes()

    assert not setup.check().record.changed


# --- 경계가 바뀜 --------------------------------------------------------------------------------


def test_added_and_removed_zones_are_reported_by_name_and_code(setup: Setup) -> None:
    setup.rig.server.boundary_zip = build_boundary_zip(sites_with(drop={C3}, add=[new_site()]))
    setup.rig.server.list_pages = list_bytes(add=[ListEntry(C4, reg_dt="2026-01-05 09:00:00")])

    record = setup.check().record

    assert record.changed
    assert [(z.heritage_code, z.zone_kind, z.name) for z in record.boundary.added] == [
        (C4, "designated", "시험용 사적 라")
    ]
    assert [(z.heritage_code, z.name) for z in record.boundary.removed] == [
        (C3, "시험용 시도유형문화유산 다")
    ]
    assert [(i.heritage_code, i.name) for i in record.listing.new_city_items] == [
        (C4, f"시험용 유산 {C4}")
    ]
    assert record.listing.missing == []  # 목록에는 남아 있다
    assert record.detail_files == []  # 새 유산의 상세 응답은 받은 적이 없다
    assert (record.boundary.previous_count, record.boundary.current_count) == (5, 5)


@pytest.mark.parametrize(
    ("width", "length", "changed"),
    [(1 / 64, 64.0, False), (1 / 64, 65.0, True)],
    ids=["exactly 1 m2", "just over"],
)
def test_the_one_square_metre_limit_survives_the_round_trip_through_a_zip(
    setup: Setup, width: float, length: float, changed: bool
) -> None:
    x, y = 1_153_000.0, 1_760_000.0
    grown = unary_union([box(x, y, x + 100, y + 100), box(x + 100, y, x + 100 + width, y + length)])
    setup.rig.server.boundary_zip = build_boundary_zip(sites_with(reshaped(C1, grown)))

    record = setup.check().record

    assert record.changed is changed
    assert codes(record.boundary.reshaped) == ([C1] if changed else [])


def test_a_reshaped_zone_records_areas(setup: Setup) -> None:
    x, y = 1_153_000.0, 1_760_000.0
    setup.rig.server.boundary_zip = build_boundary_zip(
        sites_with(reshaped(C1, box(x, y, x + 100, y + 102)))
    )

    (change,) = setup.check().record.boundary.reshaped

    assert change.zone_kind == "designated"
    assert (change.previous_area_m2, change.current_area_m2) == (10_000.0, 10_200.0)
    assert change.difference_area_m2 == 200.0


def test_renamed_heritage_and_a_new_designation_are_reported(setup: Setup) -> None:
    setup.rig.server.boundary_zip = build_boundary_zip(
        sites_with(
            replace(site(C2), name="시험용 보물 새 이름"),
            replace(site(C3), kind_name="시도기념물"),
        )
    )

    record = setup.check().record

    assert codes(record.boundary.renamed) == [C2, C3]
    first, second = record.boundary.renamed
    assert (first.previous_name, first.current_name) == ("시험용 보물 나", "시험용 보물 새 이름")
    assert second.current_designation_name == "시도기념물"
    # 이름이 바뀐 유산은 상세 응답도 다시 받아야 한다.
    assert record.detail_files == [f"{C2}.xml", f"{C3}.xml"]


def test_an_invalid_shape_is_reported_with_a_warning_instead_of_failing(setup: Setup) -> None:
    x, y = 1_153_000.0, 1_760_000.0
    bow_tie = Polygon([(x, y), (x + 100, y + 100), (x + 100, y), (x, y + 100)])
    setup.rig.server.boundary_zip = build_boundary_zip(sites_with(reshaped(C1, bow_tie)))

    record = setup.check().record

    assert codes(record.boundary.reshaped) == [C1]
    assert any("잘못된 기하가 1건" in warning for warning in record.warnings)
    stored = (setup.updates / "latest.json").read_text(encoding="utf-8")
    record_without_hashes = {k: v for k, v in json.loads(stored).items() if k != "baseline"}
    assert COORDINATE.search(json.dumps(record_without_hashes, ensure_ascii=False)) is None


# --- 목록이 바뀜 --------------------------------------------------------------------------------


def test_a_new_update_time_marks_the_detail_file_for_refetching(setup: Setup) -> None:
    setup.rig.server.list_pages = list_bytes(times={C2: "2026-01-02 09:30:00"})

    record = setup.check().record

    assert record.changed
    (item,) = record.listing.updated
    assert (item.heritage_code, item.name) == (C2, "시험용 유산 2")
    assert (item.previous_updated_at, item.current_updated_at) == (
        "2025-12-16T10:00:00",
        "2026-01-02T09:30:00",
    )
    assert record.detail_files == [f"{C2}.xml"]
    assert not record.boundary.changed


def test_heritage_gone_from_the_list_is_only_said_to_be_absent(setup: Setup) -> None:
    setup.rig.server.list_pages = list_bytes(drop={C3})

    record = setup.check().record

    assert codes(record.listing.missing) == [C3]
    assert record.listing.updated == []
    assert record.detail_files == []


def test_heritage_moved_to_another_city_is_not_missing(setup: Setup) -> None:
    setup.rig.server.list_pages = list_bytes(cities={C3: "시험군"})

    assert not setup.check().record.changed


def test_heritage_listed_under_another_city_does_not_stay_changed_after_refetching(
    setup: Setup,
) -> None:
    # 속성 자료는 경주시 항목에서만 갱신 시각을 채우므로, 다시 받으면 그 유산은 시각이 비어 있다.
    setup.rig.server.list_pages = list_bytes(cities={C3: "시험군"})
    setup.fetch(force=True)

    assert not setup.check().record.changed


def test_only_new_city_items_are_reported_as_new(setup: Setup) -> None:
    fresh = fake_code("31", 11)
    other = ListEntry(fake_code("31", 12), city="시험군")
    setup.rig.server.list_pages = list_bytes(add=[ListEntry(fresh), other])

    record = setup.check().record

    assert codes(record.listing.new_city_items) == [fresh]
    assert record.listing.new_city_items[0].name == f"시험용 유산 {fresh}"


def test_a_sharp_drop_in_the_list_is_warned_about(setup: Setup) -> None:
    setup.rig.server.list_pages = list_bytes(drop={UNZONED})

    record = setup.check().record

    assert any("줄어든 항목" in warning for warning in record.warnings)


def test_added_heritage_with_a_leftover_detail_file_is_marked_for_refetching(
    setup: Setup,
) -> None:
    leftover = setup.data_dir / "raw" / "khs_heritage_attributes" / "detail" / f"{C4}.xml"
    leftover.write_text("<result/>", encoding="utf-8")
    setup.rig.server.boundary_zip = build_boundary_zip(sites_with(add=[new_site()]))

    assert setup.check().record.detail_files == [f"{C4}.xml"]


# --- 믿을 수 없는 자료 --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "zip_bytes",
    [build_empty_region_zip(), b"not a zip"],
    ids=["0 records", "broken zip"],
)
def test_an_untrustworthy_boundary_is_not_compared_and_the_list_is_not_requested(
    setup: Setup, zip_bytes: bytes
) -> None:
    setup.rig.server.boundary_zip = zip_bytes

    with pytest.raises((QualityFailedError, InvalidDownloadError)):
        setup.check()

    assert setup.kinds() == ["boundary"]
    assert not (setup.updates / "latest.json").exists()
    assert not list(setup.updates.rglob("*.part"))


@pytest.mark.parametrize(
    "page",
    [
        HTML_BLOCK_PAGE,
        list_page_xml([], total=0),
        list_page_xml([ListEntry(ELSEWHERE, city="시험군")], total=1),
    ],
    ids=["html page", "empty list", "no city items"],
)
def test_an_untrustworthy_list_is_not_compared(setup: Setup, page: bytes) -> None:
    setup.rig.server.list_pages = [page]

    with pytest.raises((QualityFailedError, InvalidDownloadError)):
        setup.check()

    assert setup.kinds() == ["boundary", "list"]
    assert not (setup.updates / "latest.json").exists()


def test_an_incomplete_list_is_not_compared(setup: Setup) -> None:
    short = list_page_xml([ListEntry(C1)], total=5000)
    setup.rig.server.list_pages = [short, list_page_xml([], total=5000, page=2)]

    with pytest.raises(InvalidDownloadError, match="끝까지 받지 못했습니다"):
        setup.check()

    assert not (setup.updates / "latest.json").exists()


# --- 거부와 끊김 --------------------------------------------------------------------------------


@pytest.mark.parametrize("style", ["403", "429", "connect", "read", "remote_protocol"])
@pytest.mark.parametrize("request_number", [1, 2], ids=["boundary", "list"])
def test_a_refusal_stops_at_once_and_is_not_retried(
    setup: Setup, style: str, request_number: int
) -> None:
    setup.rig.server.refuse_from = request_number
    setup.rig.server.refusal_style = style  # type: ignore[assignment]

    with pytest.raises(SourceRefusedError):
        setup.check()

    assert len(setup.rig.server.seen) == request_number
    assert not (setup.updates / "latest.json").exists()
    assert not list(setup.updates.rglob("*.part"))


def test_a_refusal_keeps_the_previous_result(setup: Setup) -> None:
    setup.check()
    before = (setup.updates / "latest.json").read_bytes()
    setup.rig.server.refuse_from = len(setup.rig.server.seen) + 1

    with pytest.raises(SourceRefusedError):
        setup.check(again=True)

    assert (setup.updates / "latest.json").read_bytes() == before


def test_a_check_interrupted_between_requests_can_be_run_again(setup: Setup) -> None:
    def interrupt(request: httpx.Request) -> httpx.Response | None:
        if request.url.path.endswith("SearchKindOpenapiList.do"):
            raise KeyboardInterrupt
        return None

    setup.rig.server.override = interrupt
    with pytest.raises(KeyboardInterrupt):
        setup.check()
    assert not (setup.updates / "latest.json").exists()

    setup.rig.server.override = None
    outcome = setup.check()

    assert not outcome.record.changed
    assert not outcome.cached
    assert outcome.record.folder == "20261220T090000Z-2"  # 같은 시각의 폴더는 다시 쓰지 않는다
    assert not list(setup.updates.rglob("*.part"))


def test_leftover_part_files_from_a_killed_run_are_removed(setup: Setup) -> None:
    leftover = setup.updates / "20261219T000000Z" / "source.zip.part"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"half")

    setup.check()

    assert not leftover.exists()


# --- 20시간 규칙 --------------------------------------------------------------------------------


def test_within_20_hours_the_last_result_is_shown_without_requests(setup: Setup) -> None:
    first = setup.check()
    setup.now.value = START + timedelta(hours=19, minutes=59)

    second = setup.check()

    assert second.cached
    assert second.record == first.record
    assert second.age == timedelta(hours=19, minutes=59)
    assert not second.baseline_changed
    assert setup.kinds() == ["boundary", "list"]


def test_after_20_hours_the_server_is_asked_again(setup: Setup) -> None:
    setup.check()
    setup.now.value = START + timedelta(hours=20)

    outcome = setup.check()

    assert not outcome.cached
    assert setup.kinds() == ["boundary", "list"] * 2


def test_again_asks_the_server_within_20_hours(setup: Setup) -> None:
    setup.check()
    setup.now.value = START + timedelta(hours=1)

    assert not setup.check(again=True).cached
    assert setup.kinds() == ["boundary", "list"] * 2


def test_a_last_check_dated_in_the_future_is_not_trusted(setup: Setup) -> None:
    setup.check()
    setup.now.value = START - timedelta(hours=1)

    assert not setup.check().cached


def test_an_unreadable_last_result_is_ignored(setup: Setup) -> None:
    setup.updates.mkdir(parents=True)
    (setup.updates / "latest.json").write_text("{broken", encoding="utf-8")

    outcome = setup.check()

    assert not outcome.cached
    assert setup.kinds() == ["boundary", "list"]
    assert any("latest.json" in warning for warning in setup.reporter.warnings)


def test_a_cached_result_says_when_the_stored_data_has_changed_since(setup: Setup) -> None:
    setup.rig.server.list_pages = list_bytes(times={C2: "2026-01-02 09:30:00"})
    assert setup.check().record.changed
    setup.fetch(force=True)  # 사람이 새 자료를 반영했다

    outcome = setup.check()

    assert outcome.cached
    assert outcome.baseline_changed
    assert outcome.record.changed  # 지난 확인의 결과 그대로


# --- 받은 자료가 없을 때 ------------------------------------------------------------------------


def test_without_fetched_data_nothing_is_requested_or_created(tmp_path: Path) -> None:
    rig = make_rig(tmp_path, build_world())
    with pytest.raises(PrerequisiteError), Setup(rig).client() as client:
        check_updates(rig.data_dir, client, RecordingReporter(), "0.0-test")
    rig.close()

    assert rig.server.seen == []
    assert not (rig.data_dir / "updates").exists()


def test_with_only_the_boundary_fetched_nothing_is_requested(tmp_path: Path) -> None:
    rig = make_rig(tmp_path, build_world())
    fetch_boundary(rig.new_run())
    rig.server.seen.clear()
    prepared = Setup(rig)

    with pytest.raises(PrerequisiteError, match="khs_heritage_attributes"):
        prepared.check()
    rig.close()

    assert rig.server.seen == []


def test_stored_files_that_differ_from_the_record_stop_the_check(setup: Setup) -> None:
    page = setup.data_dir / "raw" / "khs_heritage_attributes" / "list" / "page-001.xml"
    page.write_bytes(page.read_bytes() + b"\n")

    with pytest.raises(PrerequisiteError, match=r"list/page-001\.xml"):
        setup.check()

    assert setup.rig.server.seen == []
