import os
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from chigis.catalog.manifest import (
    ManifestError,
    changed_files,
    missing_outputs,
    read_manifest,
    sha256_of,
)
from tests.data_support import make_manifest_file, make_test_manifest

EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_sha256_of_matches_a_known_value(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.write_bytes(b"")

    assert sha256_of(empty) == EMPTY_SHA


def test_manifest_round_trips_through_json(tmp_path: Path) -> None:
    manifest = make_test_manifest([make_manifest_file("a.xml", b"abc")])
    path = tmp_path / "manifest.json"
    path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    assert read_manifest(path) == manifest


def test_missing_manifest_is_none_not_an_error(tmp_path: Path) -> None:
    assert read_manifest(tmp_path / "manifest.json") is None


@pytest.mark.parametrize(
    "content",
    [
        b"{ not json",
        b"[]",
        b"\xff\xfe\x00",
        b'{"manifest_version": 2}',
        b"[" * 100_000,
    ],
)
def test_unusable_manifest_raises_without_echoing_content(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "manifest.json"
    path.write_bytes(content)

    with pytest.raises(ManifestError) as caught:
        read_manifest(path)

    assert "not json" not in str(caught.value)


def test_unknown_fields_are_rejected(tmp_path: Path) -> None:
    data: dict[str, Any] = make_test_manifest().model_dump(mode="json")
    data["surprise"] = 1
    path = tmp_path / "manifest.json"
    import json

    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ManifestError, match="surprise"):
        read_manifest(path)


@pytest.mark.parametrize("bad", ["../x.xml", "/abs.xml", "a\\b.xml", "a/../../b", ""])
def test_manifest_file_paths_cannot_leave_the_dataset_folder(bad: str) -> None:
    with pytest.raises(ValidationError):
        make_manifest_file(bad, b"x")


def test_missing_outputs_only_looks_at_derived_files(tmp_path: Path) -> None:
    manifest = make_test_manifest(
        [
            make_manifest_file("source.zip", b"s"),
            make_manifest_file("out/result.gpkg", b"r", role="derived"),
            make_manifest_file("out.json", b"j", role="derived"),
        ]
    )
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "result.gpkg").write_bytes(b"anything at all")

    assert missing_outputs(manifest, tmp_path) == ["out.json"]


def test_changed_files_finds_modified_truncated_and_deleted_files(tmp_path: Path) -> None:
    for name, data in {"same": b"abc", "edited": b"abc", "short": b"abc", "gone": b"abc"}.items():
        (tmp_path / name).write_bytes(data)
    manifest = make_test_manifest(
        [make_manifest_file(name, b"abc") for name in ("same", "edited", "short", "gone")]
    )
    assert changed_files(manifest, tmp_path) == []
    (tmp_path / "edited").write_bytes(b"abd")
    (tmp_path / "short").write_bytes(b"ab")
    os.unlink(tmp_path / "gone")

    assert changed_files(manifest, tmp_path) == ["edited", "short", "gone"]
