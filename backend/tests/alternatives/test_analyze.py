"""개발 대안 분석(ADR-0019)을 인공 격자로 확인한다.

면적을 손으로 계산하는 시험은 EPSG:5179 직사각형으로 `analyze_shapes`를 부르고, 요청의 검사와
좌표 변환까지 거치는 시험은 `analyze_alternative`를 부른다.
"""

import math
from datetime import datetime
from typing import Any, Final

import pytest
from shapely.geometry import Polygon
from shapely.ops import unary_union

from chigis.alternatives import analyze as module
from chigis.alternatives.errors import MESSAGE_TOO_FRAGMENTED
from chigis.alternatives.models import AlternativeAnalysis
from chigis.errors import AppError
from chigis.geo.crs import lonlat_to_analysis
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import REASON_TOO_MANY_VERTICES
from chigis.zone.models import (
    ClassArea,
    ConfidenceSummary,
    EnvironmentSummary,
    RiskSummary,
    TypeSummary,
    UncertaintySummary,
    ZoneAnalysis,
)
from tests.alternatives.support import (
    ZONE_NAME,
    analyze,
    analyze_as_zone,
    analyze_request,
    analyze_zone_body,
    at,
    ring_at,
    zone_body,
    zone_input,
)
from tests.zone.support import (
    BASE_E,
    BASE_N,
    Point5179,
    cell,
    circle,
    make_context,
    site,
    water,
)

E, N = BASE_E, BASE_N
WATER_CELLS: Final = ((8, 0), (9, 0), (8, 1), (9, 1))


def varied_context(*, heritage: bool = True) -> ZoneContext:
    """칸마다 값이 다른 10×10 격자(1km). 남동쪽 2×2칸은 수면이다."""
    cells = [
        cell(
            col,
            row,
            risk_score=10.0 + 9 * col,
            environment_score=20.0 + 7 * col,
            score_tomb=5.0 + 9 * row,
            data_confidence=15.0 + 8 * row,
            prediction_uncertainty=3.0 + 3 * ((col + row) % 9),
            elevation_m=30.0 + col,
            slope_deg=1.0 + row,
            dist_water_m=100.0 + 10 * col,
        )
        for row in range(10)
        for col in range(10)
        if (col, row) not in WATER_CELLS
    ]
    sites = [
        site("H1", at(150, 150, 350, 250), heritage_type="tomb", era="시험 시대"),
        site("H1", at(100, 100, 400, 300), zone_kind="protection", heritage_type="tomb"),
        site("H2", at(700, 700, 750, 750), designation="보물", heritage_type="buddhist"),
    ]
    return make_context(
        cells,
        excluded=[water(col, row) for col, row in WATER_CELLS],
        heritage=sites if heritage else (),
    )


def split_context(*, heritage: tuple[dict[str, Any], ...] = ()) -> ZoneContext:
    """서쪽 다섯 칸은 '높음'(90점), 다섯째와 여섯째 열은 '보통'(70점), 동쪽은 20점인 10×10 격자."""
    cells = [
        cell(col, row, risk_score=90.0 if col < 5 else 70.0 if col < 7 else 20.0)
        for row in range(10)
        for col in range(10)
    ]
    return make_context(cells, heritage=heritage)


Part = RiskSummary | EnvironmentSummary | TypeSummary | ConfidenceSummary | UncertaintySummary


def _tables(result: AlternativeAnalysis) -> list[tuple[float, list[ClassArea]]]:
    """(전체 면적, 등급표) 목록: 내부와 주변의 모든 등급표."""
    tables = []
    for summary in (result.inside, result.surroundings):
        parts: list[Part | None] = [summary.risk, summary.environment, *(summary.types or [])]
        parts += [summary.confidence, summary.uncertainty]
        tables += [(summary.area_m2, part.classes) for part in parts if part is not None]
    return tables


def _risk_areas(result: AlternativeAnalysis) -> list[float]:
    """'매우 낮음'부터 '매우 높음'까지의 면적."""
    return [row.area_m2 for row in result.inside.risk.classes]


def _codes(result: AlternativeAnalysis) -> list[str]:
    return [warning.code for warning in result.warnings]


# --- 구역 하나인 대안은 구역 분석과 같다 -------------------------------------------------------

Rings = tuple[list[Point5179], ...]

# 모양이 다른 구역: (고리들, 개발 조건)
SHAPES: Final[dict[str, tuple[Rings, dict[str, Any]]]] = {
    "유산에 걸침": (
        (ring_at(120, 120, 620, 430),),
        {"building_area_m2": 50_000, "excavation_depth_m": 3},
    ),
    "구멍": (
        (ring_at(500, 500, 900, 900), ring_at(600, 600, 800, 800)[::-1]),
        {"infrastructure_area_m2": 1000},
    ),
    "수면과 범위 밖": ((ring_at(750, -100, 1100, 250),), {"excavation_depth_m": 0}),
    "한 칸보다 작음": ((ring_at(410, 410, 450, 450),), {}),
    "굴착 면적이 육지보다 넓음": (
        (ring_at(0, 500, 300, 700),),
        {"building_area_m2": 10_000_000, "excavation_depth_m": 2},
    ),
    "굴착 없음": ((ring_at(20, 620, 480, 960),), {"building_area_m2": 0}),
}


def assert_same_as_zone(alternative: AlternativeAnalysis, zone: ZoneAnalysis) -> None:
    info, merged = zone.zone, alternative.alternative
    assert merged.zone_count == 1
    assert (merged.area_m2, merged.sum_area_m2, merged.overlap_area_m2) == (
        info.area_m2,
        info.area_m2,
        0.0,
    )
    for field in (
        "perimeter_m",
        "center",
        "bounds",
        "analyzed_area_m2",
        "excluded_area_m2",
        "outside_area_m2",
        "cell_count",
    ):
        assert getattr(merged, field) == getattr(info, field), field
    assert alternative.inside == zone.inside
    assert alternative.surroundings == zone.surroundings
    assert alternative.heritage == zone.heritage
    assert alternative.terrain == zone.terrain
    assert alternative.checks == zone.checks
    assert alternative.analysis == zone.analysis
    assert alternative.analyzed_at == zone.analyzed_at
    assert alternative.limitations == zone.limitations
    assert alternative.source_ids == zone.source_ids
    assert alternative.law_checked_on == zone.law_checked_on

    [summary] = alternative.zones
    assert summary.recommendation == zone.recommendation
    assert summary.impact == zone.impact
    assert summary.warnings == zone.warnings
    assert (summary.area_m2, summary.analyzed_area_m2) == (info.area_m2, info.analyzed_area_m2)
    assert alternative.opinion.key == zone.recommendation.key
    assert alternative.opinion.text == zone.recommendation.text
    assert alternative.opinion.zone_indexes == [0]

    impact, expected = alternative.impact, zone.impact
    assert impact.excavation_area_m2 == expected.excavation_area_m2
    assert impact.excavation_volume_m3 == expected.excavation_volume_m3
    assert impact.high_risk_area_m2 == expected.high_risk_area_m2
    assert impact.excavation_in_high_risk_m2 == expected.excavation_in_high_risk_m2
    assert impact.avoidable_by_layout == expected.avoidable_by_layout
    assert impact.zones_assumed == int(expected.excavation_area_assumed)
    assert impact.zones_without_depth == int(expected.excavation_volume_m3 is None)
    assert [(w.code, w.message) for w in alternative.warnings] == [
        (w.code, w.message) for w in zone.warnings if w.code != "excavation_exceeds_zone"
    ]


@pytest.mark.parametrize("language", ["ko", "en"])
@pytest.mark.parametrize("key", SHAPES)
def test_one_zone_gives_the_same_values_as_the_zone_analysis(key: str, language: Any) -> None:
    context = varied_context()
    (shell, *holes), values = SHAPES[key]
    zone = zone_input(Polygon(shell, holes), **values)
    assert_same_as_zone(
        analyze(context, zone, language=language),
        analyze_as_zone(context, zone, language=language),
    )


@pytest.mark.parametrize("key", SHAPES)
def test_one_requested_zone_gives_the_same_values_as_the_zone_analysis(key: str) -> None:
    context = varied_context()
    rings, values = SHAPES[key]
    body = zone_body(*rings, **values)
    assert_same_as_zone(
        analyze_request(context, body, buffer_m=300),
        analyze_zone_body(context, body, buffer_m=300),
    )


def test_one_zone_far_from_heritage_gives_the_same_values_as_the_zone_analysis() -> None:
    for context in (
        make_context(heritage=[site("H9", at(5000, 0, 5100, 100))]),
        make_context(),
    ):
        zone = zone_input(at(100, 100, 400, 400))
        result = analyze(context, zone)
        assert_same_as_zone(result, analyze_as_zone(context, zone))
        assert _codes(result) == ["far_from_known_sites"]


# --- 여러 구역을 합친 면적과 등급 --------------------------------------------------------------


def test_two_separate_zones_add_up() -> None:
    result = analyze(split_context(), at(0, 0, 200, 100), at(700, 300, 900, 600))
    merged = result.alternative
    assert (merged.zone_count, merged.cell_count) == (2, 8)
    assert (merged.area_m2, merged.sum_area_m2, merged.overlap_area_m2) == (80_000.0, 80_000.0, 0.0)
    assert merged.perimeter_m == 1600.0
    assert merged.analyzed_area_m2 == result.inside.area_m2 == 80_000.0
    assert _risk_areas(result) == [60_000.0, 0.0, 0.0, 20_000.0, 0.0]
    assert result.inside.risk.mean == 37.5
    assert result.impact.high_risk_area_m2 == 20_000.0
    assert [zone.high_risk_percent for zone in result.zones] == [100.0, 0.0]
    assert "zones_overlap" not in _codes(result)


@pytest.mark.parametrize(
    ("zones", "area", "total", "perimeter", "classes"),
    [
        # 겹친 두 구역: 가로 300m가 겹친다.
        (
            ((0, 0, 600, 200), (300, 0, 1000, 200)),
            200_000.0,
            260_000.0,
            2400.0,
            [60_000.0, 0.0, 40_000.0, 100_000.0, 0.0],
        ),
        # 한 구역이 다른 구역 안에 있다.
        (
            ((0, 0, 500, 500), (100, 100, 300, 300)),
            250_000.0,
            290_000.0,
            2000.0,
            [0.0, 0.0, 0.0, 250_000.0, 0.0],
        ),
        # 같은 구역 두 번
        (
            ((0, 0, 300, 200), (0, 0, 300, 200)),
            60_000.0,
            120_000.0,
            1000.0,
            [0.0, 0.0, 0.0, 60_000.0, 0.0],
        ),
    ],
    ids=["겹침", "안에 있음", "같은 구역"],
)
def test_overlapping_zones_are_counted_once(
    zones: tuple[tuple[float, float, float, float], ...],
    area: float,
    total: float,
    perimeter: float,
    classes: list[float],
) -> None:
    result = analyze(split_context(), *(at(*zone) for zone in zones))
    merged = result.alternative
    assert (merged.area_m2, merged.sum_area_m2) == (area, total)
    assert merged.overlap_area_m2 == total - area
    assert merged.perimeter_m == perimeter
    assert result.inside.area_m2 == area
    assert _risk_areas(result) == classes
    assert result.impact.high_risk_area_m2 == classes[3] + classes[4]
    assert _codes(result)[0] == "zones_overlap"


def _lonlat_zone(ring: list[tuple[float, float]]) -> dict[str, Any]:
    closed = [*ring, ring[0]]
    return {**SMALL, "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in closed]]}}


def _on(start: tuple[float, float], end: tuple[float, float], share: float) -> tuple[float, float]:
    """경위도 직선 위의 점."""
    return (start[0] + share * (end[0] - start[0]), start[1] + share * (end[1] - start[1]))


def _metres(start: tuple[float, float], end: tuple[float, float]) -> float:
    (x0, y0), (x1, y1) = (lonlat_to_analysis(*point) for point in (start, end))
    return math.hypot(x1 - x0, y1 - y0)


# 왼쪽 구역의 오른쪽 변(남북 방향과 비스듬한 방향). 시험 격자 안의 경위도다.
SHARED_SIDES: Final = {
    "남북": ((129.220, 35.835), (129.220, 35.840)),
    "비스듬": ((129.220, 35.835), (129.2215, 35.840)),
}


@pytest.mark.parametrize("key", SHARED_SIDES)
def test_zones_that_share_part_of_a_side_leave_no_seam(key: str) -> None:
    bottom, top = SHARED_SIDES[key]
    west = _lonlat_zone([(129.218, 35.835), bottom, top, (129.218, 35.840)])
    # 동쪽 구역의 두 꼭짓점은 서쪽 구역의 변 위에 정확히 있다.
    lower, upper = _on(bottom, top, 0.2), _on(bottom, top, 0.8)
    east = _lonlat_zone([lower, (129.224, lower[1]), (129.224, upper[1]), upper])
    context = make_context()
    separate = [analyze_zone_body(context, zone).zone.perimeter_m for zone in (west, east)]
    merged = analyze_request(context, west, east).alternative
    assert merged.overlap_area_m2 <= 1.0
    assert merged.perimeter_m == pytest.approx(sum(separate) - 2 * _metres(lower, upper), abs=1.0)


def test_heritage_shared_by_two_zones_is_counted_once() -> None:
    context = split_context(heritage=(site("H1", at(150, 50, 250, 150)),))
    result = analyze(context, at(0, 0, 200, 200), at(180, 0, 400, 200))
    [overlap] = result.heritage.overlaps
    assert overlap.overlap_area_m2 == 10_000.0
    assert [zone.heritage_overlap_count for zone in result.zones] == [1, 1]
    assert result.opinion.key == "consult_first"
    assert result.opinion.zone_indexes == [0, 1]
    designated = next(c for c in result.checks if c.key == "designated_overlap")
    assert designated.status == "may_apply"


def test_land_between_two_zones_is_in_the_surroundings_once() -> None:
    cells = [cell(col, row) for row in range(-10, 20) for col in range(-10, 20)]
    context = make_context(cells)
    first, second = at(0, 0, 100, 100), at(300, 0, 400, 100)
    together = analyze(context, first, second).surroundings.area_m2
    alone = sum(analyze(context, zone).surroundings.area_m2 for zone in (first, second))
    union = unary_union([first, second])
    assert together == pytest.approx(union.buffer(500).difference(union).area, abs=1.0)
    assert together < alone


def test_the_merged_area_decides_the_area_threshold() -> None:
    context = split_context()
    first, second = at(0, 0, 200, 100), at(500, 0, 700, 100)
    for zone in (first, second):
        check = next(c for c in analyze(context, zone).checks if c.key == "area_threshold")
        assert check.status == "not_indicated"
    check = next(c for c in analyze(context, first, second).checks if c.key == "area_threshold")
    assert check.status == "may_apply"
    assert check.detail.startswith(
        "구역마다는 3만㎡보다 좁지만, 대안의 구역 2개를 합치면 40,000㎡로 3만㎡ 이상입니다. "
    )


@pytest.mark.parametrize(
    ("zones", "status", "start"),
    [
        (
            ((0, 0, 100, 100), (500, 0, 600, 100)),
            "not_indicated",
            "대안의 구역 2개를 합쳐도 20,000㎡로 3만㎡보다 좁아, ",
        ),
        (((0, 0, 200, 200), (500, 0, 600, 100)), "may_apply", "대안의 구역 2개를 합치면 50,000㎡"),
        (
            ((0, 0, 150, 100), (500, 0, 650, 100)),
            "may_apply",
            "구역마다는 3만㎡보다 좁지만, 대안의 구역 2개를 합치면 30,000㎡",
        ),
    ],
    ids=["합쳐도 좁음", "한 구역이 이미 넓음", "합이 정확히 3만"],
)
def test_the_area_sentence_of_several_zones(
    zones: tuple[tuple[float, float, float, float], ...], status: str, start: str
) -> None:
    result = analyze(split_context(), *(at(*zone) for zone in zones))
    check = result.checks[0]
    assert (check.key, check.status) == ("area_threshold", status)
    assert check.detail.startswith(start), check.detail


def test_only_the_area_sentence_of_the_checks_changes() -> None:
    context = varied_context()
    # 겹치는 두 구역이라 합친 모양이 `Polygon` 하나다.
    first, second = at(120, 120, 620, 620), at(500, 500, 900, 900)
    result = analyze(context, first, second)
    union = unary_union([first, second])
    assert isinstance(union, Polygon)
    merged = analyze_as_zone(context, zone_input(union))
    assert result.checks[1:] == merged.checks[1:]
    assert result.checks[0].detail != merged.checks[0].detail
    assert result.checks[0].laws == merged.checks[0].laws


def test_the_numbers_of_several_zones_agree() -> None:
    result = analyze(
        varied_context(),
        at(50, 50, 560, 430),
        at(330, 210, 871, 683),
        at(700, -40, 1040, 260),
    )
    for total, classes in _tables(result):
        assert sum(round(row.area_m2 * 10) for row in classes) == round(total * 10)
        assert sum(round(row.percent * 10) for row in classes) == 1000
    info = result.alternative
    assert info.sum_area_m2 == pytest.approx(sum(zone.area_m2 for zone in result.zones))
    assert info.overlap_area_m2 == pytest.approx(info.sum_area_m2 - info.area_m2)
    assert info.area_m2 == pytest.approx(
        info.analyzed_area_m2 + info.excluded_area_m2 + info.outside_area_m2, abs=0.3
    )
    assert f"{math.floor(info.area_m2):,}㎡" in result.checks[0].detail
    assert f"{math.floor(info.overlap_area_m2):,}㎡" in next(
        w.message for w in result.warnings if w.code == "zones_overlap"
    )


def test_each_zone_is_summarised_like_its_zone_analysis() -> None:
    context = varied_context()
    zones = [
        zone_input(at(120, 120, 620, 430), "가", excavation_depth_m=2),
        zone_input(at(500, 500, 900, 900), "나", building_area_m2=1_000_000),
        zone_input(at(750, -100, 1100, 250), "가"),
    ]
    result = analyze(context, *zones)
    assert [zone.index for zone in result.zones] == [0, 1, 2]
    assert [zone.name for zone in result.zones] == ["가", "나", "가"]
    for summary, zone in zip(result.zones, zones, strict=True):
        single = analyze_as_zone(context, zone)
        assert summary.area_m2 == single.zone.area_m2
        assert summary.analyzed_area_m2 == single.zone.analyzed_area_m2
        assert (summary.risk_mean, summary.risk_max) == (
            single.inside.risk.mean,
            single.inside.risk.max,
        )
        assert summary.high_risk_percent == pytest.approx(
            sum(row.percent for row in single.inside.risk.classes if row.level >= 4)
        )
        assert summary.confidence_mean == single.inside.confidence.mean
        assert summary.uncertainty_mean == single.inside.uncertainty.mean
        assert summary.heritage_overlap_count == len({o.code for o in single.heritage.overlaps})
        assert summary.recommendation == single.recommendation
        assert summary.impact == single.impact
        assert summary.warnings == single.warnings


# --- 굴착 ----------------------------------------------------------------------------------------


def test_excavation_of_zones_that_do_not_overlap() -> None:
    result = analyze(
        split_context(),
        zone_input(at(300, 0, 800, 200), building_area_m2=70_000, excavation_depth_m=2),
        zone_input(at(0, 500, 300, 700), excavation_depth_m=3),
    )
    impact = result.impact
    assert (result.alternative.area_m2, impact.high_risk_area_m2) == (160_000.0, 100_000.0)
    assert impact.excavation_area_m2 == 130_000.0
    assert impact.excavation_volume_m3 == 320_000.0
    assert (impact.zones_assumed, impact.zones_without_depth) == (1, 0)
    assert (impact.excavation_in_high_risk_m2.min, impact.excavation_in_high_risk_m2.max) == (
        70_000.0,
        100_000.0,
    )
    assert impact.avoidable_by_layout is False


def test_excavation_of_overlapping_zones_with_and_without_depth() -> None:
    result = analyze(
        split_context(),
        zone_input(at(0, 0, 600, 200), building_area_m2=110_000, excavation_depth_m=1.5),
        zone_input(at(300, 0, 1000, 200)),
    )
    impact = result.impact
    assert impact.excavation_area_m2 == 200_000.0
    assert (impact.excavation_in_high_risk_m2.min, impact.excavation_in_high_risk_m2.max) == (
        90_000.0,
        100_000.0,
    )
    assert impact.excavation_volume_m3 == 165_000.0
    assert (impact.zones_assumed, impact.zones_without_depth) == (1, 1)
    assert _codes(result) == ["zones_overlap", "depth_missing", "far_from_known_sites"]
    assert result.warnings[0].message.startswith("구역끼리 60,000㎡ 겹칩니다. ")
    assert (
        result.warnings[1].message == "굴착 깊이를 적지 않은 구역 1개는 굴착 부피에서 빠졌습니다."
    )


def test_the_overlap_is_not_excavated_twice_when_the_areas_are_left_empty() -> None:
    result = analyze(split_context(), at(0, 0, 600, 200), at(300, 0, 1000, 200))
    impact = result.impact
    assert (impact.excavation_area_m2, impact.zones_assumed) == (200_000.0, 2)
    assert impact.excavation_volume_m3 is None
    assert impact.zones_without_depth == 2
    assert "depth_missing" not in _codes(result)
    assert (impact.excavation_in_high_risk_m2.min, impact.excavation_in_high_risk_m2.max) == (
        100_000.0,
        100_000.0,
    )


def test_an_excavation_area_larger_than_the_land_is_cut_to_the_land() -> None:
    result = analyze(
        split_context(),
        zone_input(at(0, 0, 200, 200), building_area_m2=10_000_000, excavation_depth_m=1),
        zone_input(at(800, 0, 1000, 200), infrastructure_area_m2=5_000, excavation_depth_m=2),
    )
    assert result.impact.excavation_area_m2 == 45_000.0
    assert result.impact.excavation_volume_m3 == 50_000.0
    codes = [[warning.code for warning in zone.warnings] for zone in result.zones]
    assert "excavation_exceeds_zone" in codes[0]
    assert "excavation_exceeds_zone" not in codes[1] + _codes(result)


def test_without_high_risk_land_there_is_nothing_to_avoid() -> None:
    result = analyze(split_context(), at(700, 0, 900, 200), at(800, 300, 1000, 400))
    impact = result.impact
    assert impact.high_risk_area_m2 == 0.0
    assert (impact.excavation_in_high_risk_m2.min, impact.excavation_in_high_risk_m2.max) == (0, 0)
    assert impact.avoidable_by_layout is None


# --- 의견 ----------------------------------------------------------------------------------------


def test_the_opinion_is_the_strongest_of_the_zone_opinions() -> None:
    context = split_context()
    low, middle, high = at(700, 0, 1000, 1000), at(500, 0, 700, 200), at(0, 0, 100, 100)
    # 합친 모양의 '높음' 비율은 3%뿐이지만 구역 하나의 의견을 쓴다.
    result = analyze(context, high, low)
    assert result.opinion.key == "onsite_review_first"
    assert result.opinion.zone_indexes == [0]
    assert result.opinion.text == result.zones[0].recommendation.text

    result = analyze(context, low, high, middle, high)
    assert result.opinion.key == "onsite_review_first"
    assert result.opinion.zone_indexes == [1, 3]

    result = analyze(context, low, middle)
    assert result.opinion.key == "onsite_review_with_layout"
    assert result.opinion.zone_indexes == [1]

    result = analyze(context, low, low)
    assert result.opinion.key == "no_strong_signal"
    assert result.opinion.zone_indexes == [0, 1]


def test_an_overlap_with_heritage_comes_first() -> None:
    context = split_context(heritage=(site("H1", at(750, 750, 850, 850)),))
    result = analyze(context, at(0, 0, 200, 200), at(700, 700, 800, 800))
    assert [zone.recommendation.key for zone in result.zones] == [
        "onsite_review_first",
        "consult_first",
    ]
    assert result.opinion.key == "consult_first"
    assert result.opinion.zone_indexes == [1]


# --- 주의 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(("west", "noticed"), [(99.995, False), (99.98, True)])
def test_an_overlap_wider_than_one_square_metre_is_noticed(west: float, noticed: bool) -> None:
    result = analyze(split_context(), at(0, 0, 100, 100), at(west, 0, 200, 100))
    assert ("zones_overlap" in _codes(result)) is noticed


def test_the_warnings_of_several_zones_speak_of_the_whole_alternative() -> None:
    context = varied_context(heritage=False)
    half_water = at(780, 10, 820, 50)
    zones = [
        zone_input(half_water, excavation_depth_m=1),
        zone_input(at(990, 500, 1030, 540)),
        zone_input(half_water, excavation_depth_m=1),
    ]
    result = analyze(context, *zones)
    assert _codes(result) == [
        "zone_smaller_than_cell",
        "zone_partly_water",
        "zone_partly_outside",
        "zones_overlap",
        "depth_missing",
        "far_from_known_sites",
    ]
    messages = [warning.message for warning in result.warnings]
    assert messages[0].startswith("대안의 구역을 합친 면적이 격자 한 칸(1만㎡)보다 작아")
    assert messages[1].startswith("대안의 구역에 분석하지 않은 수면이 800㎡ 있습니다. ")
    assert messages[2].startswith("대안의 구역 가운데 1,200㎡(37.5%)가 분석 범위(경주시) 밖에")
    assert messages[3].startswith("구역끼리 1,600㎡ 겹칩니다. ")
    assert messages[5].startswith("대안의 구역에서 3km 안에 지정유산이 없습니다. ")
    # 구역마다의 주의는 구역 분석과 같은 문장이다.
    for summary, zone in zip(result.zones, zones, strict=True):
        assert summary.warnings == analyze_as_zone(context, zone).warnings
    assert result.zones[0].warnings[0].message.startswith("구역이 격자 한 칸")


# --- 오류 ----------------------------------------------------------------------------------------

SMALL: Final = zone_body(ring_at(100, 100, 200, 200))
BOW_TIE: Final = zone_body(
    [(E, N), (E + 100, N + 100), (E + 100, N), (E, N + 100), (E, N)], name="나비"
)
WATER_ONLY: Final = zone_body(ring_at(810, 10, 990, 190), name="호수")


def error_of(context: ZoneContext, *zones: dict[str, Any]) -> AppError:
    with pytest.raises(AppError) as caught:
        analyze_request(context, *zones)
    error = caught.value
    assert error.status_code == 422
    for zone in zones:
        assert zone["name"] not in error.message
    return error


def test_a_zone_problem_keeps_its_error_and_adds_the_zone_number() -> None:
    error = error_of(varied_context(), SMALL, BOW_TIE)
    assert error.code == "zone_invalid_geometry"
    assert error.details == {"reason": "선이 서로 교차합니다.", "zone_index": 1}

    error = error_of(varied_context(), zone_body(ring_at(100, 100, 105, 105)), SMALL)
    assert (error.code, error.details) == ("zone_too_small", {"zone_index": 0})

    far = zone_body(ring_at(5000, 5000, 5100, 5100))
    error = error_of(varied_context(), SMALL, SMALL, far)
    assert (error.code, error.details) == ("zone_outside_study_area", {"zone_index": 2})


def test_the_first_wrong_zone_is_reported() -> None:
    error = error_of(varied_context(), WATER_ONLY, BOW_TIE)
    assert (error.code, error.details) == ("zone_not_analyzable", {"zone_index": 0})


def _ring_of(vertices: int, offset: float = 0.0) -> dict[str, Any]:
    return zone_body(circle(E + 300 + offset, N + 300, 50, vertices))


def _refuse_to_transform(*args: object) -> None:
    raise AssertionError("한도를 보기 전에 좌표를 바꿨습니다.")


@pytest.mark.parametrize(
    "zones",
    [
        [_ring_of(700), _ring_of(700, 200), _ring_of(700, 400)],
        [_ring_of(1000), _ring_of(1001, 200)],
    ],
    ids=["700×3", "1000+1001"],
)
def test_too_many_vertices_in_all_are_refused_before_any_transform(
    zones: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "build_zone_shape", _refuse_to_transform)
    error = error_of(varied_context(), *zones)
    assert (error.code, error.details) == ("alternative_too_complex", None)


def test_exactly_the_vertex_limit_is_allowed() -> None:
    result = analyze_request(varied_context(), _ring_of(1000), _ring_of(1000, 200))
    assert result.alternative.zone_count == 2


def test_too_long_lines_in_all_are_refused_before_any_transform(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ring = [[129.0, 35.7], [129.3, 35.7], [129.3, 36.0], [129.0, 36.0], [129.0, 35.7]]
    wide = {**SMALL, "geometry": {"type": "Polygon", "coordinates": [ring]}}
    monkeypatch.setattr(module, "build_zone_shape", _refuse_to_transform)
    error = error_of(varied_context(), wide, wide, wide)
    assert error.code == "alternative_too_complex"


def test_one_zone_over_a_limit_keeps_the_zone_error() -> None:
    error = error_of(varied_context(), SMALL, _ring_of(2001))
    assert error.code == "zone_invalid_geometry"
    assert error.details == {"reason": REASON_TOO_MANY_VERTICES, "zone_index": 1}


def test_the_merged_area_has_the_same_limit_as_a_zone() -> None:
    context = split_context()
    west, east = at(-7500, -4000, 500, 4000), at(501, -4000, 8501, 4000)
    with pytest.raises(AppError) as caught:
        analyze(context, west, east)
    assert (caught.value.code, caught.value.details) == ("alternative_too_large", None)
    # 겹쳐서 합친 면적이 한도 안이면 받는다.
    assert analyze(context, west, west).alternative.area_m2 == 64_000_000.0


def test_only_merged_shapes_have_a_point_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "MAX_MERGED_POINTS", 4)
    context = split_context()
    first, second = at(0, 0, 100, 100), at(200, 0, 300, 100)
    # 구역이 하나면 합치지 않으므로 보지 않는다(닫힌 직사각형은 5점).
    assert analyze(context, first).alternative.zone_count == 1

    with pytest.raises(AppError) as raised:
        analyze(context, first, second)

    error = raised.value
    assert (error.code, error.message) == ("alternative_too_complex", MESSAGE_TOO_FRAGMENTED)


def test_a_time_without_a_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="시간대"):
        module.analyze_shapes(
            [zone_input(at(0, 0, 100, 100), ZONE_NAME)],
            name="시험 대안",
            buffer_m=500,
            context=split_context(),
            now=datetime(2026, 12, 31),
        )
