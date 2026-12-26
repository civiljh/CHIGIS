"""결과 문서와 타일 저장소."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from chigis.oldmap.result import (
    LAND_TILES_NAME,
    SYMBOL_TILES_NAME,
    OldmapDocument,
    OldmapStore,
)
from chigis.results import ResultUnavailableError

SAMPLE = Path(__file__).parents[1] / "api" / "extension_samples" / "oldmap.json"


def write_result(data_dir: Path, land: bytes = b"land", symbols: bytes = b"symbols") -> None:
    """타일 둘과, 그 크기·SHA-256을 적은 문서."""
    document = json.loads(SAMPLE.read_text(encoding="utf-8"))
    folder = data_dir / "oldmap"
    folder.mkdir(parents=True, exist_ok=True)
    for key, name, content in (
        ("land_tiles", LAND_TILES_NAME, land),
        ("symbol_tiles", SYMBOL_TILES_NAME, symbols),
    ):
        document[key] |= {"sha256": hashlib.sha256(content).hexdigest(), "size_bytes": len(content)}
        (folder / name).write_bytes(content)
    (folder / "oldmap.json").write_text(json.dumps(document), encoding="utf-8")


def test_the_sample_keeps_the_class_key() -> None:
    document = OldmapDocument.model_validate_json(SAMPLE.read_bytes())

    dumped = document.model_dump(mode="json", by_alias=True)

    assert dumped["sample"]["old"][0]["class"] == "paddy"
    assert dumped == json.loads(SAMPLE.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("classes", []),
        ("changes", [{"id": 1, "name": "x", "cells": 0}]),
        ("levels", [0.5]),
    ],
)
def test_a_document_out_of_order_is_refused(key: str, value: object) -> None:
    document = json.loads(SAMPLE.read_text(encoding="utf-8"))
    document[key] = value

    with pytest.raises(ValidationError):
        OldmapDocument.model_validate(document)


def test_without_a_result_there_are_no_tiles(tmp_path: Path) -> None:
    assert OldmapStore(tmp_path).tiles(LAND_TILES_NAME) is None


def test_the_store_serves_each_tile_file_it_checked(tmp_path: Path) -> None:
    write_result(tmp_path)
    store = OldmapStore(tmp_path)

    land, symbols = store.tiles(LAND_TILES_NAME), store.tiles(SYMBOL_TILES_NAME)

    assert land is not None
    assert symbols is not None
    assert (land.content, symbols.content) == (b"land", b"symbols")
    assert land.version == hashlib.sha256(b"land").hexdigest()[:12]


@pytest.mark.parametrize("how", ["changed", "missing"])
def test_a_tile_that_does_not_match_the_document_is_not_served(how: str, tmp_path: Path) -> None:
    write_result(tmp_path)
    path = tmp_path / "oldmap" / SYMBOL_TILES_NAME
    if how == "changed":
        path.write_bytes(b"SYMBOLS")
    else:
        path.unlink()
    store = OldmapStore(tmp_path)

    with pytest.raises(ResultUnavailableError, match=SYMBOL_TILES_NAME):
        store.tiles(SYMBOL_TILES_NAME)
    assert store.tiles(LAND_TILES_NAME) is not None


def test_a_broken_document_hides_the_tiles(tmp_path: Path) -> None:
    write_result(tmp_path)
    (tmp_path / "oldmap" / "oldmap.json").write_text("{", encoding="utf-8")

    with pytest.raises(ResultUnavailableError):
        OldmapStore(tmp_path).tiles(LAND_TILES_NAME)
