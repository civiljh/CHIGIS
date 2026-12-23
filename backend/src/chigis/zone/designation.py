"""지정 종목 이름으로 유산의 종류를 나눈다 (ADR-0006 "확인할 사항"의 종류 표).

유산 종류에 따라 근거 법이 다르다. 표에 없는 종목은 추측하지 않고 `None`을 돌려주며,
호출하는 쪽이 법 이름 없이 관할 기관 확인으로 안내한다.
"""

from collections.abc import Mapping
from typing import Final, Literal

HeritageKind = Literal["cultural", "natural", "registered"]

_KIND_BY_DESIGNATION: Final[Mapping[str, HeritageKind]] = {
    # 문화유산
    "국보": "cultural",
    "보물": "cultural",
    "사적": "cultural",
    "국가민속문화유산": "cultural",
    "시도유형문화유산": "cultural",
    "시도기념물": "cultural",
    "시도민속문화유산": "cultural",
    "문화유산자료": "cultural",
    # 자연유산
    "천연기념물": "natural",
    "명승": "natural",
    "시도자연유산": "natural",
    "자연유산자료": "natural",
    # 등록문화유산
    "국가등록문화유산": "registered",
    "시도등록문화유산": "registered",
}


def classify_designation(designation: str) -> HeritageKind | None:
    """종목 이름(앞뒤 공백 제외, 이름이 정확히 같아야 함)의 종류. 표에 없으면 None."""
    return _KIND_BY_DESIGNATION.get(designation.strip())
