"""과거 지도 원본 수집. 가짜 도엽과 가짜 서버를 쓰며 실제 서버에는 접속하지 않는다."""

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from chigis import cli
from chigis.catalog.manifest import MANIFEST_FILENAME, read_manifest
from chigis.cli import main
from chigis.histmap import fetch
from chigis.histmap.fetch import fetch_history
from chigis.histmap.sheets import SHEETS, Sheet
from chigis.histmap.texts import DATASET_ID
from chigis.ingest import runner
from chigis.ingest.context import DatasetOutcome
from chigis.ingest.errors import InvalidDownloadError, SourceRefusedError
from chigis.ingest.registry import REGISTRY, IngestSpec
from tests.histmap.support import (
    EAST_SHEET,
    WEST_SHEET,
    FetchRig,
    fake_image,
    fake_images,
    jpeg_bytes,
    make_fetch_rig,
)

FAKE_SHEETS = (WEST_SHEET, EAST_SHEET)


def with_reference(sheets: Sequence[Sheet], images: dict[str, bytes]) -> tuple[Sheet, ...]:
    return tuple(
        replace(sheet, reference_sha256=hashlib.sha256(images[sheet.sheet_id]).hexdigest())
        for sheet in sheets
    )


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FetchRig]:
    made = make_fetch_rig(tmp_path / "data")
    monkeypatch.setattr(fetch, "pause", made.clock.sleep)
    yield made
    made.close()


def run(rig: FetchRig, sheets: Sequence[Sheet], *, force: bool = False) -> DatasetOutcome:
    return fetch_history(rig.new_run(force=force), sheets)


def folder_of(rig: FetchRig) -> Path:
    return rig.data_dir / "raw" / DATASET_ID


def test_the_real_sheets_are_requested_at_the_stanford_iiif_addresses() -> None:
    assert [fetch.image_url(sheet) for sheet in SHEETS] == [
        f"https://stacks.stanford.edu/image/iiif/{item}%2F{item}_00_0001/full/full/0/default.jpg"
        for item in ("jx966fj0824", "sg357gh7396", "yc341pg5979", "pn384zy5026")
    ]


def test_every_sheet_is_downloaded_in_order_with_a_pause_and_recorded(rig: FetchRig) -> None:
    sheets = with_reference(FAKE_SHEETS, rig.server.images)

    outcome = run(rig, sheets)

    assert (outcome.state, outcome.record_count) == ("fetched", 2)
    assert outcome.quality_summary == {"pass": 2, "warn": 0, "fail": 0}
    assert [r.url for r in rig.server.requests] == [fetch.image_url(sheet) for sheet in sheets]
    first, second = rig.server.requests
    assert second.start - first.end >= fetch.PAUSE_SECONDS == 2.0
    assert {r.user_agent for r in rig.server.requests} == {"geo-data-fetcher/0.1"}
    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    assert [(f.path, f.role, f.origin) for f in manifest.files] == [
        (f"{sheet.sheet_id}.jpg", "source", "downloaded") for sheet in sheets
    ]
    for sheet, entry in zip(sheets, manifest.files, strict=True):
        assert (folder_of(rig) / entry.path).read_bytes() == rig.server.images[sheet.sheet_id]
        assert entry.sha256 == sheet.reference_sha256
    assert manifest.counts == {"sheets": 2}


def test_a_second_run_requests_nothing(rig: FetchRig) -> None:
    run(rig, FAKE_SHEETS)
    seen = len(rig.server.requests)

    outcome = run(rig, FAKE_SHEETS)

    assert outcome.state == "skipped"
    assert len(rig.server.requests) == seen


def test_force_downloads_everything_again(rig: FetchRig) -> None:
    run(rig, FAKE_SHEETS)

    outcome = run(rig, FAKE_SHEETS, force=True)

    assert outcome.state == "fetched"
    assert len(rig.server.requests) == 4


def test_a_saved_sheet_is_not_requested_again(rig: FetchRig) -> None:
    folder = folder_of(rig)
    folder.mkdir(parents=True)
    (folder / f"{WEST_SHEET.sheet_id}.jpg").write_bytes(rig.server.images[WEST_SHEET.sheet_id])

    outcome = run(rig, FAKE_SHEETS)

    assert outcome.state == "fetched"
    assert [r.url for r in rig.server.requests] == [fetch.image_url(EAST_SHEET)]
    manifest = read_manifest(folder / MANIFEST_FILENAME)
    assert manifest is not None
    assert [f.origin for f in manifest.files] == ["inherited", "downloaded"]


def test_all_saved_sheets_are_only_recorded(rig: FetchRig) -> None:
    run(rig, FAKE_SHEETS)
    (folder_of(rig) / MANIFEST_FILENAME).unlink()
    seen = len(rig.server.requests)

    outcome = run(rig, FAKE_SHEETS)

    assert outcome.state == "rebuilt"
    assert len(rig.server.requests) == seen


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (jpeg_bytes(fake_image((100, 150))[:-10]), "300×250"),
        (b"<html>not an image</html>", "JPEG"),
        (b"", "JPEG"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 100, "JPEG"),
        (jpeg_bytes(fake_image((100, 150)))[:-200], "JPEG"),
        (b"\xff\xd8\xff" + b"junk" * 10 + b"\xff\xd9", "JPEG"),
    ],
    ids=["other-size", "html", "empty", "png", "truncated", "garbage"],
)
def test_a_wrong_answer_is_not_saved(rig: FetchRig, body: bytes, message: str) -> None:
    rig.server.images[WEST_SHEET.sheet_id] = body

    with pytest.raises(InvalidDownloadError, match=message):
        run(rig, FAKE_SHEETS)

    assert list(folder_of(rig).glob("*.jpg*")) == []
    assert not (folder_of(rig) / MANIFEST_FILENAME).exists()
    assert len(rig.server.requests) == 1


def test_a_saved_sheet_of_another_size_stops_with_a_hint(rig: FetchRig) -> None:
    folder = folder_of(rig)
    folder.mkdir(parents=True)
    wrong = jpeg_bytes(fake_image((100, 150))[:, :-10])
    (folder / f"{WEST_SHEET.sheet_id}.jpg").write_bytes(wrong)

    with pytest.raises(InvalidDownloadError, match="--force"):
        run(rig, FAKE_SHEETS)

    assert rig.server.requests == []


@pytest.mark.parametrize(("status", "refused_at", "saved"), [(403, 1, 0), (429, 2, 1)])
def test_a_refusal_stops_at_once(rig: FetchRig, status: int, refused_at: int, saved: int) -> None:
    rig.server.refuse_from = refused_at
    rig.server.refusal_status = status

    with pytest.raises(SourceRefusedError):
        run(rig, FAKE_SHEETS)

    assert len(rig.server.requests) == refused_at
    assert len(list(folder_of(rig).glob("*.jpg"))) == saved
    assert not (folder_of(rig) / MANIFEST_FILENAME).exists()


def test_a_redirect_is_not_followed(rig: FetchRig) -> None:
    rig.server.response = lambda _: httpx.Response(302, headers={"location": "https://x.invalid/"})

    with pytest.raises(Exception, match="HTTP 302"):
        run(rig, FAKE_SHEETS)

    assert len(rig.server.requests) == 1


def test_other_bytes_of_the_same_size_are_a_warning(rig: FetchRig) -> None:
    sheets = with_reference(FAKE_SHEETS, rig.server.images)
    rig.server.images[EAST_SHEET.sheet_id] = jpeg_bytes(fake_image((170, 200)), quality=60)

    outcome = run(rig, sheets)

    assert outcome.state == "fetched"
    assert outcome.quality_summary == {"pass": 1, "warn": 1, "fail": 0}
    assert EAST_SHEET.sheet_id in str(
        read_manifest(folder_of(rig) / MANIFEST_FILENAME).quality[1].items  # type: ignore[union-attr]
    )


def test_the_history_map_is_optional_and_only_runs_by_name() -> None:
    by_id = {spec.dataset_id: spec for spec in REGISTRY}

    assert by_id[DATASET_ID].optional
    assert [s.dataset_id for s in REGISTRY if s.optional] == [
        DATASET_ID,
        "aef_embeddings_2021",
        "dlr_wsf_evolution",
        "khs_heritage_descriptions",
        "khs_alteration_criteria",
        "literature_papers",
    ]
    assert DATASET_ID not in [s.dataset_id for s in runner.select_specs(None)]
    assert [s.dataset_id for s in runner.select_specs([DATASET_ID])] == [DATASET_ID]


def test_chigis_fetch_only_downloads_it_without_changing_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = make_fetch_rig(tmp_path / "data", fake_images())
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(rig.data_dir))
    monkeypatch.setattr(fetch, "pause", rig.clock.sleep)
    monkeypatch.setattr(cli, "CLIENT_FACTORY", lambda: rig.new_run().client)
    monkeypatch.setattr(
        runner,
        "REGISTRY",
        (IngestSpec(DATASET_ID, lambda ctx: fetch_history(ctx, FAKE_SHEETS), optional=True),),
    )

    default_run = main(["fetch"])
    assert (default_run, rig.server.requests) == (0, [])

    assert main(["fetch", "--only", DATASET_ID]) == 0

    assert len(rig.server.requests) == 2
    out = capsys.readouterr().out
    assert f"- {DATASET_ID}: 서버에서 받음, 2건" in out
    assert "요청 2건, 새로 저장한 파일 2건." in out
    rig.close()
