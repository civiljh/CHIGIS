"""수집 상태 파일: 내보내기와, 원본 폴더가 없는 서버의 응답."""

import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from chigis.catalog import export
from chigis.catalog.export import ExportError, export_statuses
from chigis.catalog.manifest import Manifest
from chigis.catalog.quality import QualityCheck
from chigis.catalog.status import STATUS_FILE_PROBLEM, collected_statuses, dataset_statuses
from chigis.catalog.store import manifest_path, raw_dir, status_path
from chigis.ingest.files import write_manifest
from tests.api.support import client_for
from tests.data_support import make_manifest_file, make_test_manifest
from tests.test_datasets_api import RECORD_KEYS, STATUS_KEYS, URL, catalog_entry, write_catalog

IDS = ("first_set", "second_set")
LANGUAGES = ("ko", "en")


def add_download(data_dir: Path, dataset_id: str) -> Manifest:
    folder = raw_dir(data_dir, dataset_id)
    folder.mkdir(parents=True)
    (folder / "out.txt").write_bytes(b"result")
    manifest = make_test_manifest(
        [make_manifest_file("out.txt", b"result", role="derived")], dataset_id
    )
    # 키 순서와 실수 값이 상태 파일을 거쳐도 그대로인지 보려는 검사 항목이다.
    nested = QualityCheck(
        check_id="nested",
        status="pass",
        value={"z": 0.1, "a": {"y": 1e-7, "b": 2.0}},
        expected=[3, 3.0],
        message="2건",
    )
    manifest = manifest.model_copy(update={"quality": [*manifest.quality, nested]})
    write_manifest(manifest_path(data_dir, dataset_id), manifest)
    return manifest


@pytest.fixture
def full(tmp_path: Path) -> Path:
    data_dir = tmp_path / "full"
    write_catalog(data_dir, *(catalog_entry(dataset_id) for dataset_id in IDS))
    for dataset_id in IDS:
        add_download(data_dir, dataset_id)
    return data_dir


@pytest.fixture
def lite(full: Path, tmp_path: Path) -> Path:
    """원본 폴더 없이 카탈로그와 상태 파일만 있는 서버."""
    data_dir = tmp_path / "lite"
    (data_dir / "catalog").mkdir(parents=True)
    shutil.copy(full / "catalog" / "datasets.json", data_dir / "catalog")
    export_statuses(full, status_path(data_dir))
    return data_dir


def body(data_dir: Path, language: str = "ko") -> bytes:
    response = client_for(data_dir).get(URL, headers={"Accept-Language": language})
    assert response.status_code == 200
    content: bytes = response.content
    return content


def edit_status(data_dir: Path, change: Any) -> None:
    path = status_path(data_dir)
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def run(monkeypatch: pytest.MonkeyPatch, data_dir: Path, *args: str) -> int:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data_dir))
    return export.main(list(args))


def test_the_command_writes_the_default_file(
    full: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, full) == 0

    document = json.loads(status_path(full).read_text(encoding="utf-8"))
    assert list(document) == ["schema_version", "created_at", "datasets"]
    assert document["schema_version"] == 1
    assert document["created_at"].endswith("Z")
    assert document["datasets"] == json.loads(body(full))["datasets"]
    assert "데이터셋 2개" in capsys.readouterr().out
    assert sorted(p.name for p in (full / "catalog").iterdir()) == ["datasets.json", "status.json"]


def test_the_command_writes_where_out_says(
    full: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "elsewhere" / "state.json"

    assert run(monkeypatch, full, "--out", str(target)) == 0

    assert target.is_file()
    assert not status_path(full).exists()


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_server_without_raw_answers_with_the_same_bytes(
    full: Path, lite: Path, language: str
) -> None:
    answer = body(lite, language)

    assert answer == body(full, language)
    assert all(entry["fetched"] for entry in json.loads(answer)["datasets"])


def break_manifest(data_dir: Path) -> None:
    manifest_path(data_dir, IDS[1]).write_text("{", encoding="utf-8")


def remove_download(data_dir: Path) -> None:
    shutil.rmtree(raw_dir(data_dir, IDS[1]))


def remove_output(data_dir: Path) -> None:
    (raw_dir(data_dir, IDS[1]) / "out.txt").unlink()


@pytest.mark.parametrize("damage", [break_manifest, remove_download, remove_output])
def test_nothing_is_written_when_an_item_is_not_ready(
    full: Path,
    damage: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    damage(full)
    status_path(full).write_bytes(b"old")

    assert run(monkeypatch, full) == 1

    assert status_path(full).read_bytes() == b"old"
    error = capsys.readouterr().err
    assert IDS[1] in error
    assert IDS[0] not in error
    assert "쓰지 않았습니다" in error


def test_a_server_without_raw_cannot_export_its_own_status_file(lite: Path) -> None:
    before = status_path(lite).read_bytes()

    with pytest.raises(ExportError):
        export_statuses(lite)

    assert status_path(lite).read_bytes() == before


def test_a_missing_catalog_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, tmp_path) == 1

    assert "카탈로그 파일을 읽을 수 없습니다" in capsys.readouterr().err
    assert not status_path(tmp_path).exists()


def test_a_failed_replace_keeps_the_old_file_and_leaves_nothing(
    full: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    status_path(full).write_bytes(b"old")

    def fail(source: str, destination: str) -> None:
        raise PermissionError(13, "denied")

    monkeypatch.setattr(os, "replace", fail)

    assert run(monkeypatch, full) == 1

    assert status_path(full).read_bytes() == b"old"
    assert sorted(p.name for p in (full / "catalog").iterdir()) == ["datasets.json", "status.json"]
    assert "쓰지 못했습니다" in capsys.readouterr().err


@pytest.mark.parametrize("keep_one", [True, False])
def test_a_raw_folder_wins_over_the_status_file(lite: Path, keep_one: bool) -> None:
    """원본 폴더가 있으면, 비어 있어도 상태 파일을 읽지 않는다."""
    (lite / "raw").mkdir()
    if keep_one:
        add_download(lite, IDS[0])

    assert [entry.fetched for entry in dataset_statuses(lite)] == [keep_one, False]


def test_without_raw_and_status_file_nothing_is_fetched(tmp_path: Path) -> None:
    write_catalog(tmp_path, catalog_entry(IDS[0]))

    [entry] = dataset_statuses(tmp_path)

    assert (entry.fetched, entry.problem) == (False, None)


def test_catalog_fields_come_from_the_catalog(lite: Path) -> None:
    def rename(document: dict[str, Any]) -> None:
        document["datasets"][0]["title"] = "상태 파일의 옛 이름"
        document["datasets"][0]["license"] = "옛 이용 조건"

    edit_status(lite, rename)
    write_catalog(lite, catalog_entry(IDS[0], title="새 이름"), catalog_entry(IDS[1]))

    first = dataset_statuses(lite)[0]

    assert (first.title, first.license, first.fetched) == ("새 이름", None, True)


def test_an_item_missing_from_the_status_file_is_not_fetched(lite: Path) -> None:
    write_catalog(lite, *(catalog_entry(i) for i in (*IDS, "added_later")))
    edit_status(lite, lambda document: document["datasets"].pop(0))

    statuses = dataset_statuses(lite)

    assert [(s.dataset_id, s.fetched, s.problem) for s in statuses] == [
        ("first_set", False, None),
        ("second_set", True, None),
        ("added_later", False, None),
    ]


def old_entry(dataset_id: str) -> dict[str, Any]:
    """설명 칸이 늘기 전에 내보내던 모양의 항목(새 칸이 없다). 값은 지어낸 것이다."""
    check = {
        "check_id": "not_empty",
        "status": "pass",
        "value": 7,
        "expected": "1건 이상",
        "message": "7건",
        "items": [],
    }
    return {
        "dataset_id": dataset_id,
        "title": "상태 파일의 옛 이름",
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
        "notes": None,
        "fetched": True,
        "retrieved_at": "2026-12-20T03:00:00Z",
        "record_count": 7,
        "quality": {"checks": [check], "summary": {"pass": 1, "warn": 0, "fail": 0}},
        "problem": None,
    }


def test_a_file_written_before_the_new_fields_is_still_read(lite: Path) -> None:
    old = {
        "schema_version": 1,
        "created_at": "2026-12-27T05:00:00Z",
        "datasets": [old_entry(dataset_id) for dataset_id in IDS],
    }
    status_path(lite).write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    write_catalog(
        lite,
        catalog_entry(IDS[0], spatial_extent="새 범위"),
        catalog_entry(IDS[1], in_analysis=False, exclusion_reason="시험용 까닭"),
    )

    first, second = dataset_statuses(lite)

    assert (first.fetched, first.record_count, first.problem) == (True, 7, None)
    assert first.retrieved_at == datetime(2026, 12, 20, 3, tzinfo=UTC)
    assert first.quality is not None
    assert first.quality.summary == {"pass": 1, "warn": 0, "fail": 0}
    # 설명은 옛 파일이 아니라 지금의 카탈로그에서 온다.
    assert (first.title, first.spatial_extent) == ("시험용 first_set", "새 범위")
    assert (second.in_analysis, second.exclusion_reason) == (False, "시험용 까닭")


def test_what_is_written_now_is_read_back_the_same(full: Path, lite: Path) -> None:
    assert dataset_statuses(lite) == collected_statuses(full)

    written = json.loads(status_path(lite).read_text(encoding="utf-8"))
    assert [list(entry) for entry in written["datasets"]] == [[*RECORD_KEYS, *STATUS_KEYS]] * 2


def test_the_other_keys_of_an_entry_are_not_looked_at(lite: Path) -> None:
    edit_status(lite, lambda document: document["datasets"][0].update(spatial_extent=3, extra="x"))

    assert [(s.fetched, s.problem) for s in dataset_statuses(lite)] == [(True, None)] * 2


def without_key(*path: Any) -> Any:
    """상태 파일에서 `path`의 마지막 칸을 지우는 손상."""

    def damage(data_dir: Path) -> None:
        def change(document: Any) -> None:
            for key in path[:-1]:
                document = document[key]
            del document[path[-1]]

        edit_status(data_dir, change)

    return damage


def with_value(value: Any, *path: Any) -> Any:
    def damage(data_dir: Path) -> None:
        def change(document: Any) -> None:
            for key in path[:-1]:
                document = document[key]
            document[path[-1]] = value

        edit_status(data_dir, change)

    return damage


RESULT_KEYS = ("dataset_id", "fetched", "retrieved_at", "record_count", "quality", "problem")
WRONG_VALUES = {
    "dataset_id": "Not An Id",
    "fetched": "maybe",
    "retrieved_at": "언젠가",
    "record_count": "많이",
    "quality": {"checks": []},
    "problem": 3,
}
TOP_LEVEL = {
    "no_created_at": without_key("created_at"),
    "extra_top_key": with_value(1, "extra"),
    "datasets_not_a_list": with_value({}, "datasets"),
}
ENTRY_DAMAGE = {
    **{f"no_{key}": without_key("datasets", 0, key) for key in RESULT_KEYS},
    **{f"bad_{key}": with_value(value, "datasets", 0, key) for key, value in WRONG_VALUES.items()},
}


def unknown_version(data_dir: Path) -> None:
    edit_status(data_dir, lambda document: document.update(schema_version=2))


def twice_the_same_id(data_dir: Path) -> None:
    edit_status(data_dir, lambda document: document["datasets"].append(document["datasets"][0]))


def a_folder(data_dir: Path) -> None:
    status_path(data_dir).unlink()
    status_path(data_dir).mkdir()


@pytest.mark.parametrize(
    "damage",
    [
        lambda d: status_path(d).write_bytes(b"{"),
        lambda d: status_path(d).write_bytes(b"\xff"),
        lambda d: status_path(d).write_bytes(b"[" * 100_000),
        unknown_version,
        twice_the_same_id,
        a_folder,
        *TOP_LEVEL.values(),
        *ENTRY_DAMAGE.values(),
    ],
    ids=["json", "utf8", "nesting", "version", "duplicate", "folder", *TOP_LEVEL, *ENTRY_DAMAGE],
)
def test_a_broken_status_file_is_logged_and_explained(
    lite: Path, damage: Any, caplog: pytest.LogCaptureFixture
) -> None:
    damage(lite)

    korean = json.loads(body(lite, "ko"))["datasets"]
    english = json.loads(body(lite, "en"))["datasets"]

    assert [(e["fetched"], e["problem"]) for e in korean] == [(False, STATUS_FILE_PROBLEM)] * 2
    assert [e["problem"] for e in english] == [
        "The dataset status file (status.json) cannot be read or has an unknown format."
    ] * 2
    assert "데이터셋 상태 파일을 쓸 수 없습니다" in caplog.text
