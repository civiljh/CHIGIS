"""저장 전 검사. 정상 표를 하나 만들고, 한 곳씩 망가뜨려 해당 검사가 잡는지 본다."""

from collections.abc import Callable

import numpy as np
import pyarrow as pa
import pytest

from chigis.geo.errors import FeatureValidationError
from chigis.geo.features import AVAILABLE_FEATURES
from chigis.geo.grid import GridSpec
from chigis.geo.tables import excluded_table, features_table
from chigis.geo.validate import validate_tables

SPEC = GridSpec(100)


def valid_values(count: int) -> dict[str, np.ndarray]:
    values = {name: np.full(count, 1.0, dtype=np.float32) for name in AVAILABLE_FEATURES}
    values["slope_deg"] = np.full(count, 10.0, dtype=np.float32)
    values["water_fraction"] = np.full(count, 0.1, dtype=np.float32)
    return values


def make_tables(
    count: int = 4,
    excluded_count: int = 2,
    mutate: Callable[[dict[str, np.ndarray]], None] | None = None,
) -> tuple[pa.Table, pa.Table, int]:
    """위쪽 줄(northing 큼)부터 서쪽 순으로 정렬된 정상 표. 남은 격자 뒤에 뺀 격자를 둔다."""
    easting = np.array([1_000_000 + 100 * i for i in range(count)], dtype=np.int64)
    northing = np.full(count, 1_700_000, dtype=np.int64)
    values = valid_values(count)
    if mutate is not None:
        mutate(values)
    dropped_e = np.array([1_000_000 + 100 * i for i in range(excluded_count)], dtype=np.int64)
    dropped_n = np.full(excluded_count, 1_699_900, dtype=np.int64)
    features = features_table(
        SPEC.cell_ids(easting, northing),
        easting,
        northing,
        np.full(count, 129.2),
        np.full(count, 35.8),
        values,
    )
    excluded = excluded_table(
        SPEC.cell_ids(dropped_e, dropped_n),
        dropped_e,
        dropped_n,
        ["water"] * excluded_count,
        np.full(excluded_count, 0.6, dtype=np.float32),
    )
    return features, excluded, count + excluded_count


def run(tables: tuple[pa.Table, pa.Table, int]) -> None:
    features, excluded, boundary_count = tables
    validate_tables(features, excluded, boundary_count, SPEC)


def test_valid_tables_pass() -> None:
    run(make_tables())


def test_empty_features_are_rejected() -> None:
    features, excluded, _ = make_tables(count=0, excluded_count=1)

    with pytest.raises(FeatureValidationError, match="하나도 없습니다"):
        validate_tables(features, excluded, 1, SPEC)


def test_counts_must_add_up_to_the_boundary_cells() -> None:
    features, excluded, boundary_count = make_tables()

    with pytest.raises(FeatureValidationError, match="경계 안 격자 수"):
        validate_tables(features, excluded, boundary_count + 1, SPEC)


def test_duplicate_cell_ids_are_rejected() -> None:
    features, excluded, boundary_count = make_tables()
    ids = features.column("cell_id").to_pylist()
    ids[1] = ids[0]
    broken = features.set_column(0, features.schema.field("cell_id"), pa.array(ids))

    with pytest.raises(FeatureValidationError, match="중복"):
        validate_tables(broken, excluded, boundary_count, SPEC)


def test_cell_id_must_match_the_corner_coordinates() -> None:
    features, excluded, boundary_count = make_tables()
    ids = features.column("cell_id").to_pylist()
    ids[0] = "100m_E1999900_N1700000"
    broken = features.set_column(0, features.schema.field("cell_id"), pa.array(ids))

    with pytest.raises(FeatureValidationError, match="맞지 않습니다"):
        validate_tables(broken, excluded, boundary_count, SPEC)


@pytest.mark.parametrize("bad_easting", [1_000_050, -100])
def test_corner_coordinates_off_the_grid_are_reported_not_raised_as_grid_errors(
    bad_easting: int,
) -> None:
    features, excluded, boundary_count = make_tables()
    easting = np.array(features.column("easting").to_pylist(), dtype=np.int32)
    easting[0] = bad_easting
    broken = features.set_column(
        features.schema.get_field_index("easting"),
        features.schema.field("easting"),
        pa.array(easting, type=pa.int32()),
    )

    with pytest.raises(FeatureValidationError, match="모서리 좌표가 격자에 맞지 않습니다"):
        validate_tables(broken, excluded, boundary_count, SPEC)


def test_a_cell_in_both_tables_is_rejected() -> None:
    features, _, boundary_count = make_tables()
    clash = excluded_table(
        features.column("cell_id").to_pylist()[:2],
        np.array(features.column("easting").to_pylist()[:2], dtype=np.int64),
        np.array(features.column("northing").to_pylist()[:2], dtype=np.int64),
        ["water", "water"],
        np.array([0.6, 0.6], dtype=np.float32),
    )

    with pytest.raises(FeatureValidationError, match="같은 격자 ID"):
        validate_tables(features, clash, boundary_count, SPEC)


def test_unsorted_features_are_rejected() -> None:
    features, excluded, boundary_count = make_tables()
    shuffled = features.take([1, 0, 2, 3])

    with pytest.raises(FeatureValidationError, match="정렬"):
        validate_tables(shuffled, excluded, boundary_count, SPEC)


@pytest.mark.parametrize("name", AVAILABLE_FEATURES)
@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_missing_or_infinite_values_are_rejected_in_every_feature(name: str, bad: float) -> None:
    def mutate(values: dict[str, np.ndarray]) -> None:
        values[name][2] = bad

    with pytest.raises(FeatureValidationError, match=f"{name}: 빈 값 또는 무한대"):
        run(make_tables(mutate=mutate))


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("tree_fraction", 1.01),
        ("crop_fraction", -0.01),
        ("built_fraction", 2.0),
        ("slope_deg", 90.5),
        ("slope_deg", -0.1),
        ("dist_water_m", -1.0),
        ("dist_river_m", -0.001),
        ("relief_500m", -5.0),
    ],
)
def test_out_of_range_values_are_rejected(name: str, bad: float) -> None:
    def mutate(values: dict[str, np.ndarray]) -> None:
        values[name][0] = bad

    with pytest.raises(FeatureValidationError, match=f"{name}: 허용 범위"):
        run(make_tables(mutate=mutate))


@pytest.mark.parametrize(
    ("name", "good"),
    [
        ("tree_fraction", 0.0),
        ("tree_fraction", 1.0),
        ("slope_deg", 0.0),
        ("slope_deg", 90.0),
        ("dist_water_m", 0.0),
        ("tpi_500m", -50.0),
        ("elevation_m", -3.0),
    ],
)
def test_limit_values_are_accepted(name: str, good: float) -> None:
    def mutate(values: dict[str, np.ndarray]) -> None:
        values[name][0] = good

    run(make_tables(mutate=mutate))


def test_a_water_cell_must_not_stay_in_the_analysis() -> None:
    def mutate(values: dict[str, np.ndarray]) -> None:
        values["water_fraction"][1] = 0.5

    with pytest.raises(FeatureValidationError, match=r"water_fraction이 0\.5 이상"):
        run(make_tables(mutate=mutate))


def test_excluded_cells_must_have_at_least_half_water() -> None:
    features, excluded, boundary_count = make_tables()
    low = excluded_table(
        excluded.column("cell_id").to_pylist(),
        np.array(excluded.column("easting").to_pylist(), dtype=np.int64),
        np.array(excluded.column("northing").to_pylist(), dtype=np.int64),
        ["water", "water"],
        np.array([0.6, 0.49], dtype=np.float32),
    )

    with pytest.raises(FeatureValidationError, match="excluded water_fraction"):
        validate_tables(features, low, boundary_count, SPEC)


def test_unknown_exclusion_reason_is_rejected() -> None:
    features, excluded, boundary_count = make_tables()
    odd = excluded_table(
        excluded.column("cell_id").to_pylist(),
        np.array(excluded.column("easting").to_pylist(), dtype=np.int64),
        np.array(excluded.column("northing").to_pylist(), dtype=np.int64),
        ["water", "swamp"],
        np.array([0.6, 0.6], dtype=np.float32),
    )

    with pytest.raises(FeatureValidationError, match="제외 이유"):
        validate_tables(features, odd, boundary_count, SPEC)


def test_wrong_column_layout_is_rejected() -> None:
    features, excluded, boundary_count = make_tables()

    with pytest.raises(FeatureValidationError, match="열 구성"):
        validate_tables(features.drop_columns(["tpi_500m"]), excluded, boundary_count, SPEC)
    with pytest.raises(FeatureValidationError, match="열 구성"):
        validate_tables(features, excluded.drop_columns(["reason"]), boundary_count, SPEC)


def test_all_problems_are_reported_together() -> None:
    def mutate(values: dict[str, np.ndarray]) -> None:
        values["slope_deg"][0] = 120.0
        values["dist_river_m"][1] = -3.0

    with pytest.raises(FeatureValidationError) as caught:
        run(make_tables(mutate=mutate))

    message = str(caught.value)
    assert "slope_deg" in message
    assert "dist_river_m" in message
    assert "이전 결과는 그대로" in message
