"""응답의 언어 고르기. 영어를 먼저 원하면 영어, 그 밖에는 모두 한국어다."""

import re
from collections.abc import Mapping
from typing import Any, Final, Literal

from chigis.api.paths import API_V1_PREFIX

Language = Literal["ko", "en"]

# 브라우저가 보내는 값보다 훨씬 길다. 이보다 길면 읽지 않고 한국어로 답한다.
MAX_HEADER_LENGTH: Final = 200

_QVALUE: Final = re.compile(r"0(\.\d{0,3})?|1(\.0{0,3})?")


def is_translated_path(path: str) -> bool:
    """언어를 고르는 응답의 경로인지."""
    return path.startswith(f"{API_V1_PREFIX}/")


def _quality(parameters: list[str]) -> float | None:
    """`q=0.8`의 값. q가 없으면 1, 잘못 적혔으면 None(그 항목은 보지 않는다)."""
    for parameter in parameters:
        name, _, value = parameter.partition("=")
        if name.strip().lower() == "q":
            value = value.strip()
            return float(value) if _QVALUE.fullmatch(value) else None
    return 1.0


def pick_language(header: str | None) -> Language:
    """`Accept-Language` 값에서 언어를 고른다. q 값이 큰 것, 같으면 먼저 적힌 것이다.

    `en-US`도 영어다. 헤더가 없거나 `MAX_HEADER_LENGTH`자보다 길거나, `*`·다른 언어·q=0뿐이거나,
    영어보다 한국어를 먼저 원하면 한국어다.
    """
    if header is None or len(header) > MAX_HEADER_LENGTH:
        return "ko"
    best: Language = "ko"
    best_quality = 0.0
    for part in header.split(","):
        tag, *parameters = part.split(";")
        primary = tag.strip().split("-", 1)[0].lower()
        if primary not in ("ko", "en"):
            continue
        quality = _quality(parameters)
        if quality is not None and quality > best_quality:
            best, best_quality = ("en" if primary == "en" else "ko"), quality
    return best


def language_of(scope: Mapping[str, Any]) -> Language:
    """ASGI scope의 `Accept-Language`(여러 줄이면 이어 붙인다)로 고른 언어."""
    values = [
        value.decode("latin-1")
        for name, value in scope.get("headers", ())
        if name.lower() == b"accept-language"
    ]
    return pick_language(",".join(values)) if values else "ko"
