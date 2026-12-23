"""블록 검증, 거리별·지정 연도 시험, 90% 범위, 해석 문장."""

from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from shapely.geometry import Polygon

from chigis.risk.heritage_types import TYPE_ORDER
from chigis.risk.params import TOP_AREA_PERCENTS, YEAR_CUTOFFS
from chigis.risk.proximity import site_distance_matrix
from chigis.risk.score import ScoringData, combine, overall_score, prepare_scoring_data, type_parts
from chigis.risk.sites import load_heritage, select_sites
from chigis.risk.validation import (
    YEAR_CAVEAT,
    block_index,
    block_run,
    bootstrap_draws,
    captured_by_site,
    captured_list,
    difference_list,
    estimate,
    evaluate_fold,
    findings_of,
    removed_sites,
    run_validation,
    year_test,
)
from tests.risk import synthetic as syn

COUNTS = {"tomb": 24, "buddhist": 21, "fortress": 4, "living": 22}
WIDTH, HEIGHT = 150, 100  # 15km × 10km = 5km 블록 6개


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> syn.World:
    return syn.make_world(tmp_path_factory.mktemp("validation"), COUNTS, WIDTH, HEIGHT)


@pytest.fixture(scope="module")
def result(world: syn.World) -> dict[str, Any]:
    return run_validation(world.data, world.sites)


def scores(data: ScoringData, multiplicity: np.ndarray) -> np.ndarray:
    return overall_score(combine(type_parts(data, multiplicity)))


# --- 블록, 완충, 상위 면적 -----------------------------------------------------------------------


def test_blocks_are_five_kilometre_squares_of_the_representative_points() -> None:
    rep_x = np.array([1_155_000.0, 1_159_999.0, 1_160_000.0, 1_159_999.0])
    rep_y = np.array([1_760_000.0, 1_764_999.0, 1_760_000.0, 1_765_000.0])

    blocks = block_index(rep_x, rep_y)

    assert blocks[0] == blocks[1]
    assert len({int(blocks[0]), int(blocks[2]), int(blocks[3])}) == 3


def test_buffer_removes_sites_within_the_distance_inclusive() -> None:
    rep_x = np.array([0.0, 500.0, 1000.0, 1001.0, 9000.0])
    rep_y = np.zeros(5)
    held = np.array([True, False, False, False, False])

    assert removed_sites(held, rep_x, rep_y, 0).tolist() == [True, False, False, False, False]
    assert removed_sites(held, rep_x, rep_y, 1000).tolist() == [True, True, True, False, False]


def test_wider_buffers_never_leave_more_sites(world: syn.World) -> None:
    sites = world.sites
    blocks = block_index(sites.rep_x, sites.rep_y)
    for block in range(int(blocks.max()) + 1):
        held = blocks == block
        left = [
            int((~removed_sites(held, sites.rep_x, sites.rep_y, buffer_m)).sum())
            for buffer_m in (0, 1000, 2000, 3000, 5000)
        ]
        assert left == sorted(left, reverse=True)


def test_captured_share_follows_the_overlap_fractions(tmp_path: Path) -> None:
    # 한 유산이 두 격자에 30%, 70%로 겹친다.
    index = syn.land_index(width=4, height=1)
    code = syn.fake_code("11", 1)
    boundary = syn.write_boundary(
        tmp_path / "b.gpkg", [syn.Zone(code, "designated", syn.shifted_box(70, 0, 100, 100))]
    )
    attributes = syn.write_attributes(tmp_path / "a.json", {code: syn.attribute()})
    sites = select_sites(load_heritage(boundary, attributes), index).sites
    score = np.array([96.0, 10.0, 50.0, 0.0])  # 칸 0은 상위 5%, 칸 1은 상위 65% 밖

    captured = captured_by_site(score, sites, np.array([0]))

    assert captured.tolist() == [pytest.approx([0.3, 0.3, 0.3, 0.3])]
    assert captured_by_site(np.full(4, 35.0), sites, np.array([0])).tolist() == [
        pytest.approx([0.0, 0.0, 0.0, 1.0])
    ]


# --- 빠진 유산은 계산에 쓰이지 않는다 ------------------------------------------------------------


def moved_world(folder: Path, base: syn.World, site: int, to: Polygon) -> syn.World:
    """`site`의 위치만 옮긴 세계. 코드가 같아 유산 순서도 같다."""
    records = base.sites.records
    zones = [
        syn.Zone(r.code, "designated", to if n == site else cast(Polygon, r.geometry))
        for n, r in enumerate(records)
    ]
    attributes = {
        r.code: syn.attribute(
            mid=r.category_mid,
            minor=r.category_minor,
            designated_on=f"{r.designated_year}-06-01",
        )
        for r in records
    }
    boundary = syn.write_boundary(folder / "moved.gpkg", zones)
    attribute_path = syn.write_attributes(folder / "moved.json", attributes)
    selection = select_sites(load_heritage(boundary, attribute_path), base.index)
    distance = site_distance_matrix(
        selection.sites.geometries,
        np.asarray(base.index.easting + 50.0, dtype=np.float64),
        np.asarray(base.index.northing + 50.0, dtype=np.float64),
    )
    data = prepare_scoring_data(selection.sites, base.features, distance)
    return syn.World(base.index, selection, base.features, data)


def test_moving_a_held_out_site_does_not_change_the_scores(
    tmp_path: Path, world: syn.World
) -> None:
    moved_index = 5
    other = moved_world(tmp_path, world, moved_index, syn.cell_box(143, 3, 3, 3))
    held_out = np.ones(world.data.site_count)
    held_out[moved_index] = 0.0

    assert [r.code for r in other.sites.records] == [r.code for r in world.sites.records]
    assert np.array_equal(scores(world.data, held_out), scores(other.data, held_out))
    everything = np.ones(world.data.site_count)
    assert not np.array_equal(scores(world.data, everything), scores(other.data, everything))


def test_moving_later_sites_does_not_change_the_year_scores(
    tmp_path: Path, world: syn.World
) -> None:
    years = np.array([r.designated_year for r in world.sites.records])
    later = int(np.flatnonzero(years > 1985)[0])
    other = moved_world(tmp_path, world, later, syn.cell_box(2, 95, 2, 2))
    known = (years <= 1985).astype(np.float64)

    assert np.array_equal(scores(world.data, known), scores(other.data, known))


def test_the_known_side_includes_the_cutoff_year(world: syn.World) -> None:
    sites = world.sites
    blocks = block_index(sites.rep_x, sites.rep_y)
    years = np.full(len(sites), 1990)
    years[:10] = 1985
    years[10] = -1  # 연도를 모르는 유산은 양쪽 모두에서 뺀다

    item = year_test(world.data, sites, blocks, years, 1985)

    assert item["known_count"] == 10
    assert item["later"]["site_count"] == len(sites) - 11
    assert item["later_apart"]["min_distance_m"] == 1000


def test_later_apart_keeps_only_sites_beyond_one_kilometre(world: syn.World) -> None:
    sites = world.sites
    years = np.array([r.designated_year for r in sites.records])
    known = years <= 1985
    nearest = np.hypot(
        sites.rep_x[:, None] - sites.rep_x[known][None, :],
        sites.rep_y[:, None] - sites.rep_y[known][None, :],
    ).min(axis=1)

    item = year_test(world.data, sites, block_index(sites.rep_x, sites.rep_y), years, 1985)

    assert item["later"]["site_count"] == int((years > 1985).sum())
    assert item["later_apart"]["site_count"] == int(((years > 1985) & (nearest > 1000)).sum())
    assert item["later_apart"]["site_count"] < item["later"]["site_count"]


def test_years_without_test_sites_have_null_results(world: syn.World) -> None:
    sites = world.sites
    blocks = block_index(sites.rep_x, sites.rep_y)

    item = year_test(world.data, sites, blocks, np.full(len(sites), 1960), 1975)

    assert item["later"]["site_count"] == 0
    assert item["later"]["block_count"] == 0
    assert item["later"]["full"][0] == {
        "area_percent": 5,
        "site_percent": None,
        "low": None,
        "high": None,
    }


# --- 유형이 통째로 빠지는 경우 --------------------------------------------------------------------


def test_a_type_with_no_site_left_is_dropped_from_the_average(tmp_path: Path) -> None:
    # 성곽은 첫 블록에만 있다. 그 블록을 빼면 성곽 점수가 없다.
    zones, attributes = syn.layout({"tomb": 24, "living": 22}, WIDTH, HEIGHT)
    for number in range(3):
        code = syn.fake_code("13", 50 + number)
        zones.append(syn.Zone(code, "designated", syn.cell_box(5 + 3 * number, 5)))
        attributes[code] = syn.attribute(mid="정치국방", minor="성")
    boundary = syn.write_boundary(tmp_path / "b.gpkg", zones)
    attribute_path = syn.write_attributes(tmp_path / "a.json", attributes)
    index = syn.land_index(width=WIDTH, height=HEIGHT)
    selection = select_sites(load_heritage(boundary, attribute_path), index)
    features = syn.gradient_features(index, WIDTH, HEIGHT)
    distance = site_distance_matrix(
        selection.sites.geometries,
        np.asarray(index.easting + 50.0, dtype=np.float64),
        np.asarray(index.northing + 50.0, dtype=np.float64),
    )
    data = prepare_scoring_data(selection.sites, features, distance)
    sites = selection.sites
    blocks = block_index(sites.rep_x, sites.rep_y)
    fortress = np.flatnonzero(sites.type_indices == 2)
    held = blocks == blocks[fortress[0]]

    parts = type_parts(data, (~held).astype(np.float64))
    assert TYPE_ORDER[2] not in parts
    fold = evaluate_fold(data, sites, (~held).astype(np.float64), np.flatnonzero(held), ["full"])
    is_fortress = np.isin(np.flatnonzero(held), fortress)
    assert fold.by_own_type[is_fortress].sum() == 0.0  # 점수가 없으면 들어오지 않은 것으로 센다
    assert block_run(data, sites, blocks, 0).sites_left_min < len(sites)


# --- 90% 범위 -------------------------------------------------------------------------------------


def test_one_block_gives_a_range_of_zero_width() -> None:
    values = np.array([[1.0, 1.0, 1.0, 1.0], [0.0, 0.5, 1.0, 1.0]])

    entries = captured_list(estimate(values, np.array([7, 7])))

    assert [e["site_percent"] for e in entries] == [50.0, 75.0, 100.0, 100.0]
    assert all(e["low"] == e["high"] == e["site_percent"] for e in entries)


def test_the_bootstrap_draws_the_same_blocks_every_time() -> None:
    assert np.array_equal(bootstrap_draws(5), bootstrap_draws(5))
    assert bootstrap_draws(5).shape == (2000, 5)
    values = np.random.default_rng(3).random((30, 4))
    blocks = np.arange(30) % 6
    first, second = estimate(values, blocks), estimate(values, blocks)
    assert first.value is not None
    assert first.samples is not None
    assert second.samples is not None
    assert np.array_equal(first.samples, second.samples)
    low_high = captured_list(first)
    assert all(e["low"] <= e["site_percent"] <= e["high"] for e in low_high)


def test_difference_from_random_and_from_another_method_use_the_same_draws() -> None:
    values = np.array([[1.0] * 4, [1.0] * 4, [0.0] * 4, [0.0] * 4])
    blocks = np.array([0, 0, 1, 1])
    full = estimate(values, blocks)
    none = estimate(np.zeros((4, 4)), blocks)

    against_nothing = difference_list(full, none)
    against_random = difference_list(full, None)

    assert [e["difference"] for e in against_nothing] == [50.0] * 4
    assert [e["difference"] for e in against_random] == [50.0 - p for p in TOP_AREA_PERCENTS]
    assert against_nothing[0]["low"] == 0.0  # 두 블록 모두 뽑히지 않는 추출이 5% 넘게 있다
    assert against_nothing[0]["high"] == 100.0


# --- 전체 결과와 해석 문장 ----------------------------------------------------------------------


def test_result_has_every_part_in_the_documented_shape(result: dict[str, Any]) -> None:
    assert result["method"] == "5km 블록을 하나씩 빼고 다시 계산"
    assert result["site_count"] == 71
    assert result["block_count"] == 6
    assert result["buffer_m"] == result["representative_buffer_m"] == 1000
    assert result["interval_percent"] == 90
    assert [e["area_percent"] for e in result["captured"]] == list(TOP_AREA_PERCENTS)
    assert [c["key"] for c in result["comparisons"]] == [
        "random",
        "proximity_only",
        "environment_only",
        "without_rule",
    ]
    assert all(e["low"] is None for e in result["comparisons"][0]["captured"])
    assert [d["key"] for d in result["differences"]] == [c["key"] for c in result["comparisons"]]
    assert [t["key"] for t in result["types"]] == [k.value for k in TYPE_ORDER]
    assert sum(t["site_count"] for t in result["types"]) == 71
    assert [b["buffer_m"] for b in result["other_buffers"]] == [0]
    assert result["by_distance"][1]["full"] == result["captured"]
    assert [b["buffer_m"] for b in result["by_distance"]] == [0, 1000, 2000, 3000, 5000]
    left = [b["sites_left_min"] for b in result["by_distance"]]
    assert left == sorted(left, reverse=True)
    for entry in result["by_distance"]:
        for method in ("full", "proximity_only", "environment_only"):
            assert len(entry[method]) == 4
            assert all(e["low"] <= e["high"] for e in entry[method])
    assert [y["known_until"] for y in result["by_year"]] == list(YEAR_CUTOFFS)
    for item in result["by_year"]:
        assert item["known_count"] + item["later"]["site_count"] == 71
    assert result["sites_without_designation_year"] == 0
    assert len(result["caveats"]) == 2
    assert "독립된 검증이 아니다" in result["caveats"][0]


def test_findings_are_built_from_the_numbers(result: dict[str, Any]) -> None:
    sentences = result["findings"]

    assert sentences[0].startswith("상위 15% 면적에서 전체 지수와 근접도만 쓴 결과의 차이는")
    assert sentences[1].startswith("상위 65% 면적에서")
    assert any("3km 안에 알려진 유산이 하나도 없게" in s for s in sentences)
    assert any("5km 안에 알려진 유산이 하나도 없게" in s for s in sentences)
    assert any(s.startswith("환경 유사도만 쓰면") for s in sentences)
    assert any(s.startswith("1985년까지 지정된") and "'매우 낮음'" in s for s in sentences)
    assert sentences[-1] == YEAR_CAVEAT


def captured(values: list[float], low: float, high: float) -> list[dict[str, Any]]:
    return [
        {"area_percent": area, "site_percent": value, "low": low, "high": high}
        for area, value in zip(TOP_AREA_PERCENTS, values, strict=True)
    ]


def difference(area_values: list[tuple[float, float, float]]) -> list[dict[str, Any]]:
    return [
        {
            "key": "proximity_only",
            "captured": [
                {"area_percent": area, "difference": d, "low": low, "high": high}
                for area, (d, low, high) in zip(TOP_AREA_PERCENTS, area_values, strict=True)
            ],
        }
    ]


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ((-3.8, -10.8, 7.3), "−3.8%p(90% 범위 −10.8~+7.3%p)다. 범위가 0을 포함하므로"),
        ((9.9, 2.9, 22.3), "+9.9%p(90% 범위 +2.9~+22.3%p)다. 범위가 0보다 크므로"),
        ((-5.0, -9.0, -1.0), "−5.0%p(90% 범위 −9.0~−1.0%p)다. 범위가 0보다 작으므로"),
    ],
)
def test_difference_sentences_say_whether_the_range_contains_zero(
    values: tuple[float, float, float], expected: str
) -> None:
    sentences = findings_of(difference([values] * 4), [], [])

    assert expected in sentences[0]
    if "포함하므로" in expected:
        assert "차이가 있다고 말할 수 없다" in sentences[0]


@pytest.mark.parametrize(
    ("low", "high", "phrase"),
    [
        (17.0, 33.0, "범위 전체가 무작위(15%)보다 높다"),
        (4.0, 10.0, "범위 전체가 무작위(15%)보다 낮다"),
        (10.0, 20.0, "범위가 무작위(15%)를 포함하므로 무작위보다 낫다고 말할 수 없다"),
    ],
)
def test_distance_sentences_compare_the_range_with_random(
    low: float, high: float, phrase: str
) -> None:
    by_distance = [
        {
            "buffer_m": 3000,
            "full": captured([1.0, 12.5, 40.0, 70.0], low, high),
            "environment_only": captured([1.0, 28.6, 57.5, 87.0], low, high),
        }
    ]

    sentences = findings_of(difference([(0.0, -1.0, 1.0)] * 4), by_distance, [])

    assert f"12.5%(90% 범위 {low:.0f}–{high:.0f}%)다. {phrase}" in sentences[2]
    assert sentences[3] == (
        "환경 유사도만 쓰면 완충 거리 3–3km에서 "
        "상위 15% 면적에 들어온 비율이 28.6%에서 28.6% 사이다."
    )


def test_year_sentences_report_the_very_low_share() -> None:
    group = {
        "site_count": 85,
        "block_count": 28,
        "full": captured([33.2, 56.8, 84.1, 98.4], 35, 72),
    }
    by_year = [
        {
            "known_until": 1985,
            "known_count": 147,
            "later": group,
            "later_apart": {**group, "min_distance_m": 1000, "site_count": 27},
        }
    ]

    sentences = findings_of(difference([(0.0, -1.0, 1.0)] * 4), [], by_year)

    assert sentences[2] == (
        "1985년까지 지정된 147건만으로 계산하면 그 뒤에 지정된 85건 가운데 56.8%"
        "(90% 범위 35–72%)가 상위 15% 면적에 있었고, '매우 낮음'에는 1.6%가 있었다."
    )
    assert "1km 넘게 떨어진 27건" in sentences[3]
    assert sentences[4] == YEAR_CAVEAT


def test_estimate_of_nothing_is_empty() -> None:
    empty = estimate(np.zeros((0, 4)), np.zeros(0, dtype=np.int64))

    assert empty.value is None
    assert empty.samples is None
    assert [e["site_percent"] for e in captured_list(empty)] == [None] * 4
