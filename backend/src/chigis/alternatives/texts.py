"""여러 구역을 합친 대안의 문장 (ADR-0019). 면적은 구역 분석처럼 보이는 값의 소수점 아래를 버린다.

구역 분석의 문구(`zone.texts`)를 그대로 쓰되, 합친 모양을 말하는 주의 네 가지는 "대안의 구역"으로
바꾸고, 합친 면적의 기준 설명과 대안에만 있는 주의 두 가지를 더한다. 구역이 하나뿐인 대안은
구역 분석의 문구를 쓴다. 영어판은 `alternatives.texts_en`이며 같은 이름과 인자를 쓴다
(`AlternativeTexts`). 문구를 바꾸면 함께 바꾼다.
"""

from typing import Final, Protocol

from chigis.zone.texts import CHECK_TITLES as CHECK_TITLES
from chigis.zone.texts import LAW_AREA_THRESHOLD as LAW_AREA_THRESHOLD
from chigis.zone.texts import LAW_BURIED_HERITAGE as LAW_BURIED_HERITAGE
from chigis.zone.texts import LAW_DESIGNATED_OVERLAP as LAW_DESIGNATED_OVERLAP
from chigis.zone.texts import LAW_PRESERVATION as LAW_PRESERVATION
from chigis.zone.texts import LAW_PRESERVATION_DIAGNOSIS as LAW_PRESERVATION_DIAGNOSIS
from chigis.zone.texts import PERMIT_CULTURAL as PERMIT_CULTURAL
from chigis.zone.texts import PERMIT_MIXED as PERMIT_MIXED
from chigis.zone.texts import PERMIT_REGISTERED as PERMIT_REGISTERED
from chigis.zone.texts import RECOMMENDATION_TEXTS as RECOMMENDATION_TEXTS
from chigis.zone.texts import TERRAIN_LABELS as TERRAIN_LABELS
from chigis.zone.texts import TYPE_NAMES as TYPE_NAMES
from chigis.zone.texts import ZoneTexts, whole_area
from chigis.zone.texts import area_threshold_detail as area_threshold_detail
from chigis.zone.texts import buried_heritage_detail as buried_heritage_detail
from chigis.zone.texts import designated_overlap_detail as designated_overlap_detail
from chigis.zone.texts import designated_overlap_none_detail as designated_overlap_none_detail
from chigis.zone.texts import format_heritage_list as format_heritage_list
from chigis.zone.texts import preservation_detail_applies as preservation_detail_applies
from chigis.zone.texts import preservation_detail_none as preservation_detail_none
from chigis.zone.texts import recommendation_note_consult as recommendation_note_consult
from chigis.zone.texts import recommendation_note_high as recommendation_note_high
from chigis.zone.texts import recommendation_note_middle as recommendation_note_middle
from chigis.zone.texts import recommendation_note_none as recommendation_note_none
from chigis.zone.texts import recommendation_note_weak_data as recommendation_note_weak_data
from chigis.zone.texts import warning_excavation_exceeds as warning_excavation_exceeds

FAR_FROM_KNOWN_SITES_MESSAGE: Final = (
    "대안의 구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 "
    "반영하므로 이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 "
    "확인하세요."
)


def merged_area_threshold_detail(
    area_m2: float, *, zone_count: int, may_apply: bool, each_below: bool
) -> str:
    """합친 면적의 3만㎡ 기준. `each_below`는 구역마다는 모두 기준보다 좁다는 뜻이다."""
    whole = whole_area(area_m2)
    if not may_apply:
        return (
            f"대안의 구역 {zone_count}개를 합쳐도 {whole}㎡로 3만㎡보다 좁아, "
            "지금 자료로는 이 면적 기준에 해당하지 않습니다. "
            "대안에 넣지 않은 구역이 같은 사업에 들어 있으면 함께 따지므로 관할 기관에 확인하세요."
        )
    lead = "구역마다는 3만㎡보다 좁지만, " if each_below else ""
    return (
        f"{lead}대안의 구역 {zone_count}개를 합치면 {whole}㎡로 3만㎡ 이상입니다. "
        "같은 목적으로 나누어 개발하거나 이웃해 개발하면 전체 면적으로 따지므로, "
        "국가유산영향진단법의 영향진단 대상 면적 기준에 해당할 수 있습니다. "
        "매장유산 유존지역과 이미 지표조사를 마친 지역의 면적은 빼고 따집니다. "
        "목적이 같은지, 이웃한 것으로 보는지와 실제 대상 여부는 관할 기관에 확인하세요."
    )


def warning_smaller_than_cell() -> str:
    return (
        "대안의 구역을 합친 면적이 격자 한 칸(1만㎡)보다 작아 결과가 대략적입니다. "
        "격자 크기는 계산 단위이며 위치 정확도를 뜻하지 않습니다."
    )


def warning_partly_water(excluded_m2: float) -> str:
    return (
        f"대안의 구역에 분석하지 않은 수면이 {whole_area(excluded_m2)}㎡ 있습니다. "
        "이 면적은 분석에서 빠졌으며, 수면이라 분석하지 않았다는 뜻일 뿐 "
        "유산이 없다는 뜻이 아닙니다."
    )


def warning_partly_outside(outside_m2: float, *, percent: float) -> str:
    share = "99.9% 초과" if percent >= 100 else f"{percent:.1f}%"
    return (
        f"대안의 구역 가운데 {whole_area(outside_m2)}㎡({share})가 분석 범위(경주시) 밖에 있어 "
        "안쪽만 분석했습니다."
    )


def warning_zones_overlap(overlap_m2: float) -> str:
    return (
        f"구역끼리 {whole_area(overlap_m2)}㎡ 겹칩니다. "
        "합친 면적에는 한 번만 넣었지만, 굴착 예상 면적과 부피에는 두 번 들어갈 수 있습니다."
    )


def warning_depth_missing(count: int) -> str:
    return f"굴착 깊이를 적지 않은 구역 {count}개는 굴착 부피에서 빠졌습니다."


class AlternativeTexts(ZoneTexts, Protocol):
    """대안 분석이 쓰는 문구 모듈(`alternatives.texts`, `alternatives.texts_en`)의 모양."""

    def merged_area_threshold_detail(
        self, area_m2: float, *, zone_count: int, may_apply: bool, each_below: bool
    ) -> str: ...
    def warning_zones_overlap(self, overlap_m2: float) -> str: ...
    def warning_depth_missing(self, count: int) -> str: ...
