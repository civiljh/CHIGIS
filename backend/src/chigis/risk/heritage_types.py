"""유산 유형(고분·불교·성곽·생활)과 국가유산청 분류에서 유형을 정하는 규칙 (ADR-0004).

분류는 순수 함수다. 속성이 없거나 중분류가 비어 있으면 유형을 추측하지 않고 `None`을 돌려준다.
규칙에 이름이 없는 중분류는 `living`이 되므로, 어떤 조합이 어디로 갔는지 표로 확인할 수 있게
`classify_with_reason`이 근거 문구를 함께 준다.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Final

from chigis.risk.params import Component


class HeritageType(StrEnum):
    TOMB = "tomb"
    BUDDHIST = "buddhist"
    FORTRESS = "fortress"
    LIVING = "living"


# 이 순서가 파일의 열·목록 순서다.
TYPE_ORDER: Final = (
    HeritageType.TOMB,
    HeritageType.BUDDHIST,
    HeritageType.FORTRESS,
    HeritageType.LIVING,
)
TYPE_NAMES: Final[Mapping[HeritageType, str]] = {
    HeritageType.TOMB: "고분·묘",
    HeritageType.BUDDHIST: "불교유산",
    HeritageType.FORTRESS: "성곽·관아",
    HeritageType.LIVING: "생활·생산·기타",
}
# 유형마다 설정된 요소. 표본이 모자라면 환경 요소는 계산할 때 건수로 뺀다(성곽·관아가 그렇다).
# 입지 규칙은 생활유적 연구에서 가져왔으므로 생활·생산·기타에만 쓴다.
TYPE_COMPONENTS: Final[Mapping[HeritageType, tuple[Component, ...]]] = {
    HeritageType.TOMB: (Component.ENVIRONMENT, Component.PROXIMITY),
    HeritageType.BUDDHIST: (Component.ENVIRONMENT, Component.PROXIMITY),
    HeritageType.FORTRESS: (Component.ENVIRONMENT, Component.PROXIMITY),
    HeritageType.LIVING: (Component.ENVIRONMENT, Component.PROXIMITY, Component.RULE),
}

# 위험도 계산에서 빼는 자연유산. 종목명 또는 대분류로 판단한다.
NATURAL_DESIGNATIONS: Final = frozenset({"천연기념물", "명승", "시도자연유산", "자연유산자료"})
NATURAL_MAJOR_CATEGORY: Final = "자연유산"

MID_TOMB: Final = "무덤"
MID_BUDDHIST_SCULPTURE: Final = "불교조각"
MID_RELIGION: Final = "종교신앙"
MINOR_BUDDHISM: Final = "불교"
MID_FORTRESS: Final = "정치국방"

REASON_TOMB: Final = f"중분류 {MID_TOMB}"
REASON_BUDDHIST_SCULPTURE: Final = f"중분류 {MID_BUDDHIST_SCULPTURE}"
REASON_BUDDHIST_RELIGION: Final = f"중분류 {MID_RELIGION} + 소분류 {MINOR_BUDDHISM}"
REASON_FORTRESS: Final = f"중분류 {MID_FORTRESS}"
REASON_OTHER: Final = "규칙에 없는 중분류(그 밖의 문화유산)"
REASON_NO_CATEGORY: Final = "중분류가 비어 있어 유형을 정하지 않음"


def clean_text(value: str | None) -> str | None:
    """앞뒤 공백을 지우고, 비어 있으면 None."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def is_natural_heritage(designation_name: str | None, category_major: str | None) -> bool:
    """천연기념물·명승·시도자연유산·자연유산자료이거나 대분류가 자연유산인가."""
    return (
        clean_text(designation_name) in NATURAL_DESIGNATIONS
        or clean_text(category_major) == NATURAL_MAJOR_CATEGORY
    )


def classify_with_reason(
    category_mid: str | None, category_minor: str | None
) -> tuple[HeritageType | None, str]:
    """중분류·소분류로 유형과 그 근거를 정한다. 중분류가 비어 있으면 `(None, 이유)`."""
    mid = clean_text(category_mid)
    minor = clean_text(category_minor)
    if mid is None:
        return None, REASON_NO_CATEGORY
    if mid == MID_TOMB:
        return HeritageType.TOMB, REASON_TOMB
    if mid == MID_BUDDHIST_SCULPTURE:
        return HeritageType.BUDDHIST, REASON_BUDDHIST_SCULPTURE
    if mid == MID_RELIGION and minor == MINOR_BUDDHISM:
        return HeritageType.BUDDHIST, REASON_BUDDHIST_RELIGION
    if mid == MID_FORTRESS:
        return HeritageType.FORTRESS, REASON_FORTRESS
    return HeritageType.LIVING, REASON_OTHER


def classify_heritage(category_mid: str | None, category_minor: str | None) -> HeritageType | None:
    """유형 코드. 중분류가 비어 있으면 추측하지 않고 None."""
    return classify_with_reason(category_mid, category_minor)[0]
