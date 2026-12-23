"""격자 벡터 타일: 속성, 버림, 등급 일치, 빠진 격자 검사(시험용 인공 값)."""

import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyogrio
import pytest

from chigis.display import display_score
from chigis.geo.crs import lonlat_to_analysis_array
from chigis.mapdata import tiles
from chigis.risk.errors import OutputCheckError, RiskInputError
from tests.mapdata import support

PROPERTIES = (
    "e",
    "n",
    "risk",
    "confidence",
    "uncertainty",
    "environment",
    "tomb",
    "buddhist",
    "fortress",
    "living",
)


def below(value: float) -> np.float32:
    return np.float32(np.nextafter(np.float32(value), np.float32(0)))


# --- 버림 ----------------------------------------------------------------------------------------


def test_scores_are_truncated_not_rounded() -> None:
    values = np.array([0, 0.9, 61.0, 61.3, 84.96, below(85), 85.0, 99.999, 100], dtype=np.float32)

    result = tiles.truncated_scores(values, "risk_score")

    assert result.tolist() == [0, 0, 61, 61, 84, 84, 85, 99, 100]
    assert result.dtype == np.int32


def test_truncation_agrees_with_the_display_rule() -> None:
    generator = np.random.default_rng(1)
    edges = np.arange(1, 101, dtype=np.float32)
    values = np.concatenate(
        [
            edges,
            np.nextafter(edges, np.float32(0)),
            np.nextafter(edges[:-1], np.float32(200)),
            (generator.integers(0, 1001, size=500) / 10).astype(np.float32),
            (generator.random(500) * 100).astype(np.float32),
        ]
    )

    result = tiles.truncated_scores(values, "risk_score")

    assert result.tolist() == [int(display_score(value)) for value in values]


def test_double_scores_are_rejected() -> None:
    with pytest.raises(RiskInputError, match="float32"):
        tiles.truncated_scores(np.array([1.0, 2.0]), "risk_score")


@pytest.mark.parametrize("bad", [np.nan, -0.1, 100.5])
def test_scores_outside_the_range_are_rejected(bad: float) -> None:
    with pytest.raises(OutputCheckError, match="risk_score"):
        tiles.truncated_scores(np.array([1.0, bad], dtype=np.float32), "risk_score")


# --- 타일 속성 ------------------------------------------------------------------------------------


def table_and_corners() -> tuple[pa.Table, np.ndarray, np.ndarray]:
    easting, northing = support.corners(range(6), range(4))
    return support.risk_table(easting, northing), easting, northing


def test_tile_scores_have_the_documented_names_and_values() -> None:
    table, _, _ = table_and_corners()

    result = tiles.tile_scores(table)

    assert tuple(result) == PROPERTIES[2:]
    for name, column in (
        ("risk", "risk_score"),
        ("confidence", "data_confidence"),
        ("uncertainty", "prediction_uncertainty"),
        ("environment", "environment_score"),
        ("tomb", "score_tomb"),
        ("living", "score_living"),
    ):
        expected = [int(display_score(np.float32(v))) for v in table.column(column).to_numpy()]
        assert result[name].tolist() == expected


@pytest.mark.parametrize(
    "column", ["risk_level", "confidence_level", "uncertainty_level", "environment_level"]
)
def test_a_level_that_differs_from_the_truncated_score_is_an_error(column: str) -> None:
    table, _, _ = table_and_corners()
    position = table.column_names.index(column)
    levels = table.column(column).to_numpy().copy()
    levels[3] = 1 if levels[3] != 1 else 2
    broken = table.set_column(position, column, pa.array(levels, pa.int8()))

    with pytest.raises(OutputCheckError, match=column):
        tiles.tile_scores(broken)


def test_a_missing_score_column_is_an_error() -> None:
    table, _, _ = table_and_corners()

    with pytest.raises(RiskInputError, match="score_tomb"):
        tiles.tile_scores(table.drop_columns(["score_tomb"]))


# --- PMTiles -------------------------------------------------------------------------------------


def metadata(path: Path) -> dict[str, Any]:
    """PMTiles v3의 메타데이터 JSON(머리말 24–39바이트가 위치와 길이, 내부 압축은 gzip)."""
    data = path.read_bytes()
    offset = int.from_bytes(data[24:32], "little")
    length = int.from_bytes(data[32:40], "little")
    payload: dict[str, Any] = json.loads(gzip.decompress(data[offset : offset + length]))
    return payload


def written(tmp_path: Path, columns: range = range(8), rows: range = range(5)) -> Path:
    easting, northing = support.corners(columns, rows)
    scores = tiles.tile_scores(support.risk_table(easting, northing))
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "grid.pmtiles"
    tiles.write_grid_tiles(tiles.grid_frame(easting, northing, scores), path)
    return path


def test_the_tiles_carry_the_cells_and_their_attributes(tmp_path: Path) -> None:
    easting, northing = support.corners(range(8), range(5))
    table = support.risk_table(easting, northing)
    scores = tiles.tile_scores(table)

    path = written(tmp_path)
    tiles.verify_grid_tiles(path, easting, northing)

    layers = metadata(path)["vector_layers"]
    assert [layer["id"] for layer in layers] == ["grid"]
    assert set(layers[0]["fields"]) == set(PROPERTIES)  # 브라우저가 보는 속성
    frame = pyogrio.read_dataframe(path, layer="grid", ZOOM_LEVEL=13)
    assert set(frame.columns) == {*PROPERTIES, "geometry", "mvt_id"}  # mvt_id는 GDAL이 붙인다
    assert all(frame[name].dtype.kind == "i" for name in PROPERTIES)
    by_cell = frame.drop_duplicates(["e", "n"]).set_index(["e", "n"])
    for row, (east, north) in enumerate(zip(easting.tolist(), northing.tolist(), strict=True)):
        found = by_cell.loc[(east // 100, north // 100)]
        assert [int(found[name]) for name in PROPERTIES[2:]] == [
            int(scores[name][row]) for name in PROPERTIES[2:]
        ]
    assert len(by_cell) == easting.size


def test_the_tiles_hold_the_cell_squares_in_their_place(tmp_path: Path) -> None:
    path = written(tmp_path, range(1), range(1))

    frame = pyogrio.read_dataframe(path, layer="grid", ZOOM_LEVEL=13)

    west, south, east, north = frame.to_crs(4326).total_bounds
    lon, lat = lonlat_to_analysis_array(np.array([west, east]), np.array([south, north]))
    assert lon.tolist() == pytest.approx([support.E0, support.E0 + 100], abs=4)
    assert lat.tolist() == pytest.approx([support.N0, support.N0 + 100], abs=4)


def test_the_zoom_range_is_eight_to_thirteen(tmp_path: Path) -> None:
    header = written(tmp_path).read_bytes()[:127]

    # PMTiles v3 머리말의 100·101번째 바이트가 최소·최대 줌이다.
    assert header[:7] == b"PMTiles"
    assert (header[100], header[101]) == (8, 13)


def test_the_same_input_gives_the_same_bytes(tmp_path: Path) -> None:
    first = written(tmp_path / "a")
    second = written(tmp_path / "b")

    assert first.read_bytes() == second.read_bytes()


def test_a_tile_set_with_one_cell_missing_is_rejected(tmp_path: Path) -> None:
    easting, northing = support.corners(range(8), range(5))
    scores = tiles.tile_scores(support.risk_table(easting, northing))
    frame = tiles.grid_frame(easting, northing, scores)
    path = tmp_path / "grid.pmtiles"
    tiles.write_grid_tiles(frame.iloc[1:], path)

    with pytest.raises(OutputCheckError, match="빠진 격자 1개"):
        tiles.verify_grid_tiles(path, easting, northing)


def test_cells_that_gdal_drops_over_the_feature_limit_are_noticed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    easting, northing = support.corners(range(8), range(5))
    monkeypatch.setattr(tiles, "MAX_TILE_FEATURES", 5)
    path = written(tmp_path)  # GDAL은 경고 없이 격자를 버린다.

    with pytest.raises(OutputCheckError, match="빠진 격자"):
        tiles.verify_grid_tiles(path, easting, northing)


def test_zoom_eight_is_checked_separately_from_zoom_thirteen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 서로 멀리 떨어진 격자는 줌 13에서는 다른 타일이지만 줌 8에서는 한 타일이다.
    easting, northing = support.corners(range(0, 600, 150), range(1))
    monkeypatch.setattr(tiles, "MAX_TILE_FEATURES", 2)
    scores = tiles.tile_scores(support.risk_table(easting, northing))
    path = tmp_path / "grid.pmtiles"
    tiles.write_grid_tiles(tiles.grid_frame(easting, northing, scores), path)
    assert len(pyogrio.read_dataframe(path, layer="grid", ZOOM_LEVEL=13)) >= 4  # 전제

    with pytest.raises(OutputCheckError, match="줌 8"):
        tiles.verify_grid_tiles(path, easting, northing)


def test_an_unreadable_tile_file_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "grid.pmtiles"
    path.write_bytes(b"PMTiles\x03 broken")

    with pytest.raises(OutputCheckError, match="읽을 수 없"):
        tiles.verify_grid_tiles(path, *support.corners(range(2), range(2)))
