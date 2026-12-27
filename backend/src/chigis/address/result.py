"""`data/address/`의 형식, 쓰기와 서버가 읽기.

표 둘(`addresses.parquet`, `lots.parquet`)과 요약(`address.json`)이다. 요약은 표의 이름과 SHA-256을
적고 마지막에 바꾼다. 표가 기록과 다르면 쓰지 않는다(503).
"""

import hashlib
import logging
import threading
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Final, Literal, Self

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chigis.address.columns import Column, NumberColumn, TextColumn
from chigis.address.search import (
    Address,
    AddressIndex,
    AddressTable,
    RelatedLot,
    Source,
    address_values,
)
from chigis.results import ResultStore, ResultUnavailableError

DIRNAME: Final = "address"
DOCUMENT_NAME: Final = "address.json"
ADDRESS_TABLE: Final = "addresses.parquet"
LOT_TABLE: Final = "lots.parquet"
TABLE_NAMES: Final = (ADDRESS_TABLE, LOT_TABLE)
SCHEMA_VERSION: Final = 1
_LABEL: Final = "주소 찾기"

_ADDRESS_SCHEMA: Final = pa.schema(
    [
        ("road_code", pa.string()),
        ("underground", pa.int8()),
        ("main", pa.int32()),
        ("sub", pa.int32()),
        ("road", pa.string()),
        ("district", pa.string()),
        ("ri", pa.string()),
        ("mountain", pa.int8()),
        ("lot_main", pa.int32()),
        ("lot_sub", pa.int32()),
        ("postal_code", pa.string()),
        ("building_name", pa.string()),
        ("source", pa.string()),
        ("basis", pa.string()),
        ("lon", pa.float64()),
        ("lat", pa.float64()),
        ("within_m", pa.int32()),
        ("west", pa.float64()),
        ("south", pa.float64()),
        ("east", pa.float64()),
        ("north", pa.float64()),
        ("area_name", pa.string()),
    ]
)
_LOT_SCHEMA: Final = pa.schema(
    [
        ("address", pa.int32()),
        ("district", pa.string()),
        ("ri", pa.string()),
        ("mountain", pa.int8()),
        ("lot_main", pa.int32()),
        ("lot_sub", pa.int32()),
    ]
)

_NULLABLE: Final = frozenset({"lon", "lat", "within_m", "area_name"})

logger = logging.getLogger(__name__)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class PlaceShare(_Model):
    source: Source
    within_m: int | None
    count: int = Field(ge=0)
    percent: float = Field(ge=0, le=100)


class HiddenBand(_Model):
    within_m: int
    count: int = Field(ge=0)
    inside_percent: float | None


class HiddenCheck(_Model):
    trials: int = Field(ge=0)
    bands: list[HiddenBand]


class IndependentGroup(_Model):
    source: Literal["building", "estimate"]
    within_m: int
    count: int = Field(ge=0)
    inside_count: int = Field(ge=0)
    median_m: int | None


class IndependentCheck(_Model):
    count: int = Field(ge=0)
    groups: list[IndependentGroup]


class Checks(_Model):
    hidden: HiddenCheck
    independent: IndependentCheck


class OfficialUse(_Model):
    matched: int = Field(ge=0)
    withheld: int = Field(ge=0)
    unmatched: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SourceRecord(_Model):
    dataset_id: str
    title: str
    source_org: str
    license: str
    valid_time: str | None
    attribution: list[str]


class AddressSummary(_Model):
    """`GET /api/v1/addresses`의 `result`."""

    schema_version: Literal[1]
    created_at: date
    address_count: int = Field(ge=0)
    places: list[PlaceShare]
    checks: Checks
    official: OfficialUse | None
    sources: list[SourceRecord]
    notes: list[str]


class TableFile(_Model):
    name: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class AddressDocument(AddressSummary):
    """`address.json`: 요약과 표의 이름·SHA-256."""

    files: list[TableFile]

    @model_validator(mode="after")
    def _both_tables(self) -> Self:
        if tuple(file.name for file in self.files) != TABLE_NAMES:
            raise ValueError("표의 목록이 다릅니다")
        return self

    def summary(self) -> AddressSummary:
        return AddressSummary.model_validate(self.model_dump(exclude={"files"}))


# --- 표 ----------------------------------------------------------------------------------------


def _parquet(table: pa.Table) -> bytes:
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    data: bytes = sink.getvalue().to_pybytes()
    return data


def address_table_bytes(addresses: Sequence[Address]) -> bytes:
    rows = [address_values(address) for address in addresses]
    columns = list(zip(*rows, strict=True)) if rows else [()] * len(_ADDRESS_SCHEMA)
    arrays = [
        pa.array(column, type=field.type)
        for column, field in zip(columns, _ADDRESS_SCHEMA, strict=True)
    ]
    return _parquet(pa.Table.from_arrays(arrays, schema=_ADDRESS_SCHEMA))


def lot_table_bytes(related: Sequence[RelatedLot]) -> bytes:
    arrays = [
        pa.array([getattr(lot, field.name) for lot in related], type=field.type)
        for field in _LOT_SCHEMA
    ]
    return _parquet(pa.Table.from_arrays(arrays, schema=_LOT_SCHEMA))


def _table(content: bytes, schema: pa.Schema) -> pa.Table:
    table = pq.read_table(pa.BufferReader(content), use_threads=False)
    if not table.schema.equals(schema, check_metadata=False):
        raise ValueError("표의 열이 다릅니다")
    return table


def _column(values: pa.ChunkedArray, name: str) -> Column:
    array = values.combine_chunks()
    if array.null_count and name not in _NULLABLE:
        raise ValueError(f"{name}에 빈 값이 있습니다")
    if pa.types.is_string(array.type):
        encoded = array.dictionary_encode()
        pool = [*encoded.dictionary.to_pylist(), None]
        # 빈 값은 끝에 붙인 None을 가리킨다.
        codes = encoded.indices.fill_null(len(pool) - 1).to_numpy(zero_copy_only=False)
        return TextColumn(np.array(codes, dtype=np.int32), pool)
    missing = None
    if array.null_count:
        missing = np.array(array.is_null().to_numpy(zero_copy_only=False), dtype=bool)
    # arrow의 버퍼를 가리키지 않게 복사한다.
    return NumberColumn(np.array(array.fill_null(0).to_numpy(zero_copy_only=False)), missing)


def _address_table(content: bytes) -> AddressTable:
    table = _table(content, _ADDRESS_SCHEMA)
    columns = [_column(table.column(name), name) for name in _ADDRESS_SCHEMA.names]
    return AddressTable(columns, table.num_rows)


def _related(content: bytes) -> list[RelatedLot]:
    table = _table(content, _LOT_SCHEMA)
    columns = [column.to_pylist() for column in table.columns]
    return [RelatedLot(*row) for row in zip(*columns, strict=True)]


def read_index(address_content: bytes, lot_content: bytes) -> AddressIndex:
    """두 표의 바이트로 찾기 색인을 만든다. 열이 다르면 ValueError."""
    addresses = _address_table(address_content)
    related = _related(lot_content)
    if not all(0 <= lot.address < len(addresses) for lot in related):
        raise ValueError("관련 지번이 주소 표 밖을 가리킵니다")
    index = AddressIndex(addresses, related)
    pa.default_memory_pool().release_unused()  # 읽는 데만 쓴 버퍼를 운영체제에 돌려준다.
    return index


# --- 서버 --------------------------------------------------------------------------------------

# (표의 SHA-256, 표의 크기와 수정 시각)
type _Key = tuple[tuple[str, ...], tuple[tuple[int, int] | None, ...]]


class AddressStore(ResultStore[AddressDocument]):
    """address.json과 그것이 가리키는 표를 읽기 전용으로 내준다. 바뀌었을 때만 다시 읽는다."""

    def __init__(self, data_dir: Path) -> None:
        super().__init__(data_dir / DIRNAME / DOCUMENT_NAME, AddressDocument, _LABEL)
        self._folder = data_dir / DIRNAME
        self._index_lock = threading.Lock()
        self._index_cache: tuple[_Key, AddressIndex | str] | None = None
        self._index_logged: _Key | None = None

    def index(self) -> AddressIndex | None:
        """찾기 색인. 결과가 없으면 None, 표를 읽을 수 없거나 기록과 다르면 오류."""
        document = self.current()
        if document is None:
            return None
        with self._index_lock:
            key = (tuple(f.sha256 for f in document.files), tuple(map(self._stamp, TABLE_NAMES)))
            if self._index_cache is None or self._index_cache[0] != key:
                self._index_cache = (key, self._load(document))
            found = self._index_cache[1]
            if isinstance(found, str):
                if self._index_logged != key:
                    logger.error("%s 결과를 사용할 수 없습니다: %s", _LABEL, found)
                    self._index_logged = key
                raise ResultUnavailableError(found)
            return found

    def _stamp(self, name: str) -> tuple[int, int] | None:
        try:
            status = (self._folder / name).stat()
        except OSError:
            return None
        return (status.st_size, status.st_mtime_ns)

    def _load(self, document: AddressDocument) -> AddressIndex | str:
        """색인 또는 쓸 수 없는 까닭. 까닭에는 파일의 경로를 넣지 않는다."""
        contents = []
        for entry in document.files:
            try:
                content = (self._folder / entry.name).read_bytes()
            except OSError as error:
                reason = error.strerror or type(error).__name__
                return f"{entry.name}을 읽을 수 없습니다: {reason}"
            if hashlib.sha256(content).hexdigest() != entry.sha256:
                return f"{entry.name}이 {DOCUMENT_NAME}의 기록과 다릅니다."
            contents.append(content)
        try:
            return read_index(contents[0], contents[1])
        except (pa.ArrowException, ValueError, TypeError) as error:
            return f"주소 표의 형식이 올바르지 않습니다({type(error).__name__})"
