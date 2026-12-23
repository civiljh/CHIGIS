from typing import Final

API_PREFIX: Final = "/api"
API_V1_PREFIX: Final = f"{API_PREFIX}/v1"
DOCS_URL: Final = f"{API_PREFIX}/docs"
OPENAPI_URL: Final = f"{API_PREFIX}/openapi.json"


def is_api_path(path: str) -> bool:
    """`/api` 자체이거나 그 아래 경로인지 판단한다.

    정적 파일 조회는 중복 슬래시와 `.`, `..`를 정리한 뒤 파일을 찾는다. 같은 방식으로 먼저
    정리하지 않으면 `//api/x`나 `/a/../api/x`가 API 경로 검사를 피해 정적 파일로 넘어간다.
    대소문자를 구분하지 않는 파일시스템(Windows 등)을 고려해 대소문자는 무시한다.
    """
    segments: list[str] = []
    for segment in path.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if segments:
                segments.pop()
            continue
        segments.append(segment)
    return bool(segments) and segments[0].casefold() == API_PREFIX.lstrip("/")
