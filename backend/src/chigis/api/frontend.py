from pathlib import Path
from typing import Final

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from chigis.api.paths import is_api_path
from chigis.errors import AppError

FRONTEND_NOT_BUILT_MESSAGE: Final = (
    "화면 파일이 없습니다. frontend 폴더에서 npm run build를 실행한 뒤 서버를 다시 시작하세요."
)
PAGE_NOT_FOUND_MESSAGE: Final = "요청한 페이지를 찾을 수 없습니다."


class FrontendFallback:
    """어떤 라우트에도 맞지 않은 요청만 받아 정적 화면 파일을 돌려준다.

    `Mount("/")`로 붙이면 모든 경로에 먼저 맞아서 API 라우트의 405가 사라지고, 나중에 붙인
    라우트가 가려진다. 라우터의 `default`로 두면 라우트가 하나도 맞지 않을 때만 호출된다.

    화면 파일(index.html)이 있는지는 앱을 만들 때 한 번 정한다.
    """

    def __init__(self, frontend_dir: Path, fallback: ASGIApp) -> None:
        self._static: StaticFiles | None = (
            StaticFiles(directory=frontend_dir, html=True)
            if (frontend_dir / "index.html").is_file()
            else None
        )
        self._fallback = fallback

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._fallback(scope, receive, send)
            return
        if is_api_path(scope["path"]):
            # 화면 폴더에 같은 이름의 파일이 있어도 API 경로는 JSON 404만 돌려준다.
            raise HTTPException(status_code=404)
        if self._static is None:
            raise AppError("frontend_not_built", FRONTEND_NOT_BUILT_MESSAGE, 503)
        try:
            await self._static(scope, receive, send)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            raise AppError("not_found", PAGE_NOT_FOUND_MESSAGE, 404) from exc
