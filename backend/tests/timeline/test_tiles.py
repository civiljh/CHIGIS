"""연도별 타일: 속성, 다시 읽어 확인, 크기 제한."""

from pathlib import Path

import numpy as np
import pyogrio
import pytest
from numpy.typing import NDArray

from chigis.risk.errors import OutputCheckError
from chigis.timeline import tiles
from tests.histmap import reader
from tests.risk.synthetic import E0, N0

YEARS = (1985, 2026)


def cells(columns: int = 6, rows: int = 5) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    east, north = np.meshgrid(np.arange(columns) * 100 + E0, np.arange(rows) * 100 + N0)
    return east.ravel().astype(np.int64), north.ravel().astype(np.int64)


def sample_properties(size: int) -> dict[str, NDArray[np.int32]]:
    generator = np.random.default_rng(8)
    scores = {year: generator.uniform(0, 100, size).astype(np.float32) for year in YEARS}
    settled = {1985: generator.integers(0, 101, size)}
    return tiles.properties(scores, settled)


def test_scores_lose_their_fraction_and_counts_are_percentages() -> None:
    scores = {
        2026: np.array([0.0, 4.999, 100.0], dtype=np.float32),
        1985: np.array([65.0, 64.9, 0.5], dtype=np.float32),
    }

    found = tiles.properties(scores, {1985: np.array([0, 37, 100], dtype=np.int64)})

    assert list(found) == ["s1985", "s2026", "b1985"]
    assert found["s2026"].tolist() == [0, 4, 100]
    assert found["s1985"].tolist() == [65, 64, 0]
    assert found["b1985"].tolist() == [0, 37, 100]
    assert {values.dtype for values in found.values()} == {np.dtype(np.int32)}


def test_the_tiles_hold_every_cell_and_its_values(tmp_path: Path) -> None:
    easting, northing = cells()
    columns = sample_properties(easting.size)

    made = tiles.build_tiles(easting, northing, columns)

    path = tmp_path / "timeline.pmtiles"
    path.write_bytes(made.content)
    assert (made.min_zoom, made.max_zoom) == (8, 12)
    assert made.count == len(reader.read(made.content).tiles)
    west, south, east, north = made.bounds
    assert 128.9 < west < east < 129.5
    assert 35.6 < south < north < 36.1
    frame = pyogrio.read_dataframe(path, layer="timeline", read_geometry=False, ZOOM_LEVEL=12)
    assert {"e", "n", "s1985", "s2026", "b1985"} <= set(frame.columns)
    expected = {
        (int(e) // 100, int(n) // 100): (int(a), int(b), int(c))
        for e, n, a, b, c in zip(
            easting,
            northing,
            columns["s1985"],
            columns["s2026"],
            columns["b1985"],
            strict=True,
        )
    }
    found = {
        (int(row.e), int(row.n)): (int(row.s1985), int(row.s2026), int(row.b1985))
        for row in frame.itertuples()
    }
    assert found == expected


@pytest.mark.parametrize("changed", ["s1985", "b1985"])
def test_a_value_that_differs_from_the_table_is_found(changed: str, tmp_path: Path) -> None:
    easting, northing = cells()
    columns = sample_properties(easting.size)
    made = tiles.build_tiles(easting, northing, columns)
    path = tmp_path / "timeline.pmtiles"
    path.write_bytes(made.content)
    wrong = dict(columns)
    wrong[changed] = columns[changed] + 1

    tiles.verify_values(path, easting, northing, columns, 12)
    with pytest.raises(OutputCheckError, match=f"{changed} 값이 표와 다른 격자가 30개"):
        tiles.verify_values(path, easting, northing, wrong, 12)


def test_a_sample_of_a_thousand_cells_is_checked() -> None:
    first, second = tiles._sample(5_000), tiles._sample(5_000)

    assert first.size == 1_000
    assert np.array_equal(first, second)
    assert np.unique(first).size == 1_000
    assert first.max() < 5_000
    assert tiles._sample(30).tolist() == list(range(30))


def test_tiles_that_are_too_large_stop_at_zoom_eleven(monkeypatch: pytest.MonkeyPatch) -> None:
    easting, northing = cells()
    monkeypatch.setattr(tiles, "SIZE_LIMIT_BYTES", 100)

    made = tiles.build_tiles(easting, northing, sample_properties(easting.size))

    assert (made.min_zoom, made.max_zoom) == (8, 11)


def test_the_same_values_give_the_same_bytes() -> None:
    easting, northing = cells()
    columns = sample_properties(easting.size)

    assert (
        tiles.build_tiles(easting, northing, columns).content
        == tiles.build_tiles(easting, northing, columns).content
    )
