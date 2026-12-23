"""저장 전 검사. 하나라도 어긋나면 모든 문제를 모아 한국어 오류 하나로 중단한다."""

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray

from chigis.geo.errors import FeatureValidationError, GridError
from chigis.geo.features import (
    AVAILABLE_FEATURES,
    DISTANCE_FEATURES,
    EXCLUSION_REASON_WATER,
    FRACTION_CODES,
)
from chigis.geo.grid import GridSpec
from chigis.geo.tables import EXCLUDED_SCHEMA, FEATURES_SCHEMA

FloatArray = NDArray[np.float64]

_SLOPE_RANGE = (0.0, 90.0)
_EXAMPLE_COUNT = 3


def _column(table: pa.Table, name: str) -> NDArray[np.generic]:
    return np.asarray(table.column(name).to_numpy())


def _examples(values: list[str]) -> str:
    return ", ".join(values[:_EXAMPLE_COUNT])


def _duplicates(ids: list[str]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for value in ids:
        if value in seen:
            repeated.append(value)
        seen.add(value)
    return repeated


def _is_sorted(easting: NDArray[np.generic], northing: NDArray[np.generic]) -> bool:
    """northing 내림차순, 같은 northing에서는 easting 오름차순인가."""
    if easting.size < 2:
        return True
    e = easting.astype(np.int64)
    n = northing.astype(np.int64)
    descending_n = n[1:] < n[:-1]
    same_n_ascending_e = (n[1:] == n[:-1]) & (e[1:] > e[:-1])
    return bool((descending_n | same_n_ascending_e).all())


def _check_range(
    problems: list[str], name: str, values: FloatArray, low: float, high: float | None
) -> None:
    finite = np.isfinite(values)
    outside = finite & (values < low)
    if high is not None:
        outside |= finite & (values > high)
    if outside.any():
        bounds = f"{low:g} 이상" if high is None else f"{low:g}–{high:g}"
        problems.append(
            f"{name}: 허용 범위({bounds})를 벗어난 값이 {int(outside.sum())}개 있습니다 "
            f"(최솟값 {float(values[finite].min()):g}, 최댓값 {float(values[finite].max()):g})."
        )


def _check_features(problems: list[str], features: pa.Table) -> None:
    for name in AVAILABLE_FEATURES:
        values = _column(features, name).astype(np.float64)
        bad = ~np.isfinite(values)
        if bad.any():
            problems.append(f"{name}: 빈 값 또는 무한대가 {int(bad.sum())}개 있습니다.")
        if name in FRACTION_CODES:
            _check_range(problems, name, values, 0.0, 1.0)
        elif name == "slope_deg":
            _check_range(problems, name, values, *_SLOPE_RANGE)
        elif name in DISTANCE_FEATURES or name == "relief_500m":
            _check_range(problems, name, values, 0.0, None)


def _check_ids(problems: list[str], table: pa.Table, label: str, spec: GridSpec) -> list[str]:
    ids: list[str] = table.column("cell_id").to_pylist()
    repeated = _duplicates(ids)
    if repeated:
        problems.append(
            f"{label}: 격자 ID가 중복됩니다 ({len(repeated)}건, 예: {_examples(repeated)})."
        )
    easting = _column(table, "easting").astype(np.int64)
    northing = _column(table, "northing").astype(np.int64)
    try:
        expected_ids = spec.cell_ids(easting, northing)
    except GridError as error:
        # 모서리 좌표 자체가 격자에 맞지 않으면(음수, 격자 크기의 배수 아님) ID를 만들 수 없다.
        problems.append(f"{label}: 모서리 좌표가 격자에 맞지 않습니다. {error}")
    else:
        if ids != expected_ids:
            problems.append(f"{label}: 격자 ID가 모서리 좌표(easting, northing)와 맞지 않습니다.")
    if not _is_sorted(easting, northing):
        problems.append(f"{label}: northing 내림차순, easting 오름차순 정렬이 아닙니다.")
    return ids


def _check_water(problems: list[str], features: pa.Table, excluded: pa.Table) -> None:
    kept = _column(features, "water_fraction").astype(np.float64)
    if (kept >= 0.5).any():
        problems.append(
            "features: water_fraction이 0.5 이상인데 분석에 남은 격자가 "
            f"{int((kept >= 0.5).sum())}개 있습니다."
        )
    dropped = _column(excluded, "water_fraction").astype(np.float64)
    _check_range(problems, "excluded water_fraction", dropped, 0.5, 1.0)
    reasons = set(excluded.column("reason").to_pylist())
    if reasons - {EXCLUSION_REASON_WATER}:
        problems.append(f"excluded: 알 수 없는 제외 이유가 있습니다: {sorted(reasons)}")


def validate_tables(
    features: pa.Table, excluded: pa.Table, boundary_cell_count: int, spec: GridSpec
) -> None:
    """저장할 두 표를 검사한다. 어긋나면 FeatureValidationError."""
    if not features.schema.equals(FEATURES_SCHEMA):
        raise FeatureValidationError("features 표의 열 구성이 약속과 다릅니다.")
    if not excluded.schema.equals(EXCLUDED_SCHEMA):
        raise FeatureValidationError("excluded 표의 열 구성이 약속과 다릅니다.")

    problems: list[str] = []
    if features.num_rows < 1:
        problems.append("분석할 격자가 하나도 없습니다.")

    kept_ids = _check_ids(problems, features, "features", spec)
    dropped_ids = _check_ids(problems, excluded, "excluded", spec)
    shared = sorted(set(kept_ids) & set(dropped_ids))
    if shared:
        problems.append(
            f"features와 excluded에 같은 격자 ID가 {len(shared)}개 있습니다 "
            f"(예: {_examples(shared)})."
        )
    total = features.num_rows + excluded.num_rows
    if total != boundary_cell_count:
        problems.append(
            f"features({features.num_rows})와 excluded({excluded.num_rows})의 합 {total}이 "
            f"경계 안 격자 수 {boundary_cell_count}와 다릅니다."
        )

    for name in ("lon", "lat"):
        if not np.isfinite(_column(features, name).astype(np.float64)).all():
            problems.append(f"{name}: 빈 값 또는 무한대가 있습니다.")
    _check_features(problems, features)
    _check_water(problems, features, excluded)

    if problems:
        raise FeatureValidationError(
            "저장 전 검사에 실패해 산출물을 쓰지 않았습니다. 이전 결과는 그대로 둡니다.\n- "
            + "\n- ".join(problems)
        )
