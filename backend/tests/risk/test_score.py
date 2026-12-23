"""유형별 점수와 종합 점수: 요소 평균, 유효 유산 수 가중 평균, 표본 부족, 환경 유사도."""

from pathlib import Path

import numpy as np
import pytest

from chigis.risk.errors import RiskComputationError
from chigis.risk.heritage_types import TYPE_ORDER, HeritageType
from chigis.risk.params import Component
from chigis.risk.proximity import site_distance_matrix
from chigis.risk.score import (
    ScoringData,
    TypeParts,
    combine,
    dominant_types,
    environment_similarity,
    overall_score,
    prepare_scoring_data,
    type_parts,
    usable_components,
)
from chigis.risk.sites import CellIndex, load_heritage, select_sites
from tests.risk import synthetic as syn

TOMB, BUDDHIST, FORTRESS, LIVING = TYPE_ORDER
ENV, PROX, RULE = Component.ENVIRONMENT, Component.PROXIMITY, Component.RULE


def sizes(tomb: int, buddhist: int, fortress: int, living: int) -> dict[HeritageType, int]:
    return {TOMB: tomb, BUDDHIST: buddhist, FORTRESS: fortress, LIVING: living}


def test_environment_needs_twenty_sites_whatever_the_type() -> None:
    usable = usable_components(sizes(19, 20, 25, 40))

    assert usable[TOMB] == (PROX,)
    assert usable[BUDDHIST] == (ENV, PROX)
    assert usable[FORTRESS] == (ENV, PROX)  # 성곽도 건수가 충분하면 환경 요소를 쓴다
    assert usable[LIVING] == (ENV, PROX, RULE)
    assert usable_components(sizes(20, 20, 0, 19))[LIVING] == (PROX, RULE)


def toy_data() -> ScoringData:
    """격자 4칸. 고분 2건(같은 거리, 서로 멀어 가중치 1씩)과 생활 1건, 환경 요소 없음."""
    distance = np.array(
        [[0, 1000, 2000, 3000], [0, 1000, 2000, 3000], [3000, 2000, 1000, 0]], dtype=np.float32
    )
    bins = np.zeros((4, 4), dtype=np.int64)
    return ScoringData(
        bins=bins,
        areas=tuple(np.array([1.0, 0, 0, 0, 0, 0, 0]) for _ in range(4)),
        shares=tuple(np.tile(np.eye(1, 7)[0], (3, 1)) for _ in range(4)),
        distance=distance,
        rule=np.array([25.0, 50.0, 75.0, 100.0]),
        adjacency=np.eye(3),
        type_slices={
            TOMB: slice(0, 2),
            BUDDHIST: slice(2, 2),
            FORTRESS: slice(2, 2),
            LIVING: slice(2, 3),
        },
        components={TOMB: (PROX,), BUDDHIST: (PROX,), FORTRESS: (PROX,), LIVING: (PROX, RULE)},
    )


def test_type_score_and_weighted_overall_score_by_hand() -> None:
    parts = type_parts(toy_data(), np.ones(3))

    assert set(parts) == {TOMB, LIVING}  # 유산이 없는 유형은 없다
    assert parts[TOMB].effective == pytest.approx(2.0)
    assert parts[LIVING].effective == pytest.approx(1.0)
    assert parts[TOMB].percentiles[PROX].tolist() == [100.0, 75.0, 50.0, 25.0]
    assert parts[LIVING].percentiles[PROX].tolist() == [25.0, 50.0, 75.0, 100.0]

    scores = combine(parts)

    assert scores.types[TOMB].tolist() == [100.0, 75.0, 50.0, 25.0]
    assert scores.types[LIVING].tolist() == [25.0, 50.0, 75.0, 100.0]  # (근접 + 규칙) ÷ 2
    # 가중 평균 (2×고분 + 1×생활) ÷ 3 = [75, 66.7, 58.3, 50] → 백분위 [100, 75, 50, 25]
    assert overall_score(scores).tolist() == [100.0, 75.0, 50.0, 25.0]


def test_mix_weights_are_renormalized_over_the_used_components() -> None:
    parts = type_parts(toy_data(), np.ones(3))

    mixed = combine(parts, mix={ENV: 0.5, PROX: 0.4, RULE: 0.1})

    # 생활: (0.4×[25,50,75,100] + 0.1×[25,50,75,100]) ÷ 0.5 = 같은 값. 고분은 근접만.
    assert mixed.types[LIVING].tolist() == [25.0, 50.0, 75.0, 100.0]
    assert overall_score(mixed).tolist() == [100.0, 75.0, 50.0, 25.0]


def test_mix_changes_the_blend_when_components_disagree() -> None:
    data = toy_data()
    swapped = ScoringData(**{**data.__dict__, "rule": np.array([100.0, 75.0, 50.0, 25.0])})
    parts = type_parts(swapped, np.ones(3))

    mostly_rule = combine(parts, mix={ENV: 0.0, PROX: 0.1, RULE: 0.9})
    mostly_prox = combine(parts, mix={ENV: 0.0, PROX: 0.9, RULE: 0.1})

    assert mostly_rule.types[LIVING].tolist() == [100.0, 75.0, 50.0, 25.0]
    assert mostly_prox.types[LIVING].tolist() == [25.0, 50.0, 75.0, 100.0]


def test_using_a_subset_of_components_drops_types_without_them() -> None:
    parts = type_parts(toy_data(), np.ones(3))

    rule_only = combine(parts, use={RULE})

    assert set(rule_only.types) == {LIVING}
    assert overall_score(rule_only).tolist() == [25.0, 50.0, 75.0, 100.0]
    nothing = combine(parts, use={ENV})
    assert nothing.types == {}
    assert nothing.overall is None
    with pytest.raises(RiskComputationError, match="종합 환경 유사도"):
        environment_similarity(parts)
    with pytest.raises(RiskComputationError, match="하나도 없습니다"):
        overall_score(nothing)


def test_removed_sites_change_the_effective_counts_and_can_remove_a_type() -> None:
    data = toy_data()

    one_tomb = type_parts(data, np.array([0.0, 1.0, 1.0]))
    no_tomb = type_parts(data, np.array([0.0, 0.0, 1.0]))

    assert one_tomb[TOMB].effective == pytest.approx(1.0)
    assert set(no_tomb) == {LIVING}
    assert overall_score(combine(no_tomb)).tolist() == [25.0, 50.0, 75.0, 100.0]
    with pytest.raises(RiskComputationError, match="뽑힌 횟수"):
        type_parts(data, np.ones(2))


def test_dominant_type_takes_the_first_type_on_ties() -> None:
    scores = {
        TOMB: np.array([10.0, 50.0, 1.0], dtype=np.float32),
        LIVING: np.array([20.0, 50.0, 1.0], dtype=np.float32),
    }

    assert dominant_types(scores) == ["living", "tomb", "tomb"]


# --- 인공 자료로 처음부터 ------------------------------------------------------------------------


def synthetic_selection(tmp_path: Path, count: int):  # type: ignore[no-untyped-def]
    """서쪽 낮은 곳에 고분 `count`건, 동쪽에 불교 1건을 둔 20×20 격자."""
    index = syn.land_index()
    zones, attributes = [], {}
    for number in range(count):
        code = syn.fake_code("11", 100 + number)
        zones.append(syn.Zone(code, "designated", syn.cell_box(number % 6, 2 * (number // 6))))
        attributes[code] = syn.attribute(mid="무덤", minor="왕릉")
    code = syn.fake_code("12", 900)
    zones.append(syn.Zone(code, "designated", syn.cell_box(18, 18)))
    attributes[code] = syn.attribute(mid="불교조각", minor="석조")
    boundary = syn.write_boundary(tmp_path / "boundary.gpkg", zones)
    attrs = syn.write_attributes(tmp_path / "attributes.json", attributes)
    return index, select_sites(load_heritage(boundary, attrs), index)


def grid_features(index: CellIndex) -> dict[str, np.ndarray]:
    """서쪽일수록 낮고 평평하며 하천에 가깝다."""
    column = (index.easting - syn.E0) // syn.CELL
    return {
        "elevation_m": (30.0 + 25.0 * column).astype(np.float32),
        "slope_deg": (0.5 + 1.5 * column).astype(np.float32),
        "relief_500m": (2.0 + 10.0 * column).astype(np.float32),
        "dist_water_m": (50.0 + 100.0 * column).astype(np.float32),
    }


def test_scoring_data_from_sites_and_features(tmp_path: Path) -> None:
    index, selection = synthetic_selection(tmp_path, 24)
    centers = syn.CELL / 2
    distance = site_distance_matrix(
        selection.sites.geometries, index.easting + centers, index.northing + centers
    )

    data = prepare_scoring_data(selection.sites, grid_features(index), distance)

    assert data.cell_count == 400
    assert data.site_count == 25
    assert data.components[TOMB] == (ENV, PROX)  # 24건
    assert data.components[BUDDHIST] == (PROX,)  # 1건
    assert data.shares[0].shape == (25, 7)
    assert data.shares[0].sum(axis=1).tolist() == pytest.approx([1.0] * 25)
    parts = type_parts(data, np.ones(25))
    environment = environment_similarity(parts)
    west = environment[(index.easting - syn.E0) // syn.CELL == 0]
    east = environment[(index.easting - syn.E0) // syn.CELL == 19]
    assert west.min() > east.max()
    assert set(combine(parts).types) == {TOMB, BUDDHIST}


def test_distance_table_shape_is_checked(tmp_path: Path) -> None:
    index, selection = synthetic_selection(tmp_path, 3)

    with pytest.raises(RiskComputationError, match="거리표"):
        prepare_scoring_data(
            selection.sites, grid_features(index), np.zeros((2, 400), dtype=np.float32)
        )


def test_type_parts_keep_the_environment_tables(tmp_path: Path) -> None:
    index, selection = synthetic_selection(tmp_path, 24)
    distance = site_distance_matrix(
        selection.sites.geometries, index.easting + 50.0, index.northing + 50.0
    )
    data = prepare_scoring_data(selection.sites, grid_features(index), distance)

    parts = type_parts(data, np.ones(data.site_count))
    tomb: TypeParts = parts[TOMB]

    assert tomb.tables is not None
    assert [table.feature.name for table in tomb.tables] == [
        "elevation_m",
        "slope_deg",
        "relief_500m",
        "dist_water_m",
    ]
    assert tomb.tables[0].site_fraction.sum() == pytest.approx(1.0)
    assert parts[BUDDHIST].tables is None
