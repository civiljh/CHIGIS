"""구역 분석에 나오는 모든 문구, 법령 링크, 법령을 확인한 날짜 (ADR-0006).

- 법령은 "확인할 사항"으로만 안내한다. 대상 여부와 허가 여부를 판단하지 않으므로 "해당할 수 있다"로
  쓰고, 허가됨·안전·유적 없음 같은 단정을 하지 않는다.
- 법령은 바뀔 수 있어 확인한 날짜(`LAW_CHECKED_ON`)를 응답에 함께 싣는다.
- 문장 안의 면적은 응답에 실리는 값(0.1㎡로 반올림)의 소수점 아래를 버린 정수다. 화면도 같은
  값을 버려 보여 주므로 문장과 화면의 면적이 같다. 3만㎡ 기준도 이 값으로 판정해 "30,000㎡로
  3만㎡보다 좁다" 같은 모순이 생기지 않는다(`zone.checks`).
- 영어판은 `zone.texts_en`이며 같은 이름과 인자를 쓴다(`ZoneTexts`). 문구를 바꾸면 함께 바꾼다.
"""

import math
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Final, Protocol

from chigis.display import display_measure, display_score
from chigis.zone.designation import HeritageKind
from chigis.zone.models import (
    CheckKey,
    HeritageTypeKey,
    LawLink,
    RecommendationKey,
    TerrainKey,
)

# 국가법령정보센터에서 원문을 확인한 날(ADR-0006).
LAW_CHECKED_ON: Final = date(2026, 12, 20)

_LAW_SITE: Final = "https://www.law.go.kr/법령/"
_IMPACT_ACT: Final = f"{_LAW_SITE}국가유산영향진단법"
_IMPACT_DECREE: Final = f"{_LAW_SITE}국가유산영향진단법시행령"
_CULTURAL_ACT: Final = f"{_LAW_SITE}문화유산의보존및활용에관한법률"
_NATURAL_ACT: Final = f"{_LAW_SITE}자연유산의보존및활용에관한법률"
_REGISTERED_ACT: Final = f"{_LAW_SITE}근현대문화유산의보존및활용에관한법률"

LAW_AREA_THRESHOLD: Final = (
    LawLink(title="국가유산영향진단법 제9조제1항제1호", url=_IMPACT_ACT),
    LawLink(title="국가유산영향진단법 시행령 제5조제1항", url=_IMPACT_DECREE),
)
LAW_DESIGNATED_OVERLAP: Final[Mapping[HeritageKind, LawLink]] = {
    "cultural": LawLink(
        title=(
            "문화유산의 보존 및 활용에 관한 법률 제35조(시·도지정과 문화유산자료는 제74조에서 준용)"
        ),
        url=_CULTURAL_ACT,
    ),
    "natural": LawLink(
        title="자연유산의 보존 및 활용에 관한 법률 제17조(시·도지정은 제42조에서 준용)",
        url=_NATURAL_ACT,
    ),
    "registered": LawLink(
        title=(
            "근현대문화유산의 보존 및 활용에 관한 법률 제17조·제18조(시·도등록은 제43조에서 준용)"
        ),
        url=_REGISTERED_ACT,
    ),
}
# 등록문화유산에는 보존지역(500m) 기준이 없다.
LAW_PRESERVATION: Final[Mapping[HeritageKind, LawLink]] = {
    "cultural": LawLink(title="문화유산의 보존 및 활용에 관한 법률 제13조", url=_CULTURAL_ACT),
    "natural": LawLink(title="자연유산의 보존 및 활용에 관한 법률 제10조", url=_NATURAL_ACT),
}
LAW_PRESERVATION_DIAGNOSIS: Final = LawLink(title="국가유산영향진단법 제17조", url=_IMPACT_ACT)
LAW_BURIED_HERITAGE: Final = (
    LawLink(title="국가유산영향진단법 제9조제1항제2호·제3호", url=_IMPACT_ACT),
    LawLink(title="국가유산영향진단법 시행령 제5조제2항", url=_IMPACT_DECREE),
)

CHECK_TITLES: Final[Mapping[CheckKey, str]] = {
    "area_threshold": "영향진단 대상 면적 기준",
    "designated_overlap": "지정·보호구역과 겹침",
    "preservation_area": "역사문화환경 보존지역",
    "buried_heritage_area": "매장유산 유존지역·고시 구역",
}

TYPE_NAMES: Final[Mapping[HeritageTypeKey, str]] = {
    "tomb": "고분·묘",
    "buddhist": "불교유산",
    "fortress": "성곽·관아",
    "living": "생활·생산·기타",
}

TERRAIN_LABELS: Final[tuple[tuple[TerrainKey, str, str], ...]] = (
    ("elevation_m", "표고", "m"),
    ("slope_deg", "경사", "°"),
    ("dist_water_m", "가장 가까운 하천까지 거리", "m"),
)

# 현상변경 허용기준에서 쓰는 말. 등록문화유산만 겹칠 때는 "허가" 대신 "신고나 허가"를 쓴다.
PERMIT_CULTURAL: Final = "허가"
PERMIT_REGISTERED: Final = "신고나 허가"
PERMIT_MIXED: Final = "허가(등록문화유산은 신고나 허가)"

RECOMMENDATION_TEXTS: Final[Mapping[RecommendationKey, str]] = {
    "consult_first": "계획을 확정하기 전에 관할 기관과 먼저 협의하는 것이 좋겠습니다.",
    "onsite_review_first": "계획 단계에서 전문가의 현장 확인을 우선 검토하세요.",
    "onsite_review_with_layout": "배치를 검토할 때 현장 확인을 함께 검토하세요.",
    "no_strong_signal": "지금 자료에서 두드러진 신호는 없습니다. 유산이 없다는 뜻은 아닙니다.",
}

_CRITERIA_NOTE: Final = "25%와 50%는 측정값이 아니라 공개된 판단 기준입니다."

# 구역 분석 결과에 함께 보여 줄 한계. API가 `ZoneContext.limitations`에 이어 붙여 쓸 수 있다.
ZONE_LIMITATIONS: Final = (
    "구역 분석은 그린 구역을 지금의 분석 결과에 겹쳐 본 계산이며, "
    "개발 뒤의 변화를 예측하지 않는다.",
    "굴착 면적과 '높음' 이상 구간의 겹침은 입력한 조건과 도형의 면적만 비교한 가정 기반 계산이다. "
    "매장 깊이 자료가 없어 깊이별 영향이나 유산이 훼손될 가능성은 판단하지 않는다.",
    "격자 100m는 계산 단위이며 위치 정확도가 아니다. 격자 한 칸보다 작은 구역의 결과는 대략적이다.",
    "확인할 사항은 관련 법령을 참고용으로 안내하는 것이며, 대상 여부나 허가 여부 같은 법적 판단을 "
    "하지 않는다. 최종 판단은 관계 기관과 전문가가 한다.",
    "지정구역과 보호구역 밖의 비지정 유적, 매장유산 유존지역과 고시 구역의 자료는 포함하지 않았다.",
)

FAR_FROM_KNOWN_SITES_MESSAGE: Final = (
    "구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 "
    "이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 "
    "확인하세요."
)

LISTED_HERITAGE_LIMIT: Final = 5


def whole_area(value: float) -> str:
    return f"{math.floor(display_measure(value)):,}"


def share_percent(value: float) -> str:
    # 등급표에서 더한 비율은 이미 소수 첫째 자리다. 표에 없는 비율은 점수처럼 버려야 50.06%를
    # "50.1%"로 부풀리지 않는다.
    return f"{display_score(value):.1f}"


def format_heritage_list(items: Sequence[tuple[str, str]]) -> str:
    """(이름, 종목) 목록을 "이름(종목), …"으로 쓰고, 많으면 앞의 다섯 건만 보여 준다."""
    shown = ", ".join(
        f"{name}({designation})" for name, designation in items[:LISTED_HERITAGE_LIMIT]
    )
    rest = len(items) - LISTED_HERITAGE_LIMIT
    return f"{shown} 외 {rest}건" if rest > 0 else shown


def area_threshold_detail(area_m2: float, *, may_apply: bool) -> str:
    whole = whole_area(area_m2)
    if may_apply:
        return (
            f"그린 구역이 {whole}㎡로 3만㎡ 이상입니다. "
            "국가유산영향진단법의 영향진단 대상 면적 기준에 해당할 수 있습니다. "
            "다만 매장유산 유존지역과 이미 지표조사를 마친 지역의 면적은 빼고 "
            "따지고, 같은 목적으로 나누어 개발하거나 이웃해 개발하면 전체 면적으로 따집니다. "
            "실제 대상 여부는 관할 기관에 확인하세요."
        )
    return (
        f"그린 구역이 {whole}㎡로 3만㎡보다 좁아, "
        "지금 자료로는 이 면적 기준에 해당하지 않습니다. "
        "다만 같은 목적으로 나누어 개발하거나 이웃해 개발하면 전체 면적으로 따지므로, "
        "그린 면적만으로 대상 여부를 정할 수 없습니다. 관할 기관에 확인하세요."
    )


def _unknown_law_note(unknown_designations: Sequence[str]) -> str:
    if not unknown_designations:
        return ""
    names = ", ".join(sorted(set(unknown_designations)))
    return f" {names} 종목은 근거 법을 확인하지 못했습니다. 관할 기관에 확인하세요."


def designated_overlap_detail(
    *, count: int, listing: str, permit: str, unknown_designations: Sequence[str]
) -> str:
    return (
        f"구역이 유산 {count}건의 지정구역 또는 보호구역과 겹칩니다: {listing}. "
        f"이 구역에서 건설공사 등으로 현상을 바꾸려면 현상변경 {permit}가 필요할 수 있습니다. "
        "해당 여부는 관할 기관이 판단하므로 계획 전에 협의하세요."
    ) + _unknown_law_note(unknown_designations)


def designated_overlap_none_detail() -> str:
    return (
        "지금 자료에는 구역과 겹치는 지정구역이나 보호구역이 없습니다. 이 자료에 없는 유산이나 "
        "지정 범위의 변경은 반영하지 못했으므로 관할 기관에 확인하세요."
    )


def _registered_note(registered_nearby: int) -> str:
    if registered_nearby <= 0:
        return ""
    return f" 등록문화유산 {registered_nearby}건은 보존지역 기준이 없어 세지 않았습니다."


def preservation_detail_applies(
    *, count: int, listing: str, registered_nearby: int, unknown_designations: Sequence[str] = ()
) -> str:
    return (
        f"구역에서 500m 안에 지정구역이나 보호구역이 있는 유산이 {count}건 있습니다: {listing}. "
        "역사문화환경 보존지역일 수 있습니다. 실제 범위는 시·도 조례로 정하며, 보존지역에서 "
        "건설공사를 하면 약식영향진단 대상이 될 수 있습니다. 관할 기관에 확인하세요."
        + _registered_note(registered_nearby)
        + _unknown_law_note(unknown_designations)
    )


def preservation_detail_none(*, registered_nearby: int) -> str:
    return (
        "지금 자료에는 구역에서 500m 안에 지정구역이나 보호구역이 있는 유산이 없습니다. "
        "보존지역의 실제 범위는 시·도 조례로 정하므로 관할 기관에 확인하세요."
        + _registered_note(registered_nearby)
    )


def buried_heritage_detail() -> str:
    return (
        "CHIGIS에는 매장유산 유존지역과 시가 고시한 구역의 자료가 없어 확인하지 못했습니다. "
        "이런 구역에서는 면적과 관계없이 영향진단 대상이 될 수 있으므로 관할 기관에 확인하세요."
    )


def recommendation_note_consult(listing: str) -> str:
    return f"구역이 지정구역 또는 보호구역과 겹칩니다: {listing}."


def recommendation_note_high(label: str, percent: float) -> str:
    return (
        f"'{label}' 이상 구간이 분석한 구역의 {share_percent(percent)}%로, "
        "기준(25% 이상)에 해당합니다. " + _CRITERIA_NOTE
    )


def recommendation_note_middle(label: str, percent: float) -> str:
    return (
        f"'{label}' 이상 구간이 분석한 구역의 {share_percent(percent)}%로, "
        "기준(50% 이상)에 해당합니다. " + _CRITERIA_NOTE
    )


def recommendation_note_none(
    high_label: str, high_percent: float, middle_label: str, middle_percent: float
) -> str:
    return (
        f"'{high_label}' 이상 구간은 {share_percent(high_percent)}%, '{middle_label}' 이상 구간은 "
        f"{share_percent(middle_percent)}%로 기준(각각 25%, 50%)에 못 미칩니다. " + _CRITERIA_NOTE
    )


def recommendation_note_weak_data(
    confidence_label: str, uncertainty_label: str, percent: float
) -> str:
    return (
        f"신뢰도가 '{confidence_label}' 이하이거나 불확실성이 '{uncertainty_label}' 이상인 면적이 "
        f"분석한 구역의 {share_percent(percent)}%입니다. 자료가 부족해 현장 확인이 더 중요합니다."
    )


def warning_smaller_than_cell() -> str:
    return (
        "구역이 격자 한 칸(1만㎡)보다 작아 결과가 대략적입니다. "
        "격자 크기는 계산 단위이며 위치 정확도를 뜻하지 않습니다."
    )


def warning_partly_water(excluded_m2: float) -> str:
    return (
        f"구역에 분석하지 않은 수면이 {whole_area(excluded_m2)}㎡ 있습니다. "
        "이 면적은 분석에서 빠졌으며, 수면이라 분석하지 않았다는 뜻일 뿐 "
        "유산이 없다는 뜻이 아닙니다."
    )


def warning_partly_outside(outside_m2: float, *, percent: float) -> str:
    # 분석한 땅이 조금이라도 있으면 "100.0%가 밖"이라고 쓰지 않는다.
    share = "99.9% 초과" if percent >= 100 else f"{percent:.1f}%"
    return (
        f"구역의 {whole_area(outside_m2)}㎡({share})가 분석 범위(경주시) 밖에 있어 "
        "안쪽만 분석했습니다."
    )


def warning_excavation_exceeds(*, requested_m2: float, land_m2: float) -> str:
    # 입력값은 올림, 육지 면적은 내림으로 적는다. 입력값이 육지보다 0.05㎡ 넘게 넓을 때만 쓰는
    # 문장이라 앞의 수가 언제나 크다.
    return (
        f"입력한 굴착 면적(건축면적 + 도로·기반시설 면적) {math.ceil(requested_m2):,}㎡가 분석한 "
        f"육지 {whole_area(land_m2)}㎡보다 넓어 육지 면적으로 줄여서 계산했습니다."
    )


class ZoneTexts(Protocol):
    """구역 분석이 쓰는 문구 모듈(`zone.texts`, `zone.texts_en`)의 모양.

    상수는 읽기만 하므로 속성으로 적는다(길이가 정해진 튜플도 맞는다).
    """

    @property
    def CHECK_TITLES(self) -> Mapping[CheckKey, str]: ...  # noqa: N802
    @property
    def TYPE_NAMES(self) -> Mapping[HeritageTypeKey, str]: ...  # noqa: N802
    @property
    def TERRAIN_LABELS(self) -> tuple[tuple[TerrainKey, str, str], ...]: ...  # noqa: N802
    @property
    def PERMIT_CULTURAL(self) -> str: ...  # noqa: N802
    @property
    def PERMIT_REGISTERED(self) -> str: ...  # noqa: N802
    @property
    def PERMIT_MIXED(self) -> str: ...  # noqa: N802
    @property
    def RECOMMENDATION_TEXTS(self) -> Mapping[RecommendationKey, str]: ...  # noqa: N802
    @property
    def LAW_AREA_THRESHOLD(self) -> tuple[LawLink, ...]: ...  # noqa: N802
    @property
    def LAW_DESIGNATED_OVERLAP(self) -> Mapping[HeritageKind, LawLink]: ...  # noqa: N802
    @property
    def LAW_PRESERVATION(self) -> Mapping[HeritageKind, LawLink]: ...  # noqa: N802
    @property
    def LAW_PRESERVATION_DIAGNOSIS(self) -> LawLink: ...  # noqa: N802
    @property
    def LAW_BURIED_HERITAGE(self) -> tuple[LawLink, ...]: ...  # noqa: N802
    @property
    def FAR_FROM_KNOWN_SITES_MESSAGE(self) -> str: ...  # noqa: N802

    def format_heritage_list(self, items: Sequence[tuple[str, str]]) -> str: ...
    def area_threshold_detail(self, area_m2: float, *, may_apply: bool) -> str: ...
    def designated_overlap_detail(
        self, *, count: int, listing: str, permit: str, unknown_designations: Sequence[str]
    ) -> str: ...
    def designated_overlap_none_detail(self) -> str: ...
    def preservation_detail_applies(
        self,
        *,
        count: int,
        listing: str,
        registered_nearby: int,
        unknown_designations: Sequence[str] = ...,
    ) -> str: ...
    def preservation_detail_none(self, *, registered_nearby: int) -> str: ...
    def buried_heritage_detail(self) -> str: ...
    def recommendation_note_consult(self, listing: str) -> str: ...
    def recommendation_note_high(self, label: str, percent: float) -> str: ...
    def recommendation_note_middle(self, label: str, percent: float) -> str: ...
    def recommendation_note_none(
        self, high_label: str, high_percent: float, middle_label: str, middle_percent: float
    ) -> str: ...
    def recommendation_note_weak_data(
        self, confidence_label: str, uncertainty_label: str, percent: float
    ) -> str: ...
    def warning_smaller_than_cell(self) -> str: ...
    def warning_partly_water(self, excluded_m2: float) -> str: ...
    def warning_partly_outside(self, outside_m2: float, *, percent: float) -> str: ...
    def warning_excavation_exceeds(self, *, requested_m2: float, land_m2: float) -> str: ...
