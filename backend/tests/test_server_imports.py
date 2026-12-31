"""서버가 답할 때 쓰지 않는 큰 라이브러리를 다시 가져오지 않게 한다(작은 서버의 메모리)."""

import subprocess
import sys
from pathlib import Path

# 새 프로세스에서 `chigis serve`가 가져오는 것과 같은 순서로 앱을 만들고 확인한다.
_CODE = """
import asyncio
import sys
from pathlib import Path

import chigis.cli
from chigis.api.app import create_app
from chigis.config import Settings

app = create_app(Settings(_env_file=None, data_dir=Path(sys.argv[1]), workflow_db=None))

def loaded():
    unwanted = (
        "rasterio", "scipy.signal", "scipy.ndimage", "scipy.stats", "httpx",
        "chigis.ingest.runner", "chigis.compare.command", "chigis.pipeline",
        # 선택 묶음(문헌 검색)과, 업무 흐름을 켜지 않으면 쓰지 않는 데이터베이스
        "onnxruntime", "tokenizers", "pypdfium2", "sqlite3",
    )
    return [name for name in unwanted if name in sys.modules]

assert loaded() == [], loaded()
assert "scipy" not in sys.modules

# 시험 클라이언트는 httpx를 가져오므로 ASGI를 직접 부른다.
async def status_of(path):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "method": "GET", "path": path, "query_string": b"", "headers": [],
        "scheme": "http", "server": ("test", 80),
    }
    await app(scope, receive, send)
    return sent[0]["status"]

for path, status in (
    ("/api/v1/features", 200),
    ("/api/v1/timeline", 200),
    ("/api/v1/terrain", 200),
    ("/api/v1/literature", 200),
    ("/api/v1/laws", 200),
    ("/api/v1/runs", 200),
    ("/tiles/timeline.pmtiles", 404),
    ("/tiles/terrain.pmtiles", 404),
):
    assert asyncio.run(status_of(path)) == status, path
assert loaded() == [], loaded()

from chigis.api.georef import FitRequest, post_fit
from chigis.histmap.sheets import SHEETS
from chigis.georef import corners
import numpy as np

sheet = SHEETS[0]
# 얇은 판 스플라인이 scipy까지 가도록 도곽 안에 흩은 16점을 보낸다.
top_left, bottom_right = np.array(sheet.top_left), np.array(sheet.bottom_right)
share = np.array([(u, v) for u in (0.2, 0.4, 0.6, 0.8) for v in (0.2, 0.4, 0.6, 0.8)])
lonlats = corners.to_lonlat(sheet, top_left + share * (bottom_right - top_left)).round(7)
points = [{"old": xy, "target": xy} for xy in lonlats.tolist()]
assert "scipy.interpolate" not in sys.modules
post_fit(FitRequest(sheet=sheet.sheet_id, transform="tps", points=points))
assert "scipy.interpolate" in sys.modules
assert loaded() == [], loaded()
"""


def test_the_server_does_not_import_the_heavy_libraries(tmp_path: Path) -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", _CODE, str(tmp_path)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
