"""산출 표의 열 구성(스키마)과 표 만들기.

열 순서와 자료형은 여기서만 정한다. 저장하는 표와 저장 전에 검사하는 표가 같은 객체다.
"""

from typing import Final

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray

from chigis.geo.features import AVAILABLE_FEATURES

FloatArray = NDArray[np.float64]
Float32Array = NDArray[np.float32]
IntArray = NDArray[np.int64]


def _field(name: str, kind: pa.DataType) -> pa.Field:
    return pa.field(name, kind, nullable=False)


FEATURES_SCHEMA: Final = pa.schema(
    [
        _field("cell_id", pa.string()),
        _field("easting", pa.int32()),
        _field("northing", pa.int32()),
        _field("lon", pa.float64()),
        _field("lat", pa.float64()),
        *[_field(name, pa.float32()) for name in AVAILABLE_FEATURES],
    ]
)

EXCLUDED_SCHEMA: Final = pa.schema(
    [
        _field("cell_id", pa.string()),
        _field("easting", pa.int32()),
        _field("northing", pa.int32()),
        _field("reason", pa.string()),
        _field("water_fraction", pa.float32()),
    ]
)


def features_table(
    cell_ids: list[str],
    easting: IntArray,
    northing: IntArray,
    lon: FloatArray,
    lat: FloatArray,
    values: dict[str, Float32Array],
) -> pa.Table:
    """피처 표. `values`는 FEATURES_SCHEMA의 피처 열 이름을 모두 가져야 한다."""
    columns: dict[str, pa.Array] = {
        "cell_id": pa.array(cell_ids, type=pa.string()),
        "easting": pa.array(easting.astype(np.int32)),
        "northing": pa.array(northing.astype(np.int32)),
        "lon": pa.array(lon),
        "lat": pa.array(lat),
    }
    for name in AVAILABLE_FEATURES:
        columns[name] = pa.array(values[name].astype(np.float32, copy=False))
    return pa.table(columns, schema=FEATURES_SCHEMA)


def excluded_table(
    cell_ids: list[str],
    easting: IntArray,
    northing: IntArray,
    reasons: list[str],
    water_fraction: Float32Array,
) -> pa.Table:
    """분석에서 뺀 격자 표."""
    return pa.table(
        {
            "cell_id": pa.array(cell_ids, type=pa.string()),
            "easting": pa.array(easting.astype(np.int32)),
            "northing": pa.array(northing.astype(np.int32)),
            "reason": pa.array(reasons, type=pa.string()),
            "water_fraction": pa.array(water_fraction.astype(np.float32, copy=False)),
        },
        schema=EXCLUDED_SCHEMA,
    )
