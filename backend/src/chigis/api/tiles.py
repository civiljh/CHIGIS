"""지도 파일 `GET /tiles/{파일}` (docs/API.md 2장).

manifest의 해시를 확인한 바이트를 그대로 보낸다. 요청한 이름으로 파일 경로를 만들지 않으며
정해진 이름만 받는다. PMTiles가 쓰는 범위 요청은 구간 하나를 지원한다.
"""

import re
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request, Response

from chigis.api.analysis import require_snapshot
from chigis.api.dependencies import get_analysis_store
from chigis.errors import AppError, error_response
from chigis.store import TILE_MEDIA_TYPES, AnalysisStore

FILE_NOT_FOUND_MESSAGE: Final = "요청한 지도 파일을 찾을 수 없습니다."
RANGE_NOT_SATISFIABLE_MESSAGE: Final = "요청한 범위를 처리할 수 없습니다."
# 주소의 v가 지금 파일의 판(`Tile.version`)이면 그 주소의 내용은 바뀌지 않는다.
IMMUTABLE: Final = "public, max-age=31536000, immutable"
REVALIDATE: Final = "no-cache"

_RANGE_SPEC: Final = re.compile(r"([0-9]*)-([0-9]*)")


def byte_range(header: str, size: int) -> tuple[int, int] | None:
    """`Range` 헤더의 구간(처음, 끝 포함).

    바이트가 아닌 단위나 여러 구간이면 None(전체를 보낸다). 형식이 틀리거나 파일 밖이면
    ValueError.
    """
    unit, separator, spec = header.partition("=")
    if not separator or unit.strip().lower() != "bytes" or "," in spec:
        return None
    match = _RANGE_SPEC.fullmatch(spec.strip())
    if match is None:
        raise ValueError("범위 형식이 올바르지 않습니다.")
    first, last = match.groups()
    if not first:
        length = int(last)  # "-N": 끝에서 N바이트. 둘 다 비면 int()가 ValueError다.
        if length == 0 or size == 0:
            raise ValueError("빈 범위입니다.")
        return max(size - length, 0), size - 1
    start = int(first)
    end = int(last) if last else size - 1
    if start >= size or end < start:
        raise ValueError("파일 밖의 범위입니다.")
    return start, min(end, size - 1)


def _etag_matches(header: str, etag: str) -> bool:
    """`If-None-Match`의 목록에 이 파일이 있는지(약한 비교)."""
    candidates = [value.strip() for value in header.split(",")]
    return "*" in candidates or etag in (value.removeprefix("W/") for value in candidates)


def file_response(
    request: Request, *, content: bytes, sha256: str, version: str, media_type: str, v: str | None
) -> Response:
    """해시를 확인한 바이트를 ETag·범위 요청 규칙으로 보낸다. `v`는 주소에 붙은 판이다."""
    size = len(content)
    etag = f'"{sha256}"'
    headers = {
        "ETag": etag,
        "Cache-Control": IMMUTABLE if v == version else REVALIDATE,
        "Accept-Ranges": "bytes",
    }
    if_none_match = request.headers.get("if-none-match")
    if if_none_match is not None and _etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)

    wanted = request.headers.get("range")
    # If-Range가 다르면 클라이언트가 가진 조각이 옛 파일의 것이므로 전체를 보낸다.
    if wanted is not None and request.headers.get("if-range", etag) == etag:
        try:
            chosen = byte_range(wanted, size)
        except ValueError:
            return error_response(
                416,
                "range_not_satisfiable",
                RANGE_NOT_SATISFIABLE_MESSAGE,
                headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
            )
        if chosen is not None:
            start, end = chosen
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            return Response(
                content=content[start : end + 1],
                status_code=206,
                headers=headers,
                media_type=media_type,
            )
    return Response(content=content, headers=headers, media_type=media_type)


router = APIRouter(include_in_schema=False)


@router.get("/tiles/{name:path}")
def get_tile(
    name: str,
    request: Request,
    store: Annotated[AnalysisStore, Depends(get_analysis_store)],
    v: str | None = None,
) -> Response:
    if name not in TILE_MEDIA_TYPES:
        raise AppError("not_found", FILE_NOT_FOUND_MESSAGE, 404)
    tile = require_snapshot(store).tile(name)
    return file_response(
        request,
        content=tile.content,
        sha256=tile.sha256,
        version=tile.version,
        media_type=tile.media_type,
        v=v,
    )
