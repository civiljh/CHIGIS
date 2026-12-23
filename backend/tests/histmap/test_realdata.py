"""만들어 둔 과거 지도(data/histmap)를 HIST-001 지시서의 값과 비교한다. 만들지 않았으면 건너뛴다.

타일은 다시 만들지 않는다(몇 분 걸린다). 만들 때는 backend 폴더에서
`uv run chigis fetch --only stanford_topo50k_1936` 뒤 `uv run python -m chigis.histmap`.
값이 어긋나면 모서리 값을 고치지 말고 원인을 찾아 보고한다.
"""

from pathlib import Path

import pytest

from chigis.histmap.result import HistoryMap, HistoryStore
from tests.api.support import client_for
from tests.histmap import reader

pytestmark = pytest.mark.realdata

DATA_DIR = Path(__file__).resolve().parents[3] / "data"


@pytest.fixture(scope="module")
def history() -> HistoryMap:
    made = HistoryStore(DATA_DIR).current()
    if made is None:
        pytest.skip("만들어 둔 과거 지도(data/histmap)가 없어 건너뜁니다.")
    return made


def test_the_position_and_coverage_match_the_brief(history: HistoryMap) -> None:
    document = history.document

    assert document.position_check.model_dump() == {"points": 11, "median_m": 32, "max_m": 68}
    # 朝陽 도엽의 480px 연장을 포함해 실제로 그려지는 범위의 값.
    assert document.land_covered_percent == 91.1
    assert [sheet.name_ko for sheet in document.sheets] == ["경주", "모량리", "조양", "연일"]


def test_the_tiles_cover_zooms_9_to_14_within_40_mb(history: HistoryMap) -> None:
    tiles = history.document.tiles

    archive = reader.read(history.content)

    assert len(history.content) == tiles.size_bytes <= 40 * 1024 * 1024
    assert len(archive.tiles) == tiles.count
    assert {z for z, _, _ in archive.tiles} == set(range(9, 15))
    west, south, east, north = tiles.bounds
    assert 128.99 < west < 129.02
    assert 35.66 < south < 35.69
    assert 129.50 < east < 129.53
    assert 35.99 < north < 36.01


def test_the_api_serves_the_built_map(history: HistoryMap) -> None:
    client = client_for(DATA_DIR)

    body = client.get("/api/v1/history-map").json()
    header = client.get(body["map"]["tiles"]["url"], headers={"Range": "bytes=0-126"})

    assert body["available"] is True
    assert header.status_code == 206
    assert header.content == history.content[:127]
