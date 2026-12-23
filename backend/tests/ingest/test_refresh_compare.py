"""저장해 둔 자료와 새로 받은 자료를 견주는 순수 함수. 유산과 좌표는 모두 시험용 가짜다."""

from dataclasses import dataclass, field

import geopandas as gpd
import pytest
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from chigis.ingest.khs_attributes import ListItem, ListPage
from chigis.ingest.refresh_compare import BoundaryDiff, compare_boundaries, compare_lists

X, Y = 1_153_000.0, 1_760_000.0
SQUARE = box(X, Y, X + 100, Y + 100)


@dataclass
class Row:
    code: str = "A"
    zone: str = "designated"
    shape: BaseGeometry | None = field(default_factory=lambda: SQUARE)
    name: object = "시험용 유산"
    designation: object = "보물"
    designation_code: object = "12"


def frame(*rows: Row) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "heritage_code": [row.code for row in rows],
            "designation_code": [row.designation_code for row in rows],
            "designation_name": [row.designation for row in rows],
            "name": [row.name for row in rows],
            "zone_kind": [row.zone for row in rows],
        },
        geometry=[row.shape for row in rows],
        crs="EPSG:5179",
    )


def diff(before: Row, after: Row) -> BoundaryDiff:
    return compare_boundaries(frame(before), frame(after))


def test_same_rows_are_not_changes() -> None:
    result = compare_boundaries(frame(Row("A"), Row("B")), frame(Row("A"), Row("B")))

    assert not result.changed
    assert (result.previous_count, result.current_count) == (2, 2)


def test_the_same_shape_drawn_from_another_vertex_is_not_a_change() -> None:
    redrawn = Polygon([(X + 100, Y + 100), (X + 100, Y), (X, Y), (X, Y + 100), (X + 100, Y + 100)])

    assert not diff(Row(shape=SQUARE), Row(shape=redrawn)).changed


def test_multipolygon_part_order_is_not_a_change() -> None:
    first, second = box(X, Y, X + 10, Y + 10), box(X + 50, Y, X + 60, Y + 10)

    result = diff(
        Row(shape=MultiPolygon([first, second])), Row(shape=MultiPolygon([second, first]))
    )

    assert not result.changed


@pytest.mark.parametrize(
    ("length", "width", "changed"),
    [
        (64.0, 1 / 64, False),  # 정확히 1㎡: 넘지 않았다
        (65.0, 1 / 64, True),  # 1.015625㎡
        (64.0, 1 / 32, True),  # 2㎡
    ],
)
def test_a_shape_changes_only_when_the_difference_exceeds_one_square_metre(
    length: float, width: float, changed: bool
) -> None:
    grown = unary_union([SQUARE, box(X + 100, Y, X + 100 + width, Y + length)])

    result = diff(Row(shape=SQUARE), Row(shape=grown))

    assert bool(result.reshaped) is changed
    assert result.changed is changed


def test_a_shape_change_records_both_areas_and_the_difference() -> None:
    moved = box(X + 10, Y, X + 110, Y + 100)

    (change,) = diff(Row(name="시험용 탑"), Row(shape=moved, name="시험용 탑")).reshaped

    assert (change.heritage_code, change.zone_kind, change.name) == ("A", "designated", "시험용 탑")
    assert change.previous_area_m2 == 10_000.0
    assert change.current_area_m2 == 10_000.0
    assert change.difference_area_m2 == 2_000.0  # 양쪽에 1000㎡씩


@pytest.mark.parametrize("shape", [None, MultiPolygon()], ids=["null", "empty"])
def test_a_lost_shape_is_a_change_not_a_silent_nan(shape: BaseGeometry | None) -> None:
    (change,) = diff(Row(shape=SQUARE), Row(shape=shape)).reshaped

    assert change.previous_area_m2 == 10_000.0
    assert change.current_area_m2 == 0.0
    assert change.difference_area_m2 == 10_000.0


def test_missing_shape_on_both_sides_is_not_a_change() -> None:
    assert not diff(Row(shape=None), Row(shape=None)).changed


def test_an_invalid_shape_is_compared_without_failing() -> None:
    bow_tie = Polygon([(X, Y), (X + 100, Y + 100), (X + 100, Y), (X, Y + 100)])
    other = Polygon([(X, Y), (X + 100, Y + 100), (X + 100, Y), (X, Y + 90)])

    assert not diff(Row(shape=bow_tie), Row(shape=bow_tie)).changed
    assert diff(Row(shape=bow_tie), Row(shape=other)).reshaped
    assert diff(Row(shape=bow_tie), Row(shape=SQUARE)).reshaped


def test_duplicate_keys_are_compared_as_their_union() -> None:
    piece = box(X + 200, Y, X + 300, Y + 100)
    two_pieces = frame(Row(shape=SQUARE), Row(shape=piece))

    assert not compare_boundaries(two_pieces, two_pieces).changed
    (change,) = compare_boundaries(two_pieces, frame(Row(shape=SQUARE))).reshaped
    assert change.previous_area_m2 == 20_000.0
    assert change.current_area_m2 == 10_000.0


def test_zones_are_matched_by_code_and_kind() -> None:
    result = compare_boundaries(
        frame(Row("A"), Row("B")),
        frame(Row("A"), Row("A", zone="protection"), Row("C", name="시험용 새 유산")),
    )

    assert [(zone.heritage_code, zone.zone_kind) for zone in result.added] == [
        ("A", "protection"),
        ("C", "designated"),
    ]
    assert [(zone.heritage_code, zone.zone_kind) for zone in result.removed] == [
        ("B", "designated")
    ]
    assert result.added[1].name == "시험용 새 유산"
    assert result.reshaped == []
    assert result.renamed == []


def test_a_changed_name_is_reported_with_both_values() -> None:
    (change,) = diff(Row(name="시험용 옛 이름"), Row(name="시험용 새 이름")).renamed

    assert (change.previous_name, change.current_name) == ("시험용 옛 이름", "시험용 새 이름")
    assert change.previous_designation_name == change.current_designation_name == "보물"


@pytest.mark.parametrize(
    "after",
    [Row(designation="국보"), Row(designation_code="11")],
    ids=["designation name", "designation code"],
)
def test_a_changed_designation_is_reported(after: Row) -> None:
    assert len(diff(Row(), after).renamed) == 1


@pytest.mark.parametrize(
    ("before", "after"),
    [(None, float("nan")), (None, "  "), ("시험용 탑", "시험용 탑 ")],
)
def test_missing_values_and_surrounding_spaces_are_not_name_changes(
    before: object, after: object
) -> None:
    assert not diff(Row(name=before), Row(name=after)).changed


# --- 목록 --------------------------------------------------------------------------------------


def pages(*items: tuple[str, str, str | None]) -> list[ListPage]:
    entries = tuple(ListItem(code=c, city=city, registered_at=at) for c, city, at in items)
    return [
        ListPage(
            total=len(entries),
            raw_count=len(entries),
            items=entries,
            skipped_items=0,
            invalid_dates=0,
        )
    ]


CITY = "경주시"
OLD = "2025-12-15T10:00:00"
NEW = "2026-01-02T09:30:00"
USED = {"A": "시험용 가", "B": "시험용 나"}


def test_unchanged_list_has_no_changes() -> None:
    before = pages(("A", CITY, OLD), ("B", CITY, OLD), ("Z", CITY, OLD))

    result = compare_lists(USED, before, before, {})

    assert not result.changed
    assert result.used_count == 2
    assert (result.previous_city_count, result.current_city_count) == (3, 3)


def test_used_heritage_with_another_update_time_is_reported() -> None:
    result = compare_lists(
        USED,
        pages(("A", CITY, OLD), ("B", CITY, OLD)),
        pages(("A", CITY, NEW), ("B", CITY, OLD)),
        {},
    )

    (item,) = result.updated
    assert (item.heritage_code, item.name) == ("A", "시험용 가")
    assert (item.previous_updated_at, item.current_updated_at) == (OLD, NEW)


def test_used_heritage_absent_from_the_whole_list_is_missing() -> None:
    result = compare_lists(
        USED, pages(("A", CITY, OLD), ("B", CITY, OLD)), pages(("A", CITY, OLD)), {}
    )

    assert [(item.heritage_code, item.name) for item in result.missing] == [("B", "시험용 나")]
    assert result.updated == []


def test_heritage_listed_under_another_city_is_not_missing() -> None:
    result = compare_lists(
        USED,
        pages(("A", CITY, OLD), ("B", CITY, OLD)),
        pages(("A", CITY, OLD), ("B", "시험군", OLD)),
        {},
    )

    assert not result.changed


def test_new_city_items_are_compared_with_the_stored_city_items() -> None:
    # Z는 경계가 없어 우리가 쓰지 않지만 지난 목록에 있었으므로 새 항목이 아니다.
    result = compare_lists(
        USED,
        pages(("A", CITY, OLD), ("B", CITY, OLD), ("Z", CITY, OLD)),
        pages(
            ("A", CITY, OLD),
            ("B", CITY, OLD),
            ("Z", CITY, NEW),
            ("N", CITY, NEW),
            ("O", "시험군", NEW),
        ),
        {"N": "시험용 새 항목", "O": "시험용 다른 시"},
    )

    assert [(item.heritage_code, item.name) for item in result.new_city_items] == [
        ("N", "시험용 새 항목")
    ]
    assert result.updated == []  # 쓰지 않는 유산의 갱신 시각은 보지 않는다


def test_the_latest_of_repeated_entries_decides_the_update_time() -> None:
    result = compare_lists(
        USED,
        pages(("A", CITY, OLD), ("B", CITY, OLD)),
        pages(("A", CITY, "2024-01-01T00:00:00"), ("A", CITY, OLD), ("B", CITY, OLD)),
        {},
    )

    assert not result.changed
