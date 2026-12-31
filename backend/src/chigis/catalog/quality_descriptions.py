"""국가유산 설명문(`khs_heritage_descriptions`)의 품질 검사. 순수 함수다.

`heritages`는 결과 파일의 `heritages` 목록이다. 항목에는 유산 코드만 담는다(경계가 없는 유산은
영어 이름이 번역 표에 없어 이름을 담으면 영어 화면에 한글이 남는다).
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from chigis.catalog.quality import (
    QualityCheck,
    check_count_change,
    check_not_empty,
    make_check,
)


def counts_of(heritages: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """건수: 유산, 한국어 설명문, 영어 설명문."""
    return {
        "heritages": len(heritages),
        "korean_texts": sum(1 for h in heritages if h["ko"]["text"] is not None),
        "english_texts": sum(1 for h in heritages if _english_text(h) is not None),
    }


def _english_text(heritage: Mapping[str, Any]) -> Any:
    english = heritage["en"]
    return None if english is None else english["text"]


def missing_of(heritages: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """값이 없는 유산의 코드: 한국어 설명문, 영어 설명문, 관리번호."""
    return {
        "korean_text": [h["code"] for h in heritages if h["ko"]["text"] is None],
        "english_text": [h["code"] for h in heritages if _english_text(h) is None],
        "detail_no": [h["code"] for h in heritages if h["detail_no"] is None],
    }


def _check_unique(list_codes: Sequence[str]) -> QualityCheck:
    duplicated = sorted(code for code, count in Counter(list_codes).items() if count > 1)
    if not duplicated:
        return make_check("unique_code", "pass", 0, 0, "유산 코드가 중복되지 않습니다.")
    return make_check(
        "unique_code",
        "warn",
        len(duplicated),
        0,
        f"목록에 겹치는 유산 코드가 {len(duplicated)}개 있습니다. 한 번씩만 담았습니다.",
        duplicated,
    )


def _check_missing(
    check_id: str, codes: Sequence[str], *, passed: str, missing: str
) -> QualityCheck:
    """값이 없는 유산(`codes`)이 있으면 경고와 목록."""
    if not codes:
        return make_check(check_id, "pass", 0, 0, passed)
    return make_check(check_id, "warn", len(codes), 0, missing.format(n=len(codes)), codes)


def run_description_checks(
    heritages: Sequence[Mapping[str, Any]],
    *,
    list_codes: Sequence[str],
    boundary_codes: Sequence[str],
    previous_counts: Mapping[str, int] | None,
) -> list[QualityCheck]:
    """`list_codes`는 목록의 도시 항목 코드(겹친 것 포함)다."""
    listed = set(list_codes)
    missing = missing_of(heritages)
    return [
        check_not_empty(len(heritages)),
        _check_unique(list_codes),
        _check_missing(
            "korean_text",
            missing["korean_text"],
            passed="모든 유산에 한국어 설명문이 있습니다.",
            missing="한국어 설명문이 없는 유산이 {n}건 있습니다.",
        ),
        _check_missing(
            "english_text",
            missing["english_text"],
            passed="모든 유산에 영어 설명문이 있습니다.",
            missing="영어 설명문이 없는 유산이 {n}건 있습니다.",
        ),
        _check_missing(
            "detail_no",
            missing["detail_no"],
            passed="모든 유산에 관리번호(ccbaCpno)가 있습니다.",
            missing="관리번호(ccbaCpno)가 없는 유산이 {n}건 있습니다.",
        ),
        check_count_change(counts_of(heritages), previous_counts),
        _check_missing(
            "boundary_listed",
            sorted(set(boundary_codes) - listed),
            passed="경계가 있는 유산이 모두 목록에 있습니다.",
            missing="경계가 있는 유산 가운데 목록에 없는 것이 {n}건 있습니다.",
        ),
    ]
