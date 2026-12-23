"""문구와 법령 링크를 한곳(`zone/texts.py`)에서 관리하는지, 단정하는 말이 없는지 확인한다."""

import re
from datetime import date

import pytest

from chigis.zone import texts
from chigis.zone.models import HERITAGE_TYPE_KEYS
from tests.zone.support import api_section, assert_no_assertions

HANGUL = re.compile(r"[가-힣]")


def test_the_law_check_date_is_the_day_the_adr_was_checked() -> None:
    assert date(2026, 12, 20) == texts.LAW_CHECKED_ON


def test_every_law_link_points_at_the_national_law_information_centre() -> None:
    laws = [
        *texts.LAW_AREA_THRESHOLD,
        *texts.LAW_DESIGNATED_OVERLAP.values(),
        *texts.LAW_PRESERVATION.values(),
        texts.LAW_PRESERVATION_DIAGNOSIS,
        *texts.LAW_BURIED_HERITAGE,
    ]

    for law in laws:
        assert law.url.startswith("https://www.law.go.kr/법령/")
        assert HANGUL.search(law.title)
        assert re.search(r"제\d+조", law.title)


def test_law_articles_match_the_adr_table() -> None:
    titles = {
        "area": [law.title for law in texts.LAW_AREA_THRESHOLD],
        "overlap": {kind: law.title for kind, law in texts.LAW_DESIGNATED_OVERLAP.items()},
        "preservation": {kind: law.title for kind, law in texts.LAW_PRESERVATION.items()},
        "diagnosis": texts.LAW_PRESERVATION_DIAGNOSIS.title,
        "buried": [law.title for law in texts.LAW_BURIED_HERITAGE],
    }

    assert titles["area"] == [
        "국가유산영향진단법 제9조제1항제1호",
        "국가유산영향진단법 시행령 제5조제1항",
    ]
    assert titles["overlap"] == {
        "cultural": (
            "문화유산의 보존 및 활용에 관한 법률 제35조(시·도지정과 문화유산자료는 제74조에서 준용)"
        ),
        "natural": "자연유산의 보존 및 활용에 관한 법률 제17조(시·도지정은 제42조에서 준용)",
        "registered": (
            "근현대문화유산의 보존 및 활용에 관한 법률 제17조·제18조(시·도등록은 제43조에서 준용)"
        ),
    }
    # 등록문화유산에는 보존지역(500m) 기준이 없다
    assert titles["preservation"] == {
        "cultural": "문화유산의 보존 및 활용에 관한 법률 제13조",
        "natural": "자연유산의 보존 및 활용에 관한 법률 제10조",
    }
    assert titles["diagnosis"] == "국가유산영향진단법 제17조"
    assert titles["buried"] == [
        "국가유산영향진단법 제9조제1항제2호·제3호",
        "국가유산영향진단법 시행령 제5조제2항",
    ]


def test_law_urls_name_the_right_law() -> None:
    assert texts.LAW_AREA_THRESHOLD[0].url == "https://www.law.go.kr/법령/국가유산영향진단법"
    assert texts.LAW_AREA_THRESHOLD[1].url == "https://www.law.go.kr/법령/국가유산영향진단법시행령"
    assert texts.LAW_DESIGNATED_OVERLAP["cultural"].url.endswith("/문화유산의보존및활용에관한법률")
    assert texts.LAW_DESIGNATED_OVERLAP["natural"].url.endswith("/자연유산의보존및활용에관한법률")
    assert texts.LAW_DESIGNATED_OVERLAP["registered"].url.endswith(
        "/근현대문화유산의보존및활용에관한법률"
    )


def test_check_titles_are_fixed_and_in_api_order() -> None:
    assert list(texts.CHECK_TITLES) == [
        "area_threshold",
        "designated_overlap",
        "preservation_area",
        "buried_heritage_area",
    ]


def test_type_names_match_the_api_doc() -> None:
    section = api_section(1)
    documented = dict(
        re.findall(r"`(\w+)`\(([^)]+)\)", section.split("유형 코드:")[1].split("\n")[0])
    )

    assert tuple(texts.TYPE_NAMES) == HERITAGE_TYPE_KEYS
    assert dict(texts.TYPE_NAMES) == documented


def test_terrain_order_and_names_follow_the_api_doc() -> None:
    assert [key for key, _, _ in texts.TERRAIN_LABELS] == [
        "elevation_m",
        "slope_deg",
        "dist_water_m",
    ]
    assert [unit for _, _, unit in texts.TERRAIN_LABELS] == ["m", "°", "m"]


def test_the_far_from_known_sites_message_is_the_one_the_coordinator_wrote() -> None:
    assert texts.FAR_FROM_KNOWN_SITES_MESSAGE == (
        "구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 "
        "이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 "
        "확인하세요."
    )


def test_area_threshold_detail_states_the_area_with_the_integer_part_only() -> None:
    # 문장의 면적은 응답에 실리는 값(0.1㎡)을 버린 것이다. 29,999.96㎡는 30,000.0㎡로 보이므로
    # 판정도 "이상"이다(`zone.checks`).
    below = texts.area_threshold_detail(29_999.94, may_apply=False)
    rounded_up = texts.area_threshold_detail(29_999.96, may_apply=True)
    at = texts.area_threshold_detail(30_000.0, may_apply=True)

    assert "29,999㎡" in below
    assert "30,000㎡" in rounded_up
    assert "30,000㎡" in at
    assert "3만㎡보다 좁" in below
    assert "3만㎡ 이상" in rounded_up
    assert "3만㎡ 이상" in at


@pytest.mark.parametrize(("area", "shown"), [(224.94, "224㎡"), (224.96, "225㎡")])
def test_every_area_in_a_sentence_is_the_shown_value_truncated(area: float, shown: str) -> None:
    assert shown in texts.warning_partly_water(area)
    assert shown in texts.warning_partly_outside(area, percent=1.0)
    assert f"육지 {shown}보다" in texts.warning_excavation_exceeds(requested_m2=900, land_m2=area)


def test_the_outside_share_stops_below_one_hundred_percent() -> None:
    assert "(99.9%)" in texts.warning_partly_outside(10.0, percent=99.9)
    assert "(99.9% 초과)" in texts.warning_partly_outside(10.0, percent=100.0)


@pytest.mark.parametrize("may_apply", [True, False])
def test_area_threshold_detail_always_explains_split_and_adjacent_development(
    may_apply: bool,
) -> None:
    detail = texts.area_threshold_detail(12_345.0, may_apply=may_apply)

    # 3만㎡ 이상은 "따집니다", 미만은 "따지므로"로 끝나므로 두 문장에 함께 있는 부분까지만 본다
    assert "나누어 개발하거나 이웃해 개발하면 전체 면적으로 따" in detail
    assert "관할 기관" in detail


def test_area_threshold_detail_below_the_threshold_is_the_sentence_the_coordinator_wrote() -> None:
    # 면적이 줄어드는 조건(유존지역·지표조사 면적 제외)은 "그린 면적만으로 정할 수 없다"의 이유가
    # 되지 않는다. 이유는 나누어·이웃해 개발하면 전체 면적으로 따진다는 것 하나다.
    assert texts.area_threshold_detail(12_345.6, may_apply=False) == (
        "그린 구역이 12,345㎡로 3만㎡보다 좁아, 지금 자료로는 이 면적 기준에 해당하지 않습니다. "
        "다만 같은 목적으로 나누어 개발하거나 이웃해 개발하면 전체 면적으로 따지므로, "
        "그린 면적만으로 대상 여부를 정할 수 없습니다. 관할 기관에 확인하세요."
    )


def test_area_threshold_detail_at_or_above_the_threshold_keeps_the_exclusion_note() -> None:
    detail = texts.area_threshold_detail(45_000.0, may_apply=True)

    assert detail == (
        "그린 구역이 45,000㎡로 3만㎡ 이상입니다. "
        "국가유산영향진단법의 영향진단 대상 면적 기준에 해당할 수 있습니다. "
        "다만 매장유산 유존지역과 이미 지표조사를 마친 지역의 면적은 빼고 "
        "따지고, 같은 목적으로 나누어 개발하거나 이웃해 개발하면 전체 면적으로 따집니다. "
        "실제 대상 여부는 관할 기관에 확인하세요."
    )


def test_designated_overlap_wording_uses_report_or_permit_as_the_brief_says() -> None:
    cultural = texts.designated_overlap_detail(
        count=1, listing="가(사적)", permit=texts.PERMIT_CULTURAL, unknown_designations=[]
    )
    registered = texts.designated_overlap_detail(
        count=1,
        listing="나(국가등록문화유산)",
        permit=texts.PERMIT_REGISTERED,
        unknown_designations=[],
    )

    assert "허가가 필요할 수 있습니다" in cultural
    assert "신고나 허가가 필요할 수 있습니다" in registered
    # 등록문화유산만 겹칠 때는 '허가'가 '신고나 허가'로만 나온다
    assert "허가" not in registered.replace("신고나 허가", "")


def test_designated_overlap_detail_names_designations_without_a_known_law() -> None:
    detail = texts.designated_overlap_detail(
        count=2,
        listing="가(사적), 나(새종목)",
        permit=texts.PERMIT_CULTURAL,
        unknown_designations=["새종목"],
    )

    assert "새종목" in detail
    assert "근거 법을 확인하지 못했습니다" in detail


def test_preservation_detail_lists_the_500_metre_basis_and_the_registered_note() -> None:
    applies = texts.preservation_detail_applies(
        count=2, listing="가(사적) 230m", registered_nearby=1
    )
    none = texts.preservation_detail_none(registered_nearby=0)

    assert "500m" in applies
    assert "시·도 조례" in applies
    assert "약식영향진단" in applies
    assert "등록문화유산 1건" in applies
    assert "등록문화유산" not in none
    assert "시·도 조례" in none


def test_preservation_detail_names_designations_without_a_known_law() -> None:
    unknown = texts.preservation_detail_applies(
        count=1, listing="나(새종목)", registered_nearby=0, unknown_designations=["새종목"]
    )
    known = texts.preservation_detail_applies(count=1, listing="가(사적)", registered_nearby=0)

    assert "새종목" in unknown
    assert "근거 법을 확인하지 못했습니다" in unknown
    assert "근거 법" not in known


def test_the_buried_heritage_detail_says_the_data_is_missing() -> None:
    detail = texts.buried_heritage_detail()

    assert "자료가 없어" in detail
    assert "관할 기관" in detail
    assert "면적과 관계없이" in detail


def test_format_heritage_list_shortens_long_lists() -> None:
    items = [(f"유산{i}", "사적") for i in range(8)]

    listing = texts.format_heritage_list(items)

    assert listing.startswith("유산0(사적), 유산1(사적)")
    assert "유산4(사적)" in listing
    assert "유산5" not in listing
    assert listing.endswith("외 3건")
    assert texts.format_heritage_list(items[:2]) == "유산0(사적), 유산1(사적)"


def test_recommendation_texts_cover_the_four_keys() -> None:
    assert set(texts.RECOMMENDATION_TEXTS) == {
        "consult_first",
        "onsite_review_first",
        "onsite_review_with_layout",
        "no_strong_signal",
    }
    assert "관할 기관과 먼저 협의" in texts.RECOMMENDATION_TEXTS["consult_first"]
    assert "전문가의 현장 확인을 우선 검토" in texts.RECOMMENDATION_TEXTS["onsite_review_first"]
    assert "현장 확인을 함께 검토" in texts.RECOMMENDATION_TEXTS["onsite_review_with_layout"]
    assert "유산이 없다는 뜻은 아닙니다" in texts.RECOMMENDATION_TEXTS["no_strong_signal"]


def test_warning_messages_state_the_numbers_they_are_about() -> None:
    assert "1만㎡" in texts.warning_smaller_than_cell()
    assert "1,340㎡" in texts.warning_partly_water(1_340.5)
    assert "2,500㎡" in texts.warning_partly_outside(2_500.9, percent=12.5)
    assert "12.5%" in texts.warning_partly_outside(2_500.9, percent=12.5)
    exceeds = texts.warning_excavation_exceeds(requested_m2=60_000.0, land_m2=51_000.4)
    assert "60,000㎡" in exceeds
    assert "51,000㎡" in exceeds


def test_recommendation_note_percentages_are_truncated_not_rounded() -> None:
    # 24.96%를 "25.0%… 기준(25%)에 못 미칩니다"로 쓰면 모순이다
    none = texts.recommendation_note_none("높음", 24.96, "보통", 49.97)

    assert "24.9%" in none
    assert "49.9%" in none
    assert "25.0%" not in none
    assert "50.0%" not in none
    assert "25.0%" in texts.recommendation_note_high("높음", 25.0)
    assert "50.0%" in texts.recommendation_note_middle("보통", 50.0)
    # 실수 오차 때문에 25%가 24.9%로 보이지 않는다
    assert "25.0%" in texts.recommendation_note_high("높음", 24.999999999999996)


def test_zone_limitations_are_plain_korean_sentences() -> None:
    assert len(texts.ZONE_LIMITATIONS) >= 4
    for sentence in texts.ZONE_LIMITATIONS:
        assert HANGUL.search(sentence)
    joined = " ".join(texts.ZONE_LIMITATIONS)
    assert "예측하지 않는다" in joined
    assert "법적 판단" in joined


def test_no_text_in_the_module_makes_an_assertion_about_permits_safety_or_absence() -> None:
    sample = [
        *texts.RECOMMENDATION_TEXTS.values(),
        *texts.CHECK_TITLES.values(),
        *texts.ZONE_LIMITATIONS,
        texts.FAR_FROM_KNOWN_SITES_MESSAGE,
        texts.warning_smaller_than_cell(),
        texts.warning_partly_water(10.0),
        texts.warning_partly_outside(10.0, percent=1.0),
        texts.warning_partly_outside(10.0, percent=100.0),
        texts.warning_excavation_exceeds(requested_m2=10.0, land_m2=5.0),
        texts.area_threshold_detail(40_000.0, may_apply=True),
        texts.area_threshold_detail(100.0, may_apply=False),
        texts.designated_overlap_detail(
            count=1, listing="가(사적)", permit=texts.PERMIT_CULTURAL, unknown_designations=["새"]
        ),
        texts.designated_overlap_detail(
            count=1, listing="가(등록)", permit=texts.PERMIT_REGISTERED, unknown_designations=[]
        ),
        texts.designated_overlap_detail(
            count=2, listing="가, 나", permit=texts.PERMIT_MIXED, unknown_designations=[]
        ),
        texts.designated_overlap_none_detail(),
        texts.preservation_detail_applies(count=1, listing="가(사적) 1m", registered_nearby=2),
        texts.preservation_detail_none(registered_nearby=1),
        texts.buried_heritage_detail(),
    ]

    for sentence in sample:
        assert_no_assertions(sentence)
