"""`data/catalog/literature.json`의 모델. 형식 시험의 논문은 지어낸 시험용이다."""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from chigis.catalog.literature import (
    LICENSE_URLS,
    literature_path,
    load_literature,
)
from chigis.catalog.store import CatalogError
from chigis.config import REPO_ROOT

UNSEEN = "시험용-드러나면-안-되는-값"


def sample() -> dict[str, Any]:
    paper = {
        "paper_id": "test-2026-1",
        "title": "A test paper",
        "title_ko": "시험용 논문",
        "authors": ["A. Test"],
        "year": 2026,
        "citation": "Test J. 2026, 1, 1",
        "doi": "10.0000/test",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "language": "en",
        "pdf_url": "https://example.invalid/test.pdf",
        "page_count": 3,
        "size_bytes": 100,
        "sha256": "0" * 64,
    }
    return {
        "schema_version": 1,
        "searched_on": "2026-12-31",
        "selection": "시험용",
        "title_ko_note": "시험용",
        "papers": [paper],
    }


def write(tmp_path: Path, document: object) -> Path:
    path = literature_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def test_the_repository_list_has_twenty_open_papers() -> None:
    listed = load_literature(literature_path(REPO_ROOT / "data"))

    assert len(listed.papers) == 20
    assert len({paper.paper_id for paper in listed.papers}) == 20
    assert {paper.license_url for paper in listed.papers} <= set(LICENSE_URLS.values())
    assert all(paper.pdf_url.startswith("https://") for paper in listed.papers)


def test_a_valid_list_is_read(tmp_path: Path) -> None:
    listed = load_literature(write(tmp_path, sample()))

    assert [paper.paper_id for paper in listed.papers] == ["test-2026-1"]


def _paper(change: Callable[[dict[str, Any]], None]) -> Callable[[dict[str, Any]], None]:
    def apply(document: dict[str, Any]) -> None:
        change(document["papers"][0])

    return apply


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (lambda d: d.update(extra=UNSEEN), "extra"),
        (lambda d: d.update(schema_version=2), "schema_version"),
        (lambda d: d.update(papers=[]), "papers"),
        (lambda d: d["papers"].append(copy.deepcopy(d["papers"][0])), "(전체)"),
        (_paper(lambda p: p.update(note=UNSEEN)), "papers.0.note"),
        (_paper(lambda p: p.update(paper_id="../" + UNSEEN)), "papers.0.paper_id"),
        (_paper(lambda p: p.update(license="CC BY-NC 4.0")), "papers.0.license"),
        (_paper(lambda p: p.update(license_url=LICENSE_URLS["CC BY 3.0"])), "papers.0"),
        (_paper(lambda p: p.update(pdf_url="http://example.invalid/x.pdf")), "papers.0.pdf_url"),
        (_paper(lambda p: p.update(sha256="abc")), "papers.0.sha256"),
        (_paper(lambda p: p.update(size_bytes=0)), "papers.0.size_bytes"),
    ],
)
def test_a_wrong_list_is_refused_without_its_content(
    tmp_path: Path, change: Callable[[dict[str, Any]], None], field: str
) -> None:
    document = sample()
    change(document)

    with pytest.raises(CatalogError) as failure:
        load_literature(write(tmp_path, document))

    assert field in str(failure.value)
    assert UNSEEN not in str(failure.value)


@pytest.mark.parametrize(("content", "message"), [(None, "읽을 수 없습니다"), (b"{", "형식")])
def test_a_missing_or_broken_file_is_refused(
    tmp_path: Path, content: bytes | None, message: str
) -> None:
    path = literature_path(tmp_path)
    if content is not None:
        path.parent.mkdir(parents=True)
        path.write_bytes(content)

    with pytest.raises(CatalogError, match=message):
        load_literature(path)
