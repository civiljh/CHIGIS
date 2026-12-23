from typing import Any

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon, box

from chigis.catalog import quality
from chigis.catalog.quality import (
    BOUNDARY_REQUIRED_COLUMNS,
    QualityCheck,
    check_area_consistency,
    check_attribute_join,
    check_bounds,
    check_code_format,
    check_count_change,
    check_crs,
    check_geometry_valid,
    check_not_empty,
    check_required_fields,
    check_unique_code,
    has_failure,
    run_attribute_checks,
    run_boundary_checks,
    skipped,
    summarize,
)
from chigis.geo.crs import lonlat_to_analysis

CODE_A = "11900000000000137"
CODE_B = "12900000000000237"
CODE_C = "21900000000000337"
X0, Y0 = 1_153_000.0, 1_760_000.0  # EPSG:5179의 경주시 안쪽 임의 위치


def row(
    code: str = CODE_A, *, zone: str = "designated", area: float = 10_000.0, **more: Any
) -> dict[str, Any]:
    base = {
        "heritage_code": code,
        "designation_code": "11",
        "designation_name": "국보",
        "name": "시험용",
        "area_attr_m2": area,
        "zone_kind": zone,
        "source_layer": "국가지정유산",
        "geometry": box(X0, Y0, X0 + 100, Y0 + 100),
    }
    return base | more


def frame_of(rows: list[dict[str, Any]], crs: str | None = "EPSG:5179") -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(pd.DataFrame(rows), geometry="geometry", crs=crs)


def only(check: QualityCheck, status: str) -> QualityCheck:
    assert check.status == status, check
    return check


def test_check_result_has_the_documented_fields() -> None:
    result = check_not_empty(3)

    assert list(result.model_dump(mode="json")) == [
        "check_id",
        "status",
        "value",
        "expected",
        "message",
        "items",
    ]


def test_summary_counts_statuses_and_never_scores() -> None:
    checks = [check_not_empty(1), check_not_empty(0), skipped("x", "이유")]

    assert summarize(checks) == {"pass": 1, "warn": 1, "fail": 1}
    assert has_failure(checks)
    assert not has_failure(checks[:1] + checks[2:])


def test_long_item_lists_are_shortened_with_a_count() -> None:
    result = check_code_format([f"bad{n}" for n in range(60)])

    assert result.status == "fail"
    assert result.value == 60
    assert len(result.items) == quality.MAX_ITEMS + 1
    assert result.items[-1] == "… 외 10건"


def test_not_empty() -> None:
    assert only(check_not_empty(1), "pass").value == 1
    failed = only(check_not_empty(0), "fail")
    assert "0건" in failed.message


def test_required_fields_pass_warn_fail() -> None:
    good = frame_of([row(), row(CODE_B)])
    blank = frame_of([row(), row(CODE_B, name="  ")])
    missing = good.drop(columns="name")
    no_geometry = good.copy()
    no_geometry.loc[0, "geometry"] = None

    only(check_required_fields(good, BOUNDARY_REQUIRED_COLUMNS, geometry="geometry"), "pass")
    warned = only(
        check_required_fields(blank, BOUNDARY_REQUIRED_COLUMNS, geometry="geometry"), "warn"
    )
    assert warned.items == ["name: 1건"]
    failed = only(
        check_required_fields(missing, BOUNDARY_REQUIRED_COLUMNS, geometry="geometry"), "fail"
    )
    assert failed.items == ["name"]
    geometry = only(
        check_required_fields(no_geometry, BOUNDARY_REQUIRED_COLUMNS, geometry="geometry"), "warn"
    )
    assert geometry.items == ["geometry: 1건"]


def test_unique_code_is_checked_within_the_zone_only() -> None:
    same_code_two_zones = frame_of([row(), row(zone="protection")])
    duplicated = frame_of([row(), row()])

    only(check_unique_code(same_code_two_zones, code="heritage_code", group="zone_kind"), "pass")
    warned = only(check_unique_code(duplicated, code="heritage_code", group="zone_kind"), "warn")
    assert warned.items == [f"designated:{CODE_A} ×2"]
    assert "합치지 않았습니다" in warned.message
    flat = pd.DataFrame({"heritage_code": [CODE_A, CODE_A, CODE_B]})
    assert only(check_unique_code(flat, code="heritage_code", group=None), "warn").items == [
        f"{CODE_A} ×2"
    ]
    assert (
        "검사하지 못했습니다"
        in only(check_unique_code(flat, code="missing", group=None), "warn").message
    )


@pytest.mark.parametrize("bad", ["123", "1190000000000013a", "", None, 11900000000000137])
def test_code_format_rejects_anything_but_seventeen_digits(bad: object) -> None:
    only(check_code_format([CODE_A, CODE_B]), "pass")
    failed = only(check_code_format([CODE_A, bad]), "fail")
    assert failed.value == 1


def test_crs_pass_and_fail_without_guessing() -> None:
    only(check_crs({"a": "EPSG:5179", "b": "EPSG:5179"}), "pass")
    wrong = only(check_crs({"a": "EPSG:5179", "b": "EPSG:5186"}), "fail")
    assert wrong.items == ["b: EPSG:5186"]
    missing = only(check_crs({"a": "EPSG:5179", "b": None}), "fail")
    assert missing.items == ["b"]
    assert "추측하지 않" in missing.message
    only(check_crs({}), "fail")
    only(check_crs({"a": "알 수 없음: 시험용 투영"}), "fail")


def test_geometry_validity_is_reported_not_repaired() -> None:
    bow_tie = Polygon([(X0, Y0), (X0 + 10, Y0 + 10), (X0 + 10, Y0), (X0, Y0 + 10)])
    frame = frame_of([row(), row(CODE_B, geometry=bow_tie)])

    only(check_geometry_valid(frame_of([row()])), "pass")
    warned = only(check_geometry_valid(frame), "warn")

    assert warned.value == 1
    assert warned.items[0].startswith(f"{CODE_B} (국가지정유산): Self-intersection")
    assert not frame.geometry.iloc[1].is_valid
    assert "고치지 않았습니다" in warned.message


def test_bounds_flag_items_outside_gyeongju_and_skip_without_a_crs() -> None:
    inside = frame_of([row()])
    outside = frame_of([row(CODE_B, geometry=box(1_000_000, 2_000_000, 1_000_100, 2_000_100))])

    only(check_bounds(inside), "pass")
    warned = only(check_bounds(pd_concat(inside, outside)), "warn")
    assert warned.items == [f"{CODE_B} (국가지정유산)"]
    assert "검사하지 못했습니다" in only(check_bounds(frame_of([row()], crs=None)), "warn").message


def test_bounds_catch_items_between_the_narrow_box_and_the_geo_module_limit() -> None:
    east, north = lonlat_to_analysis(130.2, 35.8)  # geo.crs는 받아들이지만 경주시 범위 밖
    elsewhere = frame_of([row(CODE_B, geometry=box(east, north, east + 100, north + 100))])

    warned = only(check_bounds(elsewhere), "warn")

    assert warned.items == [f"{CODE_B} (국가지정유산)"]


def test_bounds_do_not_count_missing_geometry_as_outside() -> None:
    frame = frame_of([row(), row(CODE_B, geometry=None)])

    only(check_bounds(frame), "pass")


def pd_concat(*frames: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        pd.concat(frames, ignore_index=True), geometry="geometry", crs=frames[0].crs
    )


def test_area_consistency_uses_the_attribute_as_reference_with_a_ten_percent_tolerance() -> None:
    def tall(height: float) -> Polygon:
        return box(X0, Y0, X0 + 10, Y0 + height)

    on_edge = frame_of([row(geometry=tall(110), area=1000.0)])  # 계산 1100㎡, 정확히 10%
    over = frame_of([row(geometry=tall(111), area=1000.0)])  # 계산 1110㎡, 11%
    under = frame_of([row(geometry=tall(89), area=1000.0)])  # 계산 890㎡, 11%

    only(check_area_consistency(on_edge), "pass")
    only(check_area_consistency(over), "warn")
    only(check_area_consistency(under), "warn")


def test_area_attribute_of_zero_counts_as_a_mismatch_and_is_mentioned() -> None:
    frame = frame_of(
        [row(area=0.0), row(CODE_B, area=10_000.0), row(CODE_C, zone="protection", area=1.0)]
    )

    warned = only(check_area_consistency(frame), "warn")

    assert warned.value == 2
    assert "속성 면적이 0인 항목이 1건" in warned.message
    assert "designated 1건" in warned.message
    assert "protection 1건" in warned.message
    assert warned.items[0].startswith(f"{CODE_A} (국가지정유산): 속성 0㎡ / 계산 10000.0㎡")


def test_area_check_ignores_missing_values_and_skips_when_it_cannot_run() -> None:
    frame = frame_of([row(area=float("nan")), row(CODE_B)])

    only(check_area_consistency(frame), "pass")
    assert (
        "검사하지 못했습니다"
        in only(check_area_consistency(frame_of([row()], crs=None)), "warn").message
    )
    assert (
        "열이 없습니다"
        in only(
            check_area_consistency(frame_of([row()]).drop(columns="area_attr_m2")), "warn"
        ).message
    )


def test_count_change_warns_only_when_a_count_drops_more_than_ten_percent() -> None:
    previous = {"designated": 100, "protection": 50, "gone": 0}

    only(check_count_change({"designated": 5}, None), "pass")
    only(check_count_change({"designated": 90, "protection": 50}, previous), "pass")
    only(check_count_change({"designated": 120, "protection": 50}, previous), "pass")
    warned = only(check_count_change({"designated": 89, "protection": 50}, previous), "warn")
    assert warned.items == ["designated: 100건 → 89건"]
    missing_zone = only(check_count_change({"designated": 100}, previous), "warn")
    assert missing_zone.items == ["protection: 50건 → 0건"]


def test_attribute_join_reports_the_linked_share() -> None:
    full = only(check_attribute_join([CODE_A, CODE_B, CODE_A], [CODE_A, CODE_B, CODE_C]), "pass")
    partial = only(check_attribute_join([CODE_A, CODE_B, CODE_C], [CODE_A, CODE_B]), "warn")

    assert full.value == 100.0
    assert partial.value == pytest.approx(66.7)
    assert partial.items == [CODE_C]
    assert "3개 중 2개(66.7%)" in partial.message
    assert "검사하지 못했습니다" in only(check_attribute_join([], [CODE_A]), "warn").message


def test_boundary_checks_run_in_a_fixed_order_and_pass_on_clean_data() -> None:
    frame = frame_of([row(), row(CODE_A, zone="protection"), row(CODE_B)])

    checks = run_boundary_checks(frame, {"국가지정유산": "EPSG:5179"}, None)

    assert [c.check_id for c in checks] == [
        "not_empty",
        "required_fields",
        "unique_code",
        "code_format",
        "crs",
        "geometry_valid",
        "bounds",
        "area_consistency",
        "count_change",
    ]
    assert {c.status for c in checks} == {"pass"}


def test_a_failed_crs_check_makes_spatial_checks_report_that_they_did_not_run() -> None:
    checks = {
        c.check_id: c
        for c in run_boundary_checks(frame_of([row()], crs=None), {"국가지정유산": None}, None)
    }

    assert checks["crs"].status == "fail"
    for dependent in ("bounds", "area_consistency"):
        assert checks[dependent].status == "warn"
        assert "좌표계 검사가 통과하지 않았습니다" in checks[dependent].message
    assert has_failure(checks.values())


def test_empty_boundary_fails_not_empty_only() -> None:
    empty = frame_of([row()]).iloc[0:0]

    checks = run_boundary_checks(empty, {"국가지정유산": "EPSG:5179"}, None)

    assert [c.check_id for c in checks if c.status == "fail"] == ["not_empty"]


def attributes(*codes: str) -> dict[str, dict[str, object]]:
    record = {
        "name": "시험용",
        "designation_name": "국보",
        "category_major": "유적건조물",
        "category_mid": "종교신앙",
        "address": "경북 경주시 시험로 1",
        "designated_on": "1962-12-20",
    }
    return {code: dict(record) for code in codes}


def test_attribute_checks_pass_on_clean_data() -> None:
    checks = run_attribute_checks(
        attributes(CODE_A, CODE_B),
        boundary_codes=[CODE_A, CODE_B],
        list_codes=[CODE_A, CODE_B],
        previous_counts={"records": 2},
    )

    assert [c.check_id for c in checks] == [
        "not_empty",
        "required_fields",
        "unique_code",
        "code_format",
        "count_change",
        "attribute_join",
    ]
    assert {c.status for c in checks} == {"pass"}


def test_attribute_checks_flag_gaps_without_failing() -> None:
    records = attributes(CODE_A)
    records[CODE_A]["address"] = None

    checks = {
        c.check_id: c
        for c in run_attribute_checks(
            records,
            boundary_codes=[CODE_A, CODE_B],
            list_codes=[CODE_A, CODE_A],
            previous_counts={"records": 10},
        )
    }

    assert {name: c.status for name, c in checks.items() if c.status != "pass"} == {
        "required_fields": "warn",
        "unique_code": "warn",
        "count_change": "warn",
        "attribute_join": "warn",
    }


def test_no_attribute_records_fails_not_empty_and_skips_the_rest_safely() -> None:
    checks = run_attribute_checks({}, boundary_codes=[CODE_A], list_codes=[], previous_counts=None)

    by_id = {c.check_id: c for c in checks}
    assert by_id["not_empty"].status == "fail"
    assert "레코드가 없습니다" in by_id["required_fields"].message
    assert "목록 항목이 없습니다" in by_id["unique_code"].message
    assert by_id["attribute_join"].value == 0.0
