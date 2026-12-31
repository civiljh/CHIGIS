"""문장 틀(`phrases/*.tsv`, `한국어<TAB>English`)과 낱말표를 읽는다. `#` 줄은 설명이다.

한국어 틀은 결과 파일과 응답을 만드는 코드의 문장을 그대로 옮긴 것이다. 그 코드의 문장이
바뀌면 여기도 함께 바꾼다(시험이 코드의 문장을 만들어 확인한다).
"""

from collections.abc import Iterator
from functools import cache
from importlib import resources
from typing import Final

from chigis.i18n.names import CLASS_LABELS, heritage_names
from chigis.i18n.templates import Phrasebook

PHRASE_FILES: Final = (
    "analysis",
    "comparison",
    "maps",
    "datasets",
    "quality",
    "errors",
    "timeline",
    "literature",
    "laws",
    "runs",
    "workflow",
)

# `{이름:종류}` 자리에 들어가는 낱말. 문장 안에서 쓰는 꼴이다.
_VOCABULARIES: Final = {
    "model": {
        "랜덤 포레스트": "Random Forest",
        "XGBoost": "XGBoost",
        "두 모델의 평균": "the average of the two models",
        "둘레 값": "the ring values",
    },
    "method": {"전체 지수": "full index", "환경 요소만 쓴 점수": "environment-only score"},
    "layer": {
        "국가지정유산": "National designated heritage",
        "시도지정유산": "Provincial designated heritage",
        "국가등록문화유산": "National registered cultural heritage",
        "시도등록문화유산": "Provincial registered cultural heritage",
        "국가지정유산보호구역": "National designated heritage protection zone",
        "시도지정유산보호구역": "Provincial designated heritage protection zone",
    },
    "problem": {
        "같은 주소가 두 번 있습니다": "Duplicate addresses",
        "이름이 없는 도로명코드가 있습니다": "Road-name codes without a name",
        "이름이 없는 법정동코드가 있습니다": "Legal-district codes without a name",
        "우편번호가 다섯 자리가 아닌 주소가 있습니다": (
            "Addresses whose postal code is not five digits"
        ),
        "없는 주소를 가리키는 관련 지번이 있습니다": (
            "Related lot numbers pointing to missing addresses"
        ),
        "없는 주소를 가리키는 건물 좌표가 있습니다": (
            "Building coordinates pointing to missing addresses"
        ),
        "건물 좌표가 경주시 밖입니다": "Building coordinates outside Gyeongju",
        "번지 좌표가 경주시 밖입니다": "Lot-number coordinates outside Gyeongju",
        "주소 목록에 없는 도로 이름이 있습니다": "Road names not in the address list",
    },
}


def read_phrases(name: str) -> Iterator[tuple[str, str]]:
    path = resources.files("chigis.i18n").joinpath("phrases", f"{name}.tsv")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            korean, english = line.split("\t")
            yield korean, english


def all_phrases() -> list[tuple[str, str]]:
    """틀 파일의 틀에 지표 등급 이름과 경계 레이어 이름을 더한 것."""
    phrases = [pair for name in PHRASE_FILES for pair in read_phrases(name)]
    phrases += CLASS_LABELS.items()
    # 품질 검사의 항목처럼 낱말 하나만 보낼 때도 옮긴다(틀에 같은 말이 있으면 틀이 먼저다).
    known = {korean for korean, _ in phrases}
    words = _VOCABULARIES["layer"]
    return phrases + [(korean, english) for korean, english in words.items() if korean not in known]


def vocabularies() -> dict[str, dict[str, str]]:
    """`{이름:종류}` 자리의 낱말표. 유산 이름은 번역 표를 쓴다."""
    return {**_VOCABULARIES, "heritage": heritage_names()}


@cache
def phrasebook() -> Phrasebook:
    """서버가 만드는 글의 틀 모음. 처음 쓸 때 한 번 읽는다."""
    return Phrasebook(all_phrases(), vocabularies())
