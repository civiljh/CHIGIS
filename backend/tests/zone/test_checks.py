"""확인할 사항 네 가지(ADR-0006)의 상태, 문구, 근거 법을 확인한다."""

import pytest

from chigis.zone import texts
from chigis.zone.checks import build_checks
from chigis.zone.heritage import SiteRef
from chigis.zone.models import ZoneCheck
from tests.zone.support import assert_no_assertions

CULTURAL_OVERLAP = texts.LAW_DESIGNATED_OVERLAP["cultural"]
NATURAL_OVERLAP = texts.LAW_DESIGNATED_OVERLAP["natural"]
REGISTERED_OVERLAP = texts.LAW_DESIGNATED_OVERLAP["registered"]
CULTURAL_RADIUS = texts.LAW_PRESERVATION["cultural"]
NATURAL_RADIUS = texts.LAW_PRESERVATION["natural"]
DIAGNOSIS = texts.LAW_PRESERVATION_DIAGNOSIS


def ref(designation: str, distance_m: float = 0.0, code: str = "T1") -> SiteRef:
    return SiteRef(
        code=code, name=f"시험용 유산 {code}", designation=designation, distance_m=distance_m
    )


def checks(
    area_m2: float = 1_000.0, overlapping: tuple[SiteRef, ...] = (), sites: tuple[SiteRef, ...] = ()
) -> dict[str, ZoneCheck]:
    # 겹치는 유산은 거리 0인 유산 목록에도 들어 있다
    result = build_checks(area_m2=area_m2, overlapping=overlapping, sites=sites or overlapping)
    return {check.key: check for check in result}


def test_there_are_always_four_checks_in_the_order_of_the_api_doc() -> None:
    result = build_checks(area_m2=1_000.0, overlapping=(), sites=())

    assert [check.key for check in result] == [
        "area_threshold",
        "designated_overlap",
        "preservation_area",
        "buried_heritage_area",
    ]
    assert [check.title for check in result] == list(texts.CHECK_TITLES.values())


@pytest.mark.parametrize(
    ("area", "status"),
    [
        (29_999.94, "not_indicated"),  # 29,999.9㎡로 보인다
        (29_999.99, "may_apply"),  # 30,000.0㎡로 보인다
        (30_000.0, "may_apply"),
        (30_000.01, "may_apply"),
    ],
)
def test_the_area_threshold_starts_at_30000_square_metres(area: float, status: str) -> None:
    check = checks(area)["area_threshold"]

    assert check.status == status
    assert check.detail == texts.area_threshold_detail(area, may_apply=status == "may_apply")
    assert check.laws == list(texts.LAW_AREA_THRESHOLD)


def test_without_an_overlap_both_the_cultural_and_natural_laws_are_offered() -> None:
    check = checks()["designated_overlap"]

    assert check.status == "not_indicated"
    assert check.laws == [CULTURAL_OVERLAP, NATURAL_OVERLAP]
    assert check.detail == texts.designated_overlap_none_detail()


@pytest.mark.parametrize(
    ("designation", "law", "permit"),
    [
        ("사적", CULTURAL_OVERLAP, "허가"),
        ("천연기념물", NATURAL_OVERLAP, "허가"),
        ("국가등록문화유산", REGISTERED_OVERLAP, "신고나 허가"),
    ],
)
def test_an_overlap_cites_only_the_law_of_that_kind(
    designation: str, law: object, permit: str
) -> None:
    check = checks(overlapping=(ref(designation),))["designated_overlap"]

    assert check.status == "may_apply"
    assert check.laws == [law]
    assert f"현상변경 {permit}가 필요할 수 있습니다" in check.detail
    assert f"시험용 유산 T1({designation})" in check.detail


def test_registered_heritage_alone_never_says_only_permit() -> None:
    check = checks(overlapping=(ref("시도등록문화유산"),))["designated_overlap"]

    assert "허가" not in check.detail.replace("신고나 허가", "")


def test_a_mix_of_kinds_cites_each_law_once_in_a_fixed_order() -> None:
    overlapping = (
        ref("국가등록문화유산", code="T1"),
        ref("천연기념물", code="T2"),
        ref("보물", code="T3"),
        ref("국보", code="T4"),
    )

    check = checks(overlapping=overlapping)["designated_overlap"]

    assert check.laws == [CULTURAL_OVERLAP, NATURAL_OVERLAP, REGISTERED_OVERLAP]
    assert "허가(등록문화유산은 신고나 허가)가 필요할 수 있습니다" in check.detail
    assert "4건" in check.detail


def test_an_unknown_designation_gets_no_law_but_is_still_flagged() -> None:
    check = checks(overlapping=(ref("보호수"),))["designated_overlap"]

    assert check.status == "may_apply"
    assert check.laws == []
    assert "보호수" in check.detail
    assert "근거 법을 확인하지 못했습니다" in check.detail
    assert "관할 기관" in check.detail


def test_known_and_unknown_designations_together_cite_the_known_law_only() -> None:
    check = checks(overlapping=(ref("사적", code="T1"), ref("보호수", code="T2")))[
        "designated_overlap"
    ]

    assert check.laws == [CULTURAL_OVERLAP]
    assert "보호수 종목은 근거 법을 확인하지 못했습니다" in check.detail


@pytest.mark.parametrize(
    ("distance", "status"),
    [(499.0, "may_apply"), (500.0, "may_apply"), (501.0, "not_indicated")],
)
def test_the_preservation_area_is_checked_within_500_metres(distance: float, status: str) -> None:
    check = checks(sites=(ref("사적", distance),))["preservation_area"]

    assert check.status == status


def test_an_overlapped_site_counts_for_the_preservation_area() -> None:
    check = checks(overlapping=(ref("사적"),))["preservation_area"]

    assert check.status == "may_apply"
    assert "1건" in check.detail


@pytest.mark.parametrize(
    ("designation", "laws"),
    [
        ("보물", [CULTURAL_RADIUS, DIAGNOSIS]),
        ("명승", [NATURAL_RADIUS, DIAGNOSIS]),
    ],
)
def test_the_preservation_area_cites_the_law_of_that_kind_and_the_diagnosis(
    designation: str, laws: list[object]
) -> None:
    check = checks(sites=(ref(designation, 100.0),))["preservation_area"]

    assert check.laws == laws
    assert "역사문화환경 보존지역일 수 있습니다" in check.detail
    assert f"시험용 유산 T1({designation})" in check.detail


def test_cultural_and_natural_sites_cite_both_laws() -> None:
    sites = (ref("천연기념물", 10.0, "T1"), ref("사적", 20.0, "T2"))

    check = checks(sites=sites)["preservation_area"]

    assert check.laws == [CULTURAL_RADIUS, NATURAL_RADIUS, DIAGNOSIS]
    assert "2건" in check.detail


def test_registered_heritage_does_not_make_a_preservation_area() -> None:
    check = checks(sites=(ref("국가등록문화유산", 10.0),))["preservation_area"]

    assert check.status == "not_indicated"
    assert check.laws == [CULTURAL_RADIUS, NATURAL_RADIUS, DIAGNOSIS]
    assert "등록문화유산 1건은 보존지역 기준이 없어 세지 않았습니다" in check.detail


def test_registered_heritage_is_left_out_of_the_count_and_mentioned() -> None:
    sites = (ref("사적", 30.0, "T1"), ref("국가등록문화유산", 10.0, "T2"))

    check = checks(sites=sites)["preservation_area"]

    assert check.status == "may_apply"
    assert "1건 있습니다" in check.detail
    assert "시험용 유산 T2" not in check.detail
    assert "등록문화유산 1건은" in check.detail


def test_without_a_site_nearby_both_laws_are_offered() -> None:
    check = checks(sites=(ref("사적", 3_000.0),))["preservation_area"]

    assert check.status == "not_indicated"
    assert check.laws == [CULTURAL_RADIUS, NATURAL_RADIUS, DIAGNOSIS]
    assert check.detail == texts.preservation_detail_none(registered_nearby=0)


def test_only_unknown_designations_nearby_are_flagged_without_any_law() -> None:
    check = checks(sites=(ref("보호수", 100.0),))["preservation_area"]

    assert check.status == "may_apply"
    assert check.laws == []
    assert "근거 법을 확인하지 못했습니다" in check.detail


def test_buried_heritage_is_always_unknown() -> None:
    for sites in ((), (ref("사적", 0.0),)):
        check = checks(area_m2=100_000.0, sites=sites)["buried_heritage_area"]

        assert check.status == "unknown"
        assert check.detail == texts.buried_heritage_detail()
        assert check.laws == list(texts.LAW_BURIED_HERITAGE)


def test_long_lists_of_sites_are_shortened_in_the_sentences() -> None:
    sites = tuple(ref("사적", 0.0, f"T{i}") for i in range(8))

    result = checks(overlapping=sites)

    for key in ("designated_overlap", "preservation_area"):
        assert "외 3건" in result[key].detail
        assert "8건" in result[key].detail


@pytest.mark.parametrize("designation", ["사적", "천연기념물", "국가등록문화유산", "보호수"])
@pytest.mark.parametrize("area", [100.0, 30_000.0, 1_000_000.0])
def test_no_check_makes_an_assertion_about_permits_safety_or_absence(
    designation: str, area: float
) -> None:
    for overlapping in ((), (ref(designation),)):
        for check in build_checks(area_m2=area, overlapping=overlapping, sites=overlapping):
            assert check.status in {"may_apply", "not_indicated", "unknown"}
            assert_no_assertions(check.detail)
            assert_no_assertions(check.title)
