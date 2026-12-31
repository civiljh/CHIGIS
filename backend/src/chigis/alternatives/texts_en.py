"""`alternatives.texts`의 영어판. 같은 이름과 인자를 쓰고 문장의 수도 모두 같다(ADR-0014)."""

from typing import Final

from chigis.zone.texts import whole_area
from chigis.zone.texts_en import CHECK_TITLES as CHECK_TITLES
from chigis.zone.texts_en import LAW_AREA_THRESHOLD as LAW_AREA_THRESHOLD
from chigis.zone.texts_en import LAW_BURIED_HERITAGE as LAW_BURIED_HERITAGE
from chigis.zone.texts_en import LAW_DESIGNATED_OVERLAP as LAW_DESIGNATED_OVERLAP
from chigis.zone.texts_en import LAW_PRESERVATION as LAW_PRESERVATION
from chigis.zone.texts_en import LAW_PRESERVATION_DIAGNOSIS as LAW_PRESERVATION_DIAGNOSIS
from chigis.zone.texts_en import PERMIT_CULTURAL as PERMIT_CULTURAL
from chigis.zone.texts_en import PERMIT_MIXED as PERMIT_MIXED
from chigis.zone.texts_en import PERMIT_REGISTERED as PERMIT_REGISTERED
from chigis.zone.texts_en import RECOMMENDATION_TEXTS as RECOMMENDATION_TEXTS
from chigis.zone.texts_en import TERRAIN_LABELS as TERRAIN_LABELS
from chigis.zone.texts_en import TYPE_NAMES as TYPE_NAMES
from chigis.zone.texts_en import area_threshold_detail as area_threshold_detail
from chigis.zone.texts_en import buried_heritage_detail as buried_heritage_detail
from chigis.zone.texts_en import designated_overlap_detail as designated_overlap_detail
from chigis.zone.texts_en import designated_overlap_none_detail as designated_overlap_none_detail
from chigis.zone.texts_en import format_heritage_list as format_heritage_list
from chigis.zone.texts_en import preservation_detail_applies as preservation_detail_applies
from chigis.zone.texts_en import preservation_detail_none as preservation_detail_none
from chigis.zone.texts_en import recommendation_note_consult as recommendation_note_consult
from chigis.zone.texts_en import recommendation_note_high as recommendation_note_high
from chigis.zone.texts_en import recommendation_note_middle as recommendation_note_middle
from chigis.zone.texts_en import recommendation_note_none as recommendation_note_none
from chigis.zone.texts_en import recommendation_note_weak_data as recommendation_note_weak_data
from chigis.zone.texts_en import warning_excavation_exceeds as warning_excavation_exceeds

_ACT: Final = "National Heritage Impact Diagnosis Act"

FAR_FROM_KNOWN_SITES_MESSAGE: Final = (
    "There is no designated heritage within 3 km of the alternative's zones. Risk also reflects "
    "the distance to known heritage sites, so it can be low in places like this. This does not "
    "mean there is no heritage. Check environmental similarity as well."
)


def merged_area_threshold_detail(
    area_m2: float, *, zone_count: int, may_apply: bool, each_below: bool
) -> str:
    whole = whole_area(area_m2)
    if not may_apply:
        return (
            f"Even combined, the {zone_count} zones of the alternative cover {whole} m², smaller "
            "than 30,000 m², so with the current data it does not meet this area threshold. Zones "
            "that belong to the same project but are not in the alternative count as well, so "
            "check with the responsible authority."
        )
    lead = (
        "Each zone on its own is smaller than 30,000 m², but combined, the"
        if each_below
        else "Combined, the"
    )
    return (
        f"{lead} {zone_count} zones of the alternative cover {whole} m², which is 30,000 m² or "
        "more. Because development for the same purpose that is split into parts or carried out "
        "on neighboring land counts by its total area, it may meet the area threshold for heritage "
        f"impact diagnosis under the {_ACT}. Areas with recorded buried heritage and areas where "
        "a surface survey has already been done are left out of the count. Check with the "
        "responsible authority whether the purpose is the same, whether the zones count as "
        "neighboring and whether the threshold actually applies."
    )


def warning_smaller_than_cell() -> str:
    return (
        "The combined area of the alternative's zones is smaller than one cell (10,000 m²), so "
        "the results are rough. The cell size is a unit of calculation and does not mean "
        "positional accuracy."
    )


def warning_partly_water(excluded_m2: float) -> str:
    return (
        f"The alternative's zones have {whole_area(excluded_m2)} m² of water that was not "
        "analyzed. This area is left out of the analysis. It only means that it was not analyzed "
        "because it is water, not that there is no heritage."
    )


def warning_partly_outside(outside_m2: float, *, percent: float) -> str:
    share = "more than 99.9%" if percent >= 100 else f"{percent:.1f}%"
    return (
        f"{whole_area(outside_m2)} m² ({share}) of the alternative's zones is outside the "
        "analysis area (Gyeongju), so only the part inside was analyzed."
    )


def warning_zones_overlap(overlap_m2: float) -> str:
    return (
        f"The zones overlap each other by {whole_area(overlap_m2)} m². The combined area counts "
        "it only once, but the expected excavation area and volume may count it twice."
    )


def warning_depth_missing(count: int) -> str:
    zones = (
        "zone without an excavation depth is"
        if count == 1
        else ("zones without an excavation depth are")
    )
    return f"{count} {zones} left out of the excavation volume."
