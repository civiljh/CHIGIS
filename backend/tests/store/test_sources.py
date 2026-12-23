"""manifest의 입력 데이터셋과 카탈로그를 합친 출처(시험용 인공 값)."""

import json
import logging
from pathlib import Path

import pytest

from chigis.catalog.store import CatalogError
from chigis.store import AnalysisStore
from tests.store import support


def test_titles_and_attribution_come_from_the_catalog(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)

    sources = store.sources(store.current())

    assert [s.dataset_id for s in sources] == list(support.RETRIEVED)
    first, second = sources[0], sources[1]
    assert (first.title, first.attribution) == ("시험용 경계", ("출처: 시험용 기관",))
    assert first.retrieved_at is not None
    assert first.retrieved_at.isoformat() == "2026-12-20T07:03:49+00:00"
    assert (second.title, second.attribution) == ("시험용 속성", ())


def test_a_dataset_that_is_not_in_the_catalog_stays_with_its_id(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)

    with caplog.at_level(logging.WARNING):
        sources = store.sources(store.current())

    missing = sources[2]
    assert (missing.dataset_id, missing.title, missing.attribution, missing.retrieved_at) == (
        "osm_gyeongju",
        "osm_gyeongju",
        (),
        None,
    )
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert sum("osm_gyeongju" in message for message in warned) == 1
    assert sum("esa_worldcover_2021" in message for message in warned) == 1


def test_a_missing_dataset_is_warned_about_once_per_analysis(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)

    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            store.sources(store.current())

    warned = [r.getMessage() for r in caplog.records if "osm_gyeongju" in r.getMessage()]
    assert len(warned) == 1


def test_the_catalog_is_read_each_time(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    store.sources(store.current())
    path = tmp_path / "catalog" / "datasets.json"
    catalog = json.loads(path.read_bytes())
    catalog["datasets"].append(
        {**catalog["datasets"][0], "dataset_id": "osm_gyeongju", "title": "시험용 추가"}
    )
    path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    assert store.sources(store.current())[2].title == "시험용 추가"


@pytest.mark.parametrize("content", [None, "{", '{"schema_version": 2, "datasets": []}'])
def test_a_catalog_that_cannot_be_read_is_an_error(tmp_path: Path, content: str | None) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    snapshot = store.current()
    path = tmp_path / "catalog" / "datasets.json"
    if content is None:
        path.unlink()
    else:
        path.write_text(content, encoding="utf-8")

    with pytest.raises(CatalogError):
        store.sources(snapshot)
