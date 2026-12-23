"""유산 준비: 위치 구역 선택, 제외 이유, 격자 겹침, 몰림 보정."""

from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from chigis.risk.errors import RiskInputError
from chigis.risk.heritage_types import HeritageType
from chigis.risk.sites import (
    ZONE_DESIGNATED,
    ZONE_PROTECTION,
    ExcludedReason,
    HeritageData,
    HeritageRecord,
    classification_table,
    crowding_weights,
    load_heritage,
    neighbor_matrix,
    polygon_overlap,
    select_sites,
    zone_flags,
)
from tests.risk import synthetic as syn

A = syn.fake_code("11", 1)
B = syn.fake_code("12", 2)
C = syn.fake_code("13", 3)


def build(
    tmp_path: Path, zones: list[syn.Zone], attributes: dict[str, dict[str, object]]
) -> HeritageData:
    boundary = syn.write_boundary(tmp_path / "boundary.gpkg", zones)
    attrs = syn.write_attributes(tmp_path / "attributes.json", attributes)
    return load_heritage(boundary, attrs)


def record_of(data: HeritageData, code: str) -> HeritageRecord:
    return next(r for r in data.records if r.code == code)


# --- 위치 구역 ----------------------------------------------------------------------------------


def test_designated_polygon_is_preferred_over_protection(tmp_path: Path) -> None:
    designated = syn.cell_box(0, 0)
    protection = syn.cell_box(5, 5, 3, 3)
    data = build(
        tmp_path,
        [
            syn.Zone(A, ZONE_DESIGNATED, designated),
            syn.Zone(A, ZONE_PROTECTION, protection),
            syn.Zone(B, ZONE_PROTECTION, syn.cell_box(9, 9)),
        ],
        {A: syn.attribute(), B: syn.attribute()},
    )

    first, second = record_of(data, A), record_of(data, B)

    assert first.zone_kind == ZONE_DESIGNATED
    assert first.geometry.equals(designated)
    assert second.zone_kind == ZONE_PROTECTION
    assert len(data.records) == 2
    assert len(data.designated_geometries) == 1
    assert len(data.protection_geometries) == 2


def test_records_are_sorted_by_code_and_carry_attributes(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [
            syn.Zone(B, ZONE_DESIGNATED, syn.cell_box(2, 2)),
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0)),
        ],
        {
            A: syn.attribute(name="시험용 가", era="시험용 시대 가"),
            B: syn.attribute(name="시험용 나"),
        },
    )

    assert [r.code for r in data.records] == [A, B]
    assert data.records[0].name == "시험용 가"
    assert data.records[0].era == "시험용 시대 가"
    assert data.records[0].designation_name == "사적"


def test_designation_year_comes_from_the_designation_date(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0)),
            syn.Zone(B, ZONE_DESIGNATED, syn.cell_box(2, 0)),
            syn.Zone(C, ZONE_DESIGNATED, syn.cell_box(4, 0)),
        ],
        {
            A: syn.attribute(designated_on="1962-12-20"),
            B: syn.attribute(designated_on=None),
            C: syn.attribute(designated_on=""),
        },
    )

    assert [record_of(data, code).designated_year for code in (A, B, C)] == [1962, None, None]


@pytest.mark.parametrize("broken", ["1962", "62-12-20", "미상"])
def test_unreadable_designation_date_is_an_input_error(tmp_path: Path, broken: str) -> None:
    with pytest.raises(RiskInputError, match="designated_on"):
        build(
            tmp_path,
            [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0))],
            {A: syn.attribute(designated_on=broken)},
        )


# --- 빼는 유산 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("designation", "major"),
    [
        ("천연기념물", "자연유산"),
        ("명승", "유적건조물"),
        ("시도자연유산", None),
        ("자연유산자료", None),
    ],
)
def test_natural_heritage_is_excluded_with_its_reason(
    tmp_path: Path, designation: str, major: str | None
) -> None:
    data = build(
        tmp_path,
        [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0), designation_name=designation)],
        {A: syn.attribute(designation=designation, major=major, mid="천연기념물", minor="x")},
    )

    record = record_of(data, A)

    assert record.excluded_reason is ExcludedReason.NATURAL_HERITAGE
    assert record.type is None


def test_natural_major_category_alone_excludes_even_for_a_monument_designation(
    tmp_path: Path,
) -> None:
    data = build(
        tmp_path,
        [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0), designation_name="시도기념물")],
        {A: syn.attribute(designation="시도기념물", major="자연유산", mid="천연기념물")},
    )

    assert record_of(data, A).excluded_reason is ExcludedReason.NATURAL_HERITAGE


def test_missing_attributes_are_recorded_apart_from_empty_category(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0)),
            syn.Zone(B, ZONE_DESIGNATED, syn.cell_box(2, 0)),
        ],
        {B: syn.attribute(mid=None, minor=None)},
    )

    missing, empty = record_of(data, A), record_of(data, B)

    assert missing.excluded_reason is ExcludedReason.NO_ATTRIBUTES
    assert not missing.has_attributes
    assert empty.excluded_reason is ExcludedReason.NO_CATEGORY
    assert empty.has_attributes
    assert missing.type is None
    assert empty.type is None


def test_natural_designation_wins_even_when_attributes_are_missing(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0), designation_name="천연기념물")],
        {},
    )

    assert record_of(data, A).excluded_reason is ExcludedReason.NATURAL_HERITAGE


def test_relocated_heritage_is_excluded_but_keeps_its_type(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0))],
        {A: syn.attribute(mid="종교신앙", minor="불교", relocated=True)},
    )

    record = record_of(data, A)

    assert record.excluded_reason is ExcludedReason.RELOCATED
    assert record.type is HeritageType.BUDDHIST


def test_exclusion_reason_order_is_natural_then_category_then_relocated(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0)),
            syn.Zone(B, ZONE_DESIGNATED, syn.cell_box(2, 0), designation_name="명승"),
        ],
        {
            A: syn.attribute(mid=None, minor=None, relocated=True),
            B: syn.attribute(designation="명승", mid=None, relocated=True),
        },
    )

    assert record_of(data, A).excluded_reason is ExcludedReason.NO_CATEGORY
    assert record_of(data, B).excluded_reason is ExcludedReason.NATURAL_HERITAGE


def test_site_in_the_sea_is_excluded_after_overlap_check(tmp_path: Path) -> None:
    index = syn.land_index(width=6, height=6)
    data = build(
        tmp_path,
        [
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(1, 1)),
            syn.Zone(B, ZONE_DESIGNATED, syn.cell_box(30, 30), name="시험용 바다의 유산"),
        ],
        {A: syn.attribute(), B: syn.attribute(mid="무덤", minor="왕실무덤")},
    )

    selection = select_sites(data, index)
    sea = next(r for r in selection.records if r.code == B)

    assert sea.excluded_reason is ExcludedReason.NO_LAND_CELL
    assert sea.type is HeritageType.TOMB
    assert [r.code for r in selection.sites.records] == [A]
    assert selection.excluded_counts() == {"no_land_cell": 1}


def test_no_usable_site_is_an_error(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(1, 1), designation_name="천연기념물")],
        {A: syn.attribute(designation="천연기념물", major="자연유산")},
    )

    with pytest.raises(RiskInputError, match="하나도 없습니다"):
        select_sites(data, syn.land_index(width=6, height=6))


# --- 입력 검사 ----------------------------------------------------------------------------------


def test_boundary_without_crs_is_rejected(tmp_path: Path) -> None:
    boundary = syn.write_boundary(
        tmp_path / "b.gpkg", [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0))], crs=None
    )
    attrs = syn.write_attributes(tmp_path / "a.json", {A: syn.attribute()})

    with pytest.raises(RiskInputError, match="좌표계"):
        load_heritage(boundary, attrs)


def test_boundary_in_another_crs_is_rejected(tmp_path: Path) -> None:
    boundary = syn.write_boundary(
        tmp_path / "b.gpkg", [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0))], crs="EPSG:5186"
    )
    attrs = syn.write_attributes(tmp_path / "a.json", {A: syn.attribute()})

    with pytest.raises(RiskInputError, match="EPSG:5179"):
        load_heritage(boundary, attrs)


def test_duplicate_code_within_a_zone_kind_is_rejected(tmp_path: Path) -> None:
    boundary = syn.write_boundary(
        tmp_path / "b.gpkg",
        [
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0)),
            syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(3, 3)),
        ],
    )
    attrs = syn.write_attributes(tmp_path / "a.json", {A: syn.attribute()})

    with pytest.raises(RiskInputError, match="중복"):
        load_heritage(boundary, attrs)


def test_missing_files_give_a_korean_message(tmp_path: Path) -> None:
    attrs = syn.write_attributes(tmp_path / "a.json", {})

    with pytest.raises(RiskInputError, match="경계 파일"):
        load_heritage(tmp_path / "none.gpkg", attrs)
    boundary = syn.write_boundary(
        tmp_path / "b.gpkg", [syn.Zone(A, ZONE_DESIGNATED, syn.cell_box(0, 0))]
    )
    with pytest.raises(RiskInputError, match="속성 파일"):
        load_heritage(boundary, tmp_path / "none.json")


# --- 격자 겹침 ----------------------------------------------------------------------------------


def test_overlap_fractions_follow_the_overlapped_area() -> None:
    index = syn.land_index()
    # 칸 (1,0)에서 50m, 칸 (2,0)에서 50m가 겹친다(각 5,000㎡).
    overlap = polygon_overlap(syn.shifted_box(150, 0, 100, 100), index)

    assert sorted(overlap.areas.tolist()) == [5000.0, 5000.0]
    assert overlap.total_area == pytest.approx(10_000.0)
    assert (overlap.areas / overlap.total_area).tolist() == [0.5, 0.5]


def test_unequal_overlap_gives_unequal_fractions() -> None:
    index = syn.land_index()
    # 칸 (0,0)에 30m, 칸 (1,0)에 70m: 폭 100m, 높이 100m인 사각형을 x=70부터 놓는다.
    overlap = polygon_overlap(syn.shifted_box(70, 0, 100, 100), index)
    fractions = dict(
        zip(overlap.rows.tolist(), (overlap.areas / overlap.total_area).tolist(), strict=True)
    )
    row_first = int(index.rows_for(np.array([1_155_000 // 100]), np.array([1_760_000 // 100]))[0])
    row_second = int(index.rows_for(np.array([1_155_100 // 100]), np.array([1_760_000 // 100]))[0])

    assert fractions[row_first] == pytest.approx(0.3)
    assert fractions[row_second] == pytest.approx(0.7)


def test_wide_polygon_fractions_sum_to_one() -> None:
    index = syn.land_index()
    overlap = polygon_overlap(syn.cell_box(2, 3, cols=10, rows=8), index)
    fractions = overlap.areas / overlap.total_area

    assert overlap.rows.size == 80
    assert float(fractions.sum()) == pytest.approx(1.0)
    assert fractions.tolist() == pytest.approx([1 / 80] * 80)


def test_part_over_water_or_outside_the_grid_is_not_counted() -> None:
    # (3,0) 칸은 수면이라 분석 격자가 아니다. 사각형이 (2,0)과 (3,0)에 걸쳐 있다.
    index = syn.land_index(missing=[(3, 0)])
    overlap = polygon_overlap(syn.cell_box(2, 0, cols=2), index)

    assert overlap.rows.size == 1
    assert overlap.total_area == pytest.approx(10_000.0)
    outside = polygon_overlap(syn.cell_box(18, 5, cols=6), index)  # 격자는 열 0–19까지
    assert outside.rows.size == 2
    assert outside.total_area == pytest.approx(20_000.0)


def test_touching_edge_is_not_an_overlap() -> None:
    index = syn.land_index()
    overlap = polygon_overlap(syn.cell_box(5, 5), index)

    assert overlap.rows.size == 1
    assert overlap.total_area == pytest.approx(10_000.0)


def test_diagonal_polygon_uses_exact_intersection_area() -> None:
    from shapely.geometry import Polygon

    index = syn.land_index()
    # 한 칸 안의 직각삼각형: 면적 5,000㎡
    triangle = Polygon(
        [(syn.E0 + 500, syn.N0 + 500), (syn.E0 + 600, syn.N0 + 500), (syn.E0 + 500, syn.N0 + 600)]
    )
    overlap = polygon_overlap(triangle, index)

    assert overlap.areas.tolist() == pytest.approx([5000.0])


def test_zone_flags_mark_cells_with_positive_area_only() -> None:
    index = syn.land_index(width=6, height=6)
    flags = zone_flags([syn.shifted_box(50, 50, 100, 100)], index)

    # 사각형은 칸 (0,0), (1,0), (0,1), (1,1)에 걸친다.
    assert int(flags.sum()) == 4
    nothing = zone_flags([syn.cell_box(2, 2)], index)  # 한 칸에 꼭 맞음, 이웃 칸은 선만 닿는다
    assert int(nothing.sum()) == 1


# --- 선택 결과 ----------------------------------------------------------------------------------


def make_selection(tmp_path: Path):  # type: ignore[no-untyped-def]
    index = syn.land_index()
    zones = [
        syn.Zone(syn.fake_code("11", 1), ZONE_DESIGNATED, syn.cell_box(0, 0)),
        syn.Zone(syn.fake_code("12", 2), ZONE_DESIGNATED, syn.cell_box(8, 8, 3, 2)),
        syn.Zone(syn.fake_code("13", 3), ZONE_DESIGNATED, syn.cell_box(15, 1)),
        syn.Zone(syn.fake_code("14", 4), ZONE_PROTECTION, syn.cell_box(4, 4, 2, 2)),
        syn.Zone(
            syn.fake_code("15", 5),
            ZONE_DESIGNATED,
            syn.cell_box(17, 17),
            designation_name="천연기념물",
        ),
    ]
    attributes = {
        zones[0].code: syn.attribute(mid="정치국방", minor="성"),
        zones[1].code: syn.attribute(mid="무덤", minor="무덤"),
        zones[2].code: syn.attribute(mid="불교조각", minor="석조"),
        zones[3].code: syn.attribute(),
        zones[4].code: syn.attribute(
            designation="천연기념물", major="자연유산", mid="천연기념물", minor="생물과학기념물"
        ),
    }
    data = build(tmp_path, zones, attributes)
    return zones, select_sites(data, index), index


def test_sites_are_sorted_by_type_then_code_and_split_into_type_slices(tmp_path: Path) -> None:
    zones, selection, _ = make_selection(tmp_path)
    sites = selection.sites

    assert [r.type for r in sites.records] == [
        HeritageType.TOMB,
        HeritageType.BUDDHIST,
        HeritageType.FORTRESS,
        HeritageType.LIVING,
    ]
    assert [r.code for r in sites.records] == [
        zones[1].code,
        zones[2].code,
        zones[0].code,
        zones[3].code,
    ]
    assert sites.type_slices[HeritageType.TOMB] == slice(0, 1)
    assert sites.type_slices[HeritageType.LIVING] == slice(3, 4)
    assert sites.type_sizes() == {
        HeritageType.TOMB: 1,
        HeritageType.BUDDHIST: 1,
        HeritageType.FORTRESS: 1,
        HeritageType.LIVING: 1,
    }
    assert selection.excluded_counts() == {"natural_heritage": 1}
    assert len(selection.records) == 5


def test_every_site_overlap_sums_to_one(tmp_path: Path) -> None:
    _, selection, _ = make_selection(tmp_path)
    sites = selection.sites

    for number in range(len(sites)):
        rows, fractions = sites.site_overlap(number)
        assert rows.size == fractions.size > 0
        assert float(fractions.sum()) == pytest.approx(1.0)
        assert len(set(rows.tolist())) == rows.size
    wide = sites.site_overlap(0)[1]  # 가장 넓은 유산(무덤, 3×2칸)
    assert wide.tolist() == pytest.approx([1 / 6] * 6)


def test_zone_flags_include_excluded_natural_heritage(tmp_path: Path) -> None:
    _, selection, index = make_selection(tmp_path)
    natural_row = int(
        index.rows_for(np.array([17 + syn.E0 // 100]), np.array([17 + syn.N0 // 100]))[0]
    )

    assert selection.in_designated[natural_row]
    assert not selection.in_protection[natural_row]
    assert int(selection.in_protection.sum()) == 4
    assert int(selection.in_designated.sum()) == 1 + 6 + 1 + 1


def test_representative_points_lie_on_the_polygons(tmp_path: Path) -> None:
    _, selection, _ = make_selection(tmp_path)
    sites = selection.sites

    for number, record in enumerate(sites.records):
        point = Point(sites.rep_x[number], sites.rep_y[number])
        assert record.geometry.intersects(point)


# --- 몰림 보정 ----------------------------------------------------------------------------------


def test_neighbor_matrix_counts_same_type_sites_within_the_radius_inclusive() -> None:
    kinds = np.array([0, 0, 0, 1], dtype=np.int64)
    rep_x = np.array([0.0, 300.0, 800.0, 100.0])
    rep_y = np.zeros(4)

    matrix = neighbor_matrix(kinds, rep_x, rep_y, 500.0)

    # 0과 1은 300m, 1과 2는 정확히 500m(포함), 0과 2는 800m. 3은 다른 유형이라 이웃이 아니다.
    assert matrix.tolist() == [
        [1.0, 1.0, 0.0, 0.0],
        [1.0, 1.0, 1.0, 0.0],
        [0.0, 1.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def test_crowding_weight_is_one_over_the_number_of_nearby_same_type_sites() -> None:
    kinds = np.array([0, 0, 0, 0, 1], dtype=np.int64)
    rep_x = np.array([0.0, 100.0, 200.0, 5000.0, 50.0])
    matrix = neighbor_matrix(kinds, rep_x, np.zeros(5), 500.0)

    weights = crowding_weights(np.ones(5), matrix)

    # 앞의 세 건은 서로 500m 안이라 각각 1/3, 멀리 있는 한 건은 1, 다른 유형의 한 건도 1이다.
    assert weights.tolist() == pytest.approx([1 / 3, 1 / 3, 1 / 3, 1.0, 1.0])
    assert float(weights[:4].sum()) == pytest.approx(2.0)


def test_crowding_weight_with_draw_counts() -> None:
    kinds = np.zeros(3, dtype=np.int64)
    rep_x = np.array([0.0, 100.0, 9000.0])
    matrix = neighbor_matrix(kinds, rep_x, np.zeros(3), 500.0)

    # 첫 번째 유산을 2번, 두 번째를 1번 뽑았다: 분모는 둘 다 3, 가중치는 2/3와 1/3.
    weights = crowding_weights(np.array([2.0, 1.0, 3.0]), matrix)

    assert weights.tolist() == pytest.approx([2 / 3, 1 / 3, 1.0 * 3 / 3])


def test_site_with_zero_draws_has_no_weight_and_does_not_crowd_neighbors() -> None:
    kinds = np.zeros(3, dtype=np.int64)
    rep_x = np.array([0.0, 100.0, 200.0])
    matrix = neighbor_matrix(kinds, rep_x, np.zeros(3), 500.0)

    weights = crowding_weights(np.array([1.0, 0.0, 1.0]), matrix)

    assert weights.tolist() == pytest.approx([0.5, 0.0, 0.5])


# --- 분류 확인표 --------------------------------------------------------------------------------


def test_classification_table_lists_every_combination_with_counts(tmp_path: Path) -> None:
    _, selection, _ = make_selection(tmp_path)

    table = classification_table(selection.records)
    by_mid = {str(row["category_mid"]): row for row in table}

    assert sum(int(str(row["count"])) for row in table) == 5
    assert by_mid["무덤"]["type"] == "tomb"
    assert by_mid["무덤"]["used"] == 1
    assert by_mid["주거생활"]["type"] == "living"
    assert "규칙에 없는" in str(by_mid["주거생활"]["classified_by"])
    # 자연유산 한 건: 유형 없음, 쓰지 않음, 이유가 남는다.
    natural = next(row for row in table if row["category_major"] == "자연유산")
    assert natural["type"] is None
    assert natural["used"] == 0
    assert natural["excluded"] == {"natural_heritage": 1}
    assert [row["type"] for row in table][:4] == ["tomb", "buddhist", "fortress", "living"]
