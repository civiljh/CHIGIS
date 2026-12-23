"""테스트 전용 도우미. 실제 데이터처럼 보이는 값은 쓰지 않는다."""

import json
import re
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from starlette.types import ASGIApp, Receive, Scope, Send

from chigis.api.app import create_app
from chigis.config import Settings
from chigis.errors import AppError

# 지시서가 정한 문구. 구현에서 가져오지 않고 그대로 적어 계약을 고정한다.
API_NOT_FOUND_MESSAGE = "요청한 API를 찾을 수 없습니다."
PAGE_NOT_FOUND_MESSAGE = "요청한 페이지를 찾을 수 없습니다."
METHOD_NOT_ALLOWED_MESSAGE = "허용되지 않은 요청 방식입니다."
VALIDATION_MESSAGE = "요청 형식이 올바르지 않습니다."
INTERNAL_ERROR_MESSAGE = "서버에서 오류가 발생했습니다."
FRONTEND_NOT_BUILT_MESSAGE = (
    "화면 파일이 없습니다. frontend 폴더에서 npm run build를 실행한 뒤 서버를 다시 시작하세요."
)

HANGUL = re.compile(r"[가-힣]")

HOME_MARKER = "HOME-PAGE-MARKER"
REPORT_MARKER = "REPORT-PAGE-MARKER"
NOT_FOUND_PAGE_MARKER = "NOT-FOUND-PAGE-MARKER"
ASSET_MARKER = "ASSET-FILE-MARKER"
API_FILE_MARKER = "API-FILE-MUST-NOT-BE-SERVED"
OUTSIDE_FILE_MARKER = "OUTSIDE-FILE-MUST-NOT-BE-READ"

INPUT_SENTINEL = "INPUT-VALUE-MUST-NOT-BE-ECHOED"
EXCEPTION_SENTINEL = "EXCEPTION-TEXT-MUST-NOT-LEAK"


def error_envelope(code: str, message: str, details: object = None) -> dict[str, object]:
    return {"error": {"code": code, "message": message, "details": details}}


def build_frontend(frontend_dir: Path) -> None:
    """Next.js 정적 내보내기(trailingSlash: true)와 같은 모양의 가짜 화면 폴더를 만든다."""
    files = {
        "index.html": f"<html><body>{HOME_MARKER}</body></html>",
        "report/index.html": f"<html><body>{REPORT_MARKER}</body></html>",
        "404.html": f"<html><body>{NOT_FOUND_PAGE_MARKER}</body></html>",
        "_next/static/app.js": f"console.log('{ASSET_MARKER}');",
        # '/api'로 시작하는 경로가 정적 파일로 새는지 확인하기 위한 함정 파일이다.
        "api/data.json": json.dumps({"leak": API_FILE_MARKER}),
        "api/index.html": f"<html><body>{API_FILE_MARKER}</body></html>",
        "api/v1/none/index.html": f"<html><body>{API_FILE_MARKER}</body></html>",
    }
    for relative, content in files.items():
        target = frontend_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def write_manifest(data_dir: Path, content: str | bytes) -> Path:
    manifest = data_dir / "build" / "manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        manifest.write_bytes(content)
    else:
        manifest.write_text(content, encoding="utf-8")
    return manifest


class EchoBody(BaseModel):
    name: str
    count: int = Field(ge=1)


def probe_router() -> APIRouter:
    """오류 형식을 확인하기 위한 테스트 전용 경로. 실제 앱에는 들어 있지 않다."""
    router = APIRouter(prefix="/api/v1/_probe")

    @router.post("/echo")
    def echo(body: EchoBody) -> dict[str, str]:
        return {"name": body.name}

    @router.get("/query")
    def query(lon: Annotated[float, Query(ge=-180, le=180)]) -> dict[str, float]:
        return {"lon": lon}

    @router.get("/boom")
    def boom() -> None:
        raise RuntimeError(EXCEPTION_SENTINEL)

    @router.get("/app-error")
    def app_error() -> None:
        raise AppError("probe_failed", "테스트용 오류입니다.", 409, details={"retry": False})

    @router.get("/teapot")
    def teapot() -> None:
        raise HTTPException(status_code=418, detail=EXCEPTION_SENTINEL)

    return router


def make_app(settings: Settings) -> FastAPI:
    app = create_app(settings)
    app.include_router(probe_router())
    return app


def make_client(settings: Settings) -> TestClient:
    # 500 응답도 본문을 확인해야 하므로 서버 예외를 테스트로 다시 던지지 않는다.
    return TestClient(make_app(settings), raise_server_exceptions=False)


class PathRecorder:
    """앱이 실제로 받은 경로를 기록한다. 경로 이탈 테스트가 헛돌지 않는지 확인하는 용도다."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self.paths: list[str] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            self.paths.append(scope["path"])
        await self._app(scope, receive, send)
