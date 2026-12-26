"""확인할 사항 네 가지 (ADR-0006 "확인할 사항").

해당한다고 단정하지 않고, 근거 법은 겹치거나 가까운 유산의 종류에 맞춰 넣는다.
해당하는 유산이 없으면 문화유산과 자연유산의 조항을 함께 넣고, 표에 없는 종목만 있으면
법 이름 없이 관할 기관 확인으로 안내한다.
"""

from collections.abc import Sequence
from typing import Final

from chigis.display import display_measure
from chigis.zone import texts
from chigis.zone.designation import HeritageKind, classify_designation
from chigis.zone.heritage import SiteRef
from chigis.zone.models import CheckKey, CheckStatus, LawLink, ZoneCheck
from chigis.zone.texts import ZoneTexts

AREA_THRESHOLD_M2: Final = 30_000.0
# 요청의 주변 거리와 관계없이 법에서 정한 보존지역의 기본 한계를 쓴다.
PRESERVATION_RADIUS_M: Final = 500.0
_KIND_ORDER: Final[tuple[HeritageKind, ...]] = ("cultural", "natural", "registered")
_NO_SITE_KINDS: Final[tuple[HeritageKind, ...]] = ("cultural", "natural")


def _check(
    wording: ZoneTexts,
    key: CheckKey,
    status: CheckStatus,
    detail: str,
    laws: Sequence[LawLink],
) -> ZoneCheck:
    return ZoneCheck(
        key=key, status=status, title=wording.CHECK_TITLES[key], detail=detail, laws=list(laws)
    )


def _listing(wording: ZoneTexts, sites: Sequence[SiteRef]) -> str:
    return wording.format_heritage_list([(site.name, site.designation) for site in sites])


def _unknown(sites: Sequence[SiteRef]) -> list[str]:
    return [s.designation for s in sites if classify_designation(s.designation) is None]


def _kinds(sites: Sequence[SiteRef]) -> list[HeritageKind]:
    present = {classify_designation(site.designation) for site in sites}
    return [kind for kind in _KIND_ORDER if kind in present]


def _area_threshold(wording: ZoneTexts, area_m2: float) -> ZoneCheck:
    # 화면과 문장에 보이는 면적으로 판정한다(29,999.96㎡는 30,000.0㎡로 보인다).
    may_apply = display_measure(area_m2) >= AREA_THRESHOLD_M2
    return _check(
        wording,
        "area_threshold",
        "may_apply" if may_apply else "not_indicated",
        wording.area_threshold_detail(area_m2, may_apply=may_apply),
        wording.LAW_AREA_THRESHOLD,
    )


def _designated_overlap(wording: ZoneTexts, overlapping: Sequence[SiteRef]) -> ZoneCheck:
    if not overlapping:
        return _check(
            wording,
            "designated_overlap",
            "not_indicated",
            wording.designated_overlap_none_detail(),
            [wording.LAW_DESIGNATED_OVERLAP[kind] for kind in _NO_SITE_KINDS],
        )
    kinds = _kinds(overlapping)
    if kinds == ["registered"] and not _unknown(overlapping):
        permit = wording.PERMIT_REGISTERED
    elif "registered" in kinds:
        permit = wording.PERMIT_MIXED
    else:
        permit = wording.PERMIT_CULTURAL
    detail = wording.designated_overlap_detail(
        count=len(overlapping),
        listing=_listing(wording, overlapping),
        permit=permit,
        unknown_designations=_unknown(overlapping),
    )
    laws = [wording.LAW_DESIGNATED_OVERLAP[kind] for kind in kinds]
    return _check(wording, "designated_overlap", "may_apply", detail, laws)


def _preservation_area(wording: ZoneTexts, sites: Sequence[SiteRef]) -> ZoneCheck:
    within = [site for site in sites if site.distance_m <= PRESERVATION_RADIUS_M]
    counted = [s for s in within if classify_designation(s.designation) != "registered"]
    registered = len(within) - len(counted)

    if not counted:
        return _check(
            wording,
            "preservation_area",
            "not_indicated",
            wording.preservation_detail_none(registered_nearby=registered),
            [
                *(wording.LAW_PRESERVATION[kind] for kind in _NO_SITE_KINDS),
                wording.LAW_PRESERVATION_DIAGNOSIS,
            ],
        )
    detail = wording.preservation_detail_applies(
        count=len(counted),
        listing=_listing(wording, counted),
        registered_nearby=registered,
        unknown_designations=_unknown(counted),
    )
    laws = [wording.LAW_PRESERVATION[kind] for kind in _kinds(counted)]
    if laws:
        laws.append(wording.LAW_PRESERVATION_DIAGNOSIS)
    return _check(wording, "preservation_area", "may_apply", detail, laws)


def _buried_heritage_area(wording: ZoneTexts) -> ZoneCheck:
    return _check(
        wording,
        "buried_heritage_area",
        "unknown",
        wording.buried_heritage_detail(),
        wording.LAW_BURIED_HERITAGE,
    )


def build_checks(
    *,
    area_m2: float,
    overlapping: Sequence[SiteRef],
    sites: Sequence[SiteRef],
    wording: ZoneTexts = texts,
) -> list[ZoneCheck]:
    """확인할 사항 네 가지를 API 문서의 순서로 만든다.

    `overlapping`은 구역과 겹치는 유산, `sites`는 겹치는 것을 포함한 모든 유산과 거리다.
    """
    return [
        _area_threshold(wording, area_m2),
        _designated_overlap(wording, overlapping),
        _preservation_area(wording, sites),
        _buried_heritage_area(wording),
    ]
