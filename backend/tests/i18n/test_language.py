"""`Accept-Language`에서 언어를 고르는 규칙 (ADR-0014)."""

import pytest

from chigis.i18n.language import (
    MAX_HEADER_LENGTH,
    Language,
    is_translated_path,
    language_of,
    pick_language,
)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "ko"),
        ("", "ko"),
        ("ko", "ko"),
        ("ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7", "ko"),
        ("en", "en"),
        ("en-US", "en"),
        ("EN-gb", "en"),
        ("en-US,en;q=0.9", "en"),
        ("ko;q=0.5, en;q=0.8", "en"),
        ("en;q=0.5,ko;q=0.5", "en"),
        ("ko;q=0.5,en;q=0.5", "ko"),
        ("en;q=0", "ko"),
        ("en;q=0, ko;q=0", "ko"),
        ("*", "ko"),
        ("fr-FR,fr;q=0.9", "ko"),
        ("fr, en;q=0.3", "en"),
        ("english", "ko"),
        ("en;q=abc", "ko"),
        ("en;q=2", "ko"),
        (",,;;", "ko"),
        ("en" + " " * MAX_HEADER_LENGTH, "ko"),
    ],
)
def test_pick_language(header: str | None, expected: Language) -> None:
    assert pick_language(header) == expected


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ([], "ko"),
        ([(b"accept-language", b"en")], "en"),
        # 헤더가 둘이면 이어 붙여 읽는다.
        ([(b"accept-language", b"ko;q=0.1"), (b"accept-language", b"en")], "en"),
        ([(b"accept-language", "영어".encode())], "ko"),
    ],
)
def test_language_of_reads_the_request_headers(
    headers: list[tuple[bytes, bytes]], expected: Language
) -> None:
    assert language_of({"type": "http", "headers": headers}) == expected


@pytest.mark.parametrize(
    ("path", "translated"),
    [
        ("/api/v1/meta", True),
        ("/api/v1/zones/analyze", True),
        ("/api/v1", False),
        ("/api/openapi.json", False),
        ("/api/docs", False),
        ("/tiles/risk/1/2/3.pbf", False),
        ("/", False),
    ],
)
def test_only_api_v1_paths_are_translated(path: str, translated: bool) -> None:
    assert is_translated_path(path) is translated
