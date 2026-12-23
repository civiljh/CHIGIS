"""격자와 겹치는 지정·보호구역, 가장 가까운 구역(시험용 인공 도형)."""

from pathlib import Path

import pytest
from shapely.geometry import box

from chigis.store import AnalysisStore, CellHeritage
from tests.store import support

E, N = support.BASE_E, support.BASE_N


def _around(data_dir: Path, sites: list[support.Site], col: int, row: int) -> CellHeritage:
    support.build_world(data_dir, support.World(sites=sites))
    snapshot = AnalysisStore(data_dir).current()
    return snapshot.heritage_around(snapshot.cell(support.cell_id(col, row)))


def _site(code: str, west: float, south: float, width: float = 20, **extra: str) -> support.Site:
    """(E + west, N + south)에서 시작하는 작은 정사각형 구역."""
    geometry = box(E + west, N + south, E + west + width, N + south + width)
    return support.Site(code, f"시험용 {code}", geometry, **extra)


def test_default_world_overlaps_and_nearest(tmp_path: Path) -> None:
    found = _around(tmp_path, support.default_sites(), 1, 1)

    assert [(m.code, m.zone) for m in found.overlaps] == [
        ("S1", "designated"),
        ("S1", "protection"),
    ]
    assert found.nearest is not None
    assert (found.nearest.match.code, found.nearest.match.zone) == ("S1", "designated")
    assert found.nearest.distance_m == 0.0
    first = found.overlaps[0]
    assert (first.name, first.designation, first.type, first.era) == (
        "시험용 사적 1",
        "사적",
        "tomb",
        "시험 시대",
    )


def test_the_nearest_distance_is_measured_from_the_cell_centre(tmp_path: Path) -> None:
    # (0,0) 격자의 중심은 (E+50, N+50)이고, 동쪽 구역의 서쪽 끝까지는 170m다.
    sites = [_site("A", 220, 40, type="buddhist")]

    found = _around(tmp_path, sites, 0, 0)

    assert found.overlaps == ()
    assert found.nearest is not None
    assert found.nearest.distance_m == pytest.approx(170.0)


def test_a_touching_site_does_not_overlap(tmp_path: Path) -> None:
    sites = [_site("A", 100, 40)]  # (0,0) 격자의 동쪽 변에 닿는다

    found = _around(tmp_path, sites, 0, 0)

    assert found.overlaps == ()
    assert found.nearest is not None
    assert found.nearest.distance_m == pytest.approx(50.0)


def test_a_site_that_covers_part_of_the_cell_but_not_the_centre_overlaps(tmp_path: Path) -> None:
    sites = [_site("A", 0, 0, type="living")]

    found = _around(tmp_path, sites, 0, 0)

    assert [m.code for m in found.overlaps] == ["A"]
    assert found.nearest is not None
    assert found.nearest.distance_m == pytest.approx((30**2 + 30**2) ** 0.5)


def test_overlaps_are_ordered_by_area_then_code(tmp_path: Path) -> None:
    sites = [
        _site("B-small", 0, 0, width=10),
        _site("A-small", 20, 20, width=10),
        _site("C-large", 50, 50, width=40),
    ]

    found = _around(tmp_path, sites, 0, 0)

    assert [m.code for m in found.overlaps] == ["C-large", "A-small", "B-small"]


def test_among_equally_near_sites_the_larger_overlap_wins(tmp_path: Path) -> None:
    # 두 구역 모두 중심을 덮는다(거리 0). 겹친 면적이 넓은 쪽을 고른다.
    sites = [_site("A", 40, 40, width=20), _site("B", 30, 30, width=40)]

    found = _around(tmp_path, sites, 0, 0)

    assert found.nearest is not None
    assert found.nearest.match.code == "B"
    assert found.nearest.distance_m == 0.0


def test_among_equal_sites_the_smaller_code_wins(tmp_path: Path) -> None:
    sites = [_site("B", 40, 40), _site("A", 40, 40)]

    found = _around(tmp_path, sites, 0, 0)

    assert found.nearest is not None
    assert found.nearest.match.code == "A"


def test_one_site_prefers_the_designated_part_when_both_are_as_near(tmp_path: Path) -> None:
    sites = [
        _site("A", 40, 40, zone_kind="protection"),
        _site("A", 40, 40, zone_kind="designated"),
    ]

    found = _around(tmp_path, sites, 0, 0)

    assert found.nearest is not None
    assert found.nearest.match.zone == "designated"


def test_the_nearer_part_of_a_site_names_the_zone(tmp_path: Path) -> None:
    sites = [
        _site("A", 300, 40, zone_kind="designated"),
        _site("A", 200, 40, zone_kind="protection"),
    ]

    found = _around(tmp_path, sites, 0, 0)

    assert found.nearest is not None
    assert found.nearest.match.zone == "protection"
    assert found.nearest.distance_m == pytest.approx(150)


def test_natural_heritage_is_part_of_the_search(tmp_path: Path) -> None:
    sites = [
        _site("N", 140, 40, designation="천연기념물", type=None),  # type: ignore[arg-type]
        _site("T", 500, 40),
    ]

    found = _around(tmp_path, sites, 0, 0)

    assert found.nearest is not None
    assert (found.nearest.match.code, found.nearest.match.type) == ("N", None)


def test_no_heritage_at_all(tmp_path: Path) -> None:
    found = _around(tmp_path, [], 0, 0)

    assert (found.overlaps, found.nearest) == ((), None)


@pytest.mark.parametrize("distance", [2999.0, 3000.0, 3001.0])
def test_the_distance_is_not_rounded_before_it_is_compared(tmp_path: Path, distance: float) -> None:
    sites = [_site("A", 50 + distance, 40)]

    found = _around(tmp_path, sites, 0, 0)

    assert found.nearest is not None
    assert found.nearest.distance_m == pytest.approx(distance, abs=1e-6)
