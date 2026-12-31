"""시가지 자료를 격자마다 세기(지어낸 자료)."""

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.catalog.manifest import MANIFEST_FILENAME
from chigis.catalog.store import raw_dir
from chigis.timeline import settlement
from chigis.timeline.errors import TimelineError
from tests.risk.synthetic import E0, N0
from tests.timeline import support

BOUNDS = (float(E0), float(N0), float(E0 + 500), float(N0 + 400))
FETCH = "uv run chigis fetch --only dlr_wsf_evolution"


def cells() -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """500m × 400m의 격자 20개를 섞은 순서."""
    east, north = np.meshgrid(np.arange(5) * 100 + E0, np.arange(4) * 100 + N0)
    order = np.random.default_rng(3).permutation(20)
    return east.ravel()[order].astype(np.int64), north.ravel()[order].astype(np.int64)


def counted(data_dir: Path, until: tuple[int, ...]) -> dict[int, NDArray[np.int64]]:
    east, north = cells()
    source = settlement.find_source(data_dir)
    extent = settlement.extent_of(east, north)
    years = settlement.read_years(source.path, extent)
    return settlement.built_pixels(years, extent, east, north, until)


def test_each_cell_counts_the_pixels_built_up_by_each_year(tmp_path: Path) -> None:
    source = support.settlement_around(BOUNDS)
    support.write_settlement(tmp_path, source)
    east, north = cells()

    found = counted(tmp_path, (1985, 2000, 2015))

    for year, counts in found.items():
        expected = support.settled_pixels(source, east, north, year)
        assert counts.tolist() == expected.tolist(), year
    assert 0 < found[1985].sum() < found[2000].sum() < found[2015].sum() < 2000


def test_zero_is_never_counted_as_built_up(tmp_path: Path) -> None:
    source = support.settlement_around(BOUNDS)
    empty = support.Settlement(np.zeros_like(source.values), source.west, source.north)
    support.write_settlement(tmp_path, empty)

    assert counted(tmp_path, (2015,))[2015].tolist() == [0] * 20


def test_missing_data_says_how_to_fetch_it(tmp_path: Path) -> None:
    with pytest.raises(TimelineError, match=f"받은 시가지 자료가 없습니다.*{FETCH}"):
        settlement.find_source(tmp_path)


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("changed", "받은 기록과 다릅니다"),
        ("removed", "받은 기록과 다릅니다"),
        ("manifest", "받은 기록을 읽을 수 없습니다"),
    ],
)
def test_changed_data_is_refused(damage: str, message: str, tmp_path: Path) -> None:
    path = support.write_settlement(tmp_path, support.settlement_around(BOUNDS))
    folder = raw_dir(tmp_path, "dlr_wsf_evolution")
    if damage == "changed":
        with path.open("ab") as stream:
            stream.write(b"\0")
    elif damage == "removed":
        path.unlink()
    else:
        (folder / MANIFEST_FILENAME).write_text("[]", encoding="utf-8")

    with pytest.raises(TimelineError, match=message):
        settlement.find_source(tmp_path)


def read(data_dir: Path) -> None:
    east, north = cells()
    settlement.read_years(settlement.find_source(data_dir).path, settlement.extent_of(east, north))


@pytest.mark.parametrize("bad", [1984, 2016, -1, 255])
def test_values_that_are_not_years_are_refused(bad: int, tmp_path: Path) -> None:
    source = support.settlement_around(BOUNDS)
    values = source.values.copy()
    values[0, 0] = bad
    support.write_settlement(tmp_path, support.Settlement(values, source.west, source.north))

    with pytest.raises(TimelineError, match="아닌 값이 1화소"):
        read(tmp_path)


@pytest.mark.parametrize(
    ("crs", "dtype", "message"),
    [("EPSG:3857", "int32", "좌표계"), ("EPSG:4326", "float32", "정수형")],
)
def test_data_in_another_form_is_refused(
    crs: str, dtype: str, message: str, tmp_path: Path
) -> None:
    support.write_settlement(tmp_path, support.settlement_around(BOUNDS), crs=crs, dtype=dtype)

    with pytest.raises(TimelineError, match=message):
        read(tmp_path)


def test_data_that_does_not_cover_the_cells_is_refused(tmp_path: Path) -> None:
    source = support.settlement_around(BOUNDS, margin=0.0)
    # 동쪽 열을 잘라 낸다.
    narrow = support.Settlement(source.values[:, :-3], source.west, source.north)
    support.write_settlement(tmp_path, narrow)

    with pytest.raises(TimelineError, match="다 덮지 않습니다"):
        read(tmp_path)
