"""`zone.texts`의 영어판. 같은 이름과 인자를 쓴다(`zone.texts.ZoneTexts`, ADR-0014).

뜻과 세기는 한국어와 같고 문장의 수도 모두 같다. 유산 이름과 종목은 번역 표(`chigis.i18n.names`)로
옮기며 표에 없으면 한국어 그대로 둔다. 영어 법 이름은 참고용이며 공식 이름이 아니고, 링크는
한국어 원문을 가리킨다.
"""

import math
from collections.abc import Mapping, Sequence
from typing import Final

from chigis.i18n import names
from chigis.i18n.report import note_untranslated
from chigis.zone import texts
from chigis.zone.designation import HeritageKind
from chigis.zone.models import (
    CheckKey,
    HeritageTypeKey,
    LawLink,
    RecommendationKey,
    TerrainKey,
)


def _law(korean: LawLink, title: str) -> LawLink:
    return LawLink(title=title, url=korean.url)


_IMPACT_ACT: Final = "National Heritage Impact Diagnosis Act"
_IMPACT_DECREE: Final = f"Enforcement Decree of the {_IMPACT_ACT}"
_CULTURAL_ACT: Final = "Act on the Preservation and Utilization of Cultural Heritage"
_NATURAL_ACT: Final = "Act on the Preservation and Utilization of Natural Heritage"
_REGISTERED_ACT: Final = (
    "Act on the Preservation and Utilization of Modern and Contemporary Cultural Heritage"
)

LAW_AREA_THRESHOLD: Final = (
    _law(texts.LAW_AREA_THRESHOLD[0], f"{_IMPACT_ACT}, Article 9(1)1"),
    _law(texts.LAW_AREA_THRESHOLD[1], f"{_IMPACT_DECREE}, Article 5(1)"),
)
LAW_DESIGNATED_OVERLAP: Final[Mapping[HeritageKind, LawLink]] = {
    "cultural": _law(
        texts.LAW_DESIGNATED_OVERLAP["cultural"],
        f"{_CULTURAL_ACT}, Article 35 (applied mutatis mutandis to provincially designated "
        "heritage and Cultural Heritage Materials by Article 74)",
    ),
    "natural": _law(
        texts.LAW_DESIGNATED_OVERLAP["natural"],
        f"{_NATURAL_ACT}, Article 17 (applied mutatis mutandis to provincially designated "
        "heritage by Article 42)",
    ),
    "registered": _law(
        texts.LAW_DESIGNATED_OVERLAP["registered"],
        f"{_REGISTERED_ACT}, Articles 17 and 18 (applied mutatis mutandis to provincially "
        "registered heritage by Article 43)",
    ),
}
LAW_PRESERVATION: Final[Mapping[HeritageKind, LawLink]] = {
    "cultural": _law(texts.LAW_PRESERVATION["cultural"], f"{_CULTURAL_ACT}, Article 13"),
    "natural": _law(texts.LAW_PRESERVATION["natural"], f"{_NATURAL_ACT}, Article 10"),
}
LAW_PRESERVATION_DIAGNOSIS: Final = _law(
    texts.LAW_PRESERVATION_DIAGNOSIS, f"{_IMPACT_ACT}, Article 17"
)
LAW_BURIED_HERITAGE: Final = (
    _law(texts.LAW_BURIED_HERITAGE[0], f"{_IMPACT_ACT}, Article 9(1)2 and 3"),
    _law(texts.LAW_BURIED_HERITAGE[1], f"{_IMPACT_DECREE}, Article 5(2)"),
)

CHECK_TITLES: Final[Mapping[CheckKey, str]] = {
    "area_threshold": "Area threshold for impact diagnosis",
    "designated_overlap": "Overlap with designated areas and protection zones",
    "preservation_area": "Historic and cultural environment preservation area",
    "buried_heritage_area": (
        "Areas with recorded buried heritage and areas designated by public notice"
    ),
}

TYPE_NAMES: Final[Mapping[HeritageTypeKey, str]] = {
    "tomb": "Tombs",
    "buddhist": "Buddhist heritage",
    "fortress": "Fortresses and government offices",
    "living": "Settlement, production and other",
}

TERRAIN_LABELS: Final[tuple[tuple[TerrainKey, str, str], ...]] = (
    ("elevation_m", "Elevation", "m"),
    ("slope_deg", "Slope", "°"),
    ("dist_water_m", "Distance to the nearest water", "m"),
)

PERMIT_CULTURAL: Final = "a permit for alterations"
PERMIT_REGISTERED: Final = "a notification or permit for alterations"
PERMIT_MIXED: Final = (
    "a permit for alterations (a notification or permit for registered cultural heritage)"
)

RECOMMENDATION_TEXTS: Final[Mapping[RecommendationKey, str]] = {
    "consult_first": (
        "We suggest consulting the responsible authority first, before finalizing the plan."
    ),
    "onsite_review_first": "At the planning stage, consider an on-site check by experts first.",
    "onsite_review_with_layout": "When reviewing the layout, consider an on-site check as well.",
    "no_strong_signal": (
        "The current data shows no notable signal. This does not mean there is no heritage."
    ),
}

_CRITERIA_NOTE: Final = "The 25% and 50% figures are published criteria, not measurements."

FAR_FROM_KNOWN_SITES_MESSAGE: Final = (
    "There is no designated heritage within 3 km of the zone. Risk also reflects the distance to "
    "known heritage sites, so it can be low in places like this. This does not mean there is no "
    "heritage. Check environmental similarity as well."
)


def _translated(korean: str, table: Mapping[str, str], location: str) -> str:
    english = table.get(korean)
    if english is None:
        note_untranslated(location)
        return korean
    return english


def _label(korean: str) -> str:
    return _translated(korean, names.CLASS_LABELS, "zones/analyze:recommendation.notes[]")


def _plural(count: int, one: str, many: str) -> str:
    return one if count == 1 else many


def format_heritage_list(items: Sequence[tuple[str, str]]) -> str:
    """(이름, 종목) 목록을 "Name (Designation), …"으로 쓰고, 많으면 앞의 다섯 건만 보여 준다.

    영어 이름에 쉼표가 있으면 항목을 세미콜론으로 나눈다.
    """
    location = "zones/analyze:checks[].detail"
    shown_items = [
        f"{_translated(name, names.heritage_names(), location)} "
        f"({_translated(designation, names.term_names(), location)})"
        for name, designation in items[: texts.LISTED_HERITAGE_LIMIT]
    ]
    separator = "; " if any("," in item for item in shown_items) else ", "
    shown = separator.join(shown_items)
    rest = len(items) - texts.LISTED_HERITAGE_LIMIT
    return f"{shown} and {rest} more" if rest > 0 else shown


def area_threshold_detail(area_m2: float, *, may_apply: bool) -> str:
    whole = texts.whole_area(area_m2)
    if may_apply:
        return (
            f"The drawn zone is {whole} m², which is 30,000 m² or more. It may meet the area "
            f"threshold for heritage impact diagnosis under the {_IMPACT_ACT}. However, areas "
            "with recorded buried heritage and areas where a surface survey has already been done "
            "are left out of the count, and if development for the same purpose is split into "
            "parts or carried out on neighboring land, the total area counts. Check with the "
            "responsible authority whether it actually applies."
        )
    return (
        f"The drawn zone is {whole} m², smaller than 30,000 m², so with the current data it does "
        "not meet this area threshold. However, if development for the same purpose is split "
        "into parts or carried out on neighboring land, the total area counts, so the drawn area "
        "alone cannot decide whether it applies. Check with the responsible authority."
    )


def _unknown_law_note(unknown_designations: Sequence[str]) -> str:
    if not unknown_designations:
        return ""
    location = "zones/analyze:checks[].detail"
    found = ", ".join(
        _translated(name, names.term_names(), location)
        for name in sorted(set(unknown_designations))
    )
    return (
        f" We could not confirm the legal basis for the {found} category. Check with the "
        "responsible authority."
    )


def designated_overlap_detail(
    *, count: int, listing: str, permit: str, unknown_designations: Sequence[str]
) -> str:
    return (
        f"The zone overlaps the designated area or protection zone of {count} heritage "
        f"{_plural(count, 'site', 'sites')}: {listing}. Changing the current state of this area, "
        f"for example by construction work, may require {permit}. The responsible authority "
        "decides whether this applies, so consult them before planning."
    ) + _unknown_law_note(unknown_designations)


def designated_overlap_none_detail() -> str:
    return (
        "The current data has no designated area or protection zone that overlaps the zone. "
        "Heritage that is not in this data and changes to designated extents are not reflected, "
        "so check with the responsible authority."
    )


def _registered_note(registered_nearby: int) -> str:
    if registered_nearby <= 0:
        return ""
    return (
        f" Also, {registered_nearby} registered cultural heritage "
        f"{_plural(registered_nearby, 'site is', 'sites are')} not counted, because there is no "
        "preservation area standard for registered cultural heritage."
    )


def preservation_detail_applies(
    *, count: int, listing: str, registered_nearby: int, unknown_designations: Sequence[str] = ()
) -> str:
    return (
        f"There {_plural(count, 'is', 'are')} {count} heritage {_plural(count, 'site', 'sites')} "
        f"with a designated area or protection zone within 500 m of the zone: {listing}. This may "
        "be a historic and cultural environment preservation area. The actual extent is set by "
        "provincial or metropolitan ordinance, and construction work in a preservation area may "
        "be subject to a simplified impact diagnosis. Check with the responsible authority."
        + _registered_note(registered_nearby)
        + _unknown_law_note(unknown_designations)
    )


def preservation_detail_none(*, registered_nearby: int) -> str:
    return (
        "The current data has no heritage with a designated area or protection zone within 500 m "
        "of the zone. The actual extent of a preservation area is set by provincial or "
        "metropolitan ordinance, so check with the responsible authority."
        + _registered_note(registered_nearby)
    )


def buried_heritage_detail() -> str:
    return (
        "CHIGIS has no data on areas with recorded buried heritage or areas designated by the "
        "city's public notice, so this could not be checked. In such areas, a project may be "
        "subject to heritage impact diagnosis whatever its size, so check with the responsible "
        "authority."
    )


def recommendation_note_consult(listing: str) -> str:
    return f"The zone overlaps a designated area or protection zone: {listing}."


def recommendation_note_high(label: str, percent: float) -> str:
    return (
        f"Areas rated '{_label(label)}' or above make up {texts.share_percent(percent)}% of the "
        f"analyzed zone, which meets the criterion (25% or more). {_CRITERIA_NOTE}"
    )


def recommendation_note_middle(label: str, percent: float) -> str:
    return (
        f"Areas rated '{_label(label)}' or above make up {texts.share_percent(percent)}% of the "
        f"analyzed zone, which meets the criterion (50% or more). {_CRITERIA_NOTE}"
    )


def recommendation_note_none(
    high_label: str, high_percent: float, middle_label: str, middle_percent: float
) -> str:
    return (
        f"Areas rated '{_label(high_label)}' or above are {texts.share_percent(high_percent)}% "
        f"and areas rated '{_label(middle_label)}' or above are "
        f"{texts.share_percent(middle_percent)}%, below the criteria (25% and 50%). "
        f"{_CRITERIA_NOTE}"
    )


def recommendation_note_weak_data(
    confidence_label: str, uncertainty_label: str, percent: float
) -> str:
    return (
        f"Areas where confidence is '{_label(confidence_label)}' or lower or uncertainty is "
        f"'{_label(uncertainty_label)}' or higher make up {texts.share_percent(percent)}% of the "
        "analyzed zone. Because data is lacking, an on-site check is more important."
    )


def warning_smaller_than_cell() -> str:
    return (
        "The zone is smaller than one cell (10,000 m²), so the results are rough. The cell size "
        "is a unit of calculation and does not mean positional accuracy."
    )


def warning_partly_water(excluded_m2: float) -> str:
    return (
        f"The zone has {texts.whole_area(excluded_m2)} m² of water that was not analyzed. This "
        "area is left out of the analysis. It only means that it was not analyzed because it is "
        "water, not that there is no heritage."
    )


def warning_partly_outside(outside_m2: float, *, percent: float) -> str:
    share = "more than 99.9%" if percent >= 100 else f"{percent:.1f}%"
    return (
        f"{texts.whole_area(outside_m2)} m² ({share}) of the zone is outside the analysis area "
        "(Gyeongju), so only the part inside was analyzed."
    )


def warning_excavation_exceeds(*, requested_m2: float, land_m2: float) -> str:
    return (
        "The excavation area you entered (building footprint + road and infrastructure area), "
        f"{math.ceil(requested_m2):,} m², is larger than the analyzed land of "
        f"{texts.whole_area(land_m2)} m², so it was reduced to the land area for the calculation."
    )
