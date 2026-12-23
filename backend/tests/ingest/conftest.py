"""수집 시험의 공통 준비.

`tests/conftest.py`는 `httpx`의 실제 요청만 막는다. GDAL(`/vsicurl/`)은 그 밖에 있으므로, 시험에서
GDAL로 서버 주소를 열면 실패하게 만든다. 래스터를 읽는 시험은 로컬 파일 주소를 넣어 준다.
"""

from typing import Any

import pytest
import rasterio

_REMOTE_PREFIXES = ("/vsicurl", "/vsis3", "/vsigs", "/vsiaz", "http://", "https://")


@pytest.fixture(autouse=True)
def _no_gdal_network(monkeypatch: pytest.MonkeyPatch) -> None:
    real_open = rasterio.open

    def guarded(fp: Any, *args: Any, **kwargs: Any) -> Any:
        if str(fp).startswith(_REMOTE_PREFIXES):
            raise AssertionError(f"시험에서 GDAL로 서버에 접속하려 했습니다: {fp}")
        return real_open(fp, *args, **kwargs)

    monkeypatch.setattr(rasterio, "open", guarded)
