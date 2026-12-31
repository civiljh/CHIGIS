"""`literature_papers` 수집. 논문과 PDF는 지어낸 시험용이며 실제 서버에 접속하지 않는다."""

import hashlib
import json
import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest

from chigis.catalog.literature import literature_path
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.ingest.context import FetchContext
from chigis.ingest.errors import (
    FetchError,
    InvalidDownloadError,
    PrerequisiteError,
    SourceRefusedError,
)
from chigis.ingest.files import load_download_log
from chigis.ingest.http import PoliteClient
from chigis.ingest.literature_papers import LITERATURE_ID, fetch_literature
from tests.data_support import FIXED_NOW, FakeClock, RecordingReporter
from tests.i18n.test_producers import assert_checks_translate

MDPI_URL = "https://www.mdpi.com/0000-0000/1/1/1/pdf"
MDPI_FILE = "https://mdpi-res.com/d_attachment/test/test-v1.pdf?version=1"
COPERNICUS_URL = "https://nhess.copernicus.org/articles/1/1/2000/test.pdf"
FIRST, SECOND = "test-2026-1", "test-2000-2"
CONTENT = {FIRST: b"%PDF-1.7 first test paper", SECOND: b"%PDF-1.4 second test paper"}


def paper(paper_id: str, url: str, content: bytes) -> dict[str, object]:
    return {
        "paper_id": paper_id,
        "title": "A test paper",
        "title_ko": "시험용 논문",
        "authors": ["A. Test"],
        "year": 2026,
        "citation": "Test J. 2026, 1, 1",
        "doi": "10.0000/test",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "language": "en",
        "pdf_url": url,
        "page_count": 1,
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def write_list(data_dir: Path, papers: list[dict[str, object]]) -> None:
    path = literature_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": 1,
        "searched_on": "2026-12-31",
        "selection": "시험용",
        "title_ko_note": "시험용",
        "papers": papers,
    }
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


@dataclass
class FakePublishers:
    """MDPI는 파일 서버로 옮기고, Copernicus는 바로 돌려준다."""

    responses: dict[str, httpx.Response] = field(
        default_factory=lambda: {
            MDPI_URL: httpx.Response(302, headers={"Location": MDPI_FILE}),
            MDPI_FILE: httpx.Response(200, content=CONTENT[FIRST]),
            COPERNICUS_URL: httpx.Response(200, content=CONTENT[SECOND]),
        }
    )
    seen: list[str] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(str(request.url))
        return self.responses[str(request.url)]


@dataclass
class Prepared:
    data_dir: Path
    server: FakePublishers
    reporter: RecordingReporter = field(default_factory=RecordingReporter)
    clients: list[PoliteClient] = field(default_factory=list)

    @property
    def folder(self) -> Path:
        return self.data_dir / "raw" / LITERATURE_ID

    def new_run(self, *, force: bool = False) -> FetchContext:
        clock = FakeClock()
        client = PoliteClient(
            transport=httpx.MockTransport(self.server),
            clock=clock.monotonic,
            sleep=clock.sleep,
            now=lambda: FIXED_NOW,
        )
        self.clients.append(client)
        return FetchContext(
            data_dir=self.data_dir,
            client=client,
            reporter=self.reporter,
            tool_version="0.0-test",
            force=force,
        )

    def manifest(self) -> Manifest:
        manifest = read_manifest(self.folder / MANIFEST_FILENAME)
        assert manifest is not None
        return manifest


@pytest.fixture
def prepared(tmp_path: Path) -> Iterator[Prepared]:
    data_dir = tmp_path / "data"
    write_list(
        data_dir,
        [paper(FIRST, MDPI_URL, CONTENT[FIRST]), paper(SECOND, COPERNICUS_URL, CONTENT[SECOND])],
    )
    made = Prepared(data_dir, FakePublishers())
    yield made
    for client in made.clients:
        client.close()


def test_each_paper_is_saved_under_its_number(prepared: Prepared) -> None:
    outcome = fetch_literature(prepared.new_run())

    assert (outcome.state, outcome.record_count, outcome.requests) == ("fetched", 2, 3)
    assert prepared.server.seen == [MDPI_URL, MDPI_FILE, COPERNICUS_URL]
    assert (prepared.folder / f"{FIRST}.pdf").read_bytes() == CONTENT[FIRST]
    assert (prepared.folder / f"{SECOND}.pdf").read_bytes() == CONTENT[SECOND]
    log = load_download_log(prepared.folder)
    assert log[f"{FIRST}.pdf"][0].url == MDPI_URL  # 옮겨 간 주소가 아니라 처음 주소
    manifest = prepared.manifest()
    assert manifest.counts == {"papers": 2}
    assert [entry.path for entry in manifest.files] == [f"{FIRST}.pdf", f"{SECOND}.pdf"]
    assert {entry.origin for entry in manifest.files} == {"downloaded"}
    assert [(c.check_id, c.status) for c in manifest.quality] == [
        ("papers_present", "pass"),
        ("pdf_shape", "pass"),
        ("list_match", "pass"),
    ]
    assert not changed_files(manifest, prepared.folder)
    assert_checks_translate(manifest.quality)


def test_a_second_run_and_force_send_nothing(prepared: Prepared) -> None:
    fetch_literature(prepared.new_run())

    skipped = fetch_literature(prepared.new_run())
    forced = fetch_literature(prepared.new_run(force=True))

    assert (skipped.state, forced.state) == ("skipped", "rebuilt")
    assert len(prepared.server.seen) == 3


def test_files_placed_before_the_first_run_are_taken_as_they_are(prepared: Prepared) -> None:
    prepared.folder.mkdir(parents=True)
    for paper_id, content in CONTENT.items():
        target = prepared.folder / f"{paper_id}.pdf"
        target.write_bytes(content)
        os.utime(target, (1_700_000_000, 1_700_000_000))

    outcome = fetch_literature(prepared.new_run())

    assert (outcome.state, outcome.requests) == ("rebuilt", 0)
    assert prepared.server.seen == []
    files = prepared.manifest().files
    assert {(entry.origin, entry.url) for entry in files} == {
        ("inherited", MDPI_URL),
        ("inherited", COPERNICUS_URL),
    }
    assert prepared.manifest().retrieved_at.year == 2023


def test_a_file_that_differs_from_the_list_is_kept_with_a_warning(prepared: Prepared) -> None:
    changed = b"%PDF-1.7 first test paper, rebuilt by the publisher"
    prepared.server.responses[MDPI_FILE] = httpx.Response(200, content=changed)

    fetch_literature(prepared.new_run())

    assert (prepared.folder / f"{FIRST}.pdf").read_bytes() == changed
    check = {c.check_id: c for c in prepared.manifest().quality}["list_match"]
    assert (check.status, check.items) == ("warn", [f"{FIRST} (size, sha256)"])
    assert_checks_translate(prepared.manifest().quality)


def test_a_response_that_is_not_a_pdf_is_not_saved(prepared: Prepared) -> None:
    prepared.server.responses[COPERNICUS_URL] = httpx.Response(200, content=b"<html>login</html>")

    with pytest.raises(InvalidDownloadError, match="PDF"):
        fetch_literature(prepared.new_run())

    assert (prepared.folder / f"{FIRST}.pdf").is_file()
    assert not list(prepared.folder.glob(f"{SECOND}*"))
    assert not (prepared.folder / MANIFEST_FILENAME).exists()


def test_a_move_to_another_site_saves_nothing(prepared: Prepared) -> None:
    moved = httpx.Response(302, headers={"Location": "https://files.example.invalid/x.pdf"})
    prepared.server.responses[MDPI_URL] = moved

    with pytest.raises(FetchError, match="허용하지 않은"):
        fetch_literature(prepared.new_run())

    assert prepared.server.seen == [MDPI_URL]
    assert not list(prepared.folder.glob("*.pdf*"))


def test_a_refusal_stops_and_the_next_run_gets_only_the_rest(prepared: Prepared) -> None:
    answer = prepared.server.responses[COPERNICUS_URL]
    prepared.server.responses[COPERNICUS_URL] = httpx.Response(429)

    with pytest.raises(SourceRefusedError):
        fetch_literature(prepared.new_run())
    prepared.server.responses[COPERNICUS_URL] = answer
    sent = len(prepared.server.seen)
    outcome = fetch_literature(prepared.new_run())

    assert (outcome.state, outcome.requests) == ("fetched", 1)
    assert prepared.server.seen[sent:] == [COPERNICUS_URL]


def test_a_stored_file_that_is_not_a_pdf_is_set_aside(prepared: Prepared) -> None:
    prepared.folder.mkdir(parents=True)
    stored = prepared.folder / f"{SECOND}.pdf"
    stored.write_bytes(b"not a pdf")

    fetch_literature(prepared.new_run())

    assert stored.read_bytes() == CONTENT[SECOND]
    assert stored.with_name(f"{SECOND}.pdf.invalid").read_bytes() == b"not a pdf"


def test_the_paper_list_is_required(tmp_path: Path) -> None:
    made = Prepared(tmp_path / "data", FakePublishers())

    with pytest.raises(PrerequisiteError, match="논문 목록"):
        fetch_literature(made.new_run())

    assert made.server.seen == []
    for client in made.clients:
        client.close()
