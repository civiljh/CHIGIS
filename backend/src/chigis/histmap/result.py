"""만든 결과 `data/histmap/history.json`의 형식과, 서버가 쓰는 읽기.

history.json은 타일 파일의 크기와 SHA-256을 적는다. 다르면 타일을 내주지 않는다. history.json이
없으면 아직 만들지 않은 것이다.
"""

import hashlib
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

HISTORY_DIRNAME: Final = "histmap"
TILES_NAME: Final = "history.pmtiles"
DOCUMENT_NAME: Final = "history.json"

logger = logging.getLogger(__name__)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TileFile(_Strict):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0)
    count: int = Field(gt=0)
    min_zoom: int = Field(ge=0)
    max_zoom: int = Field(ge=0)
    tile_size: int = Field(gt=0)
    bounds: tuple[float, float, float, float]
    """(west, south, east, north), EPSG:4326."""


class SheetInfo(_Strict):
    id: str
    name: str
    name_ko: str
    surveyed: int
    revised: int
    source_url: str


class PositionCheck(_Strict):
    points: int = Field(gt=0)
    median_m: int = Field(ge=0)
    max_m: int = Field(ge=0)


class HistoryDocument(_Strict):
    schema_version: Literal[1]
    title: str
    tiles: TileFile
    sheets: tuple[SheetInfo, ...]
    position_check: PositionCheck
    land_covered_percent: float = Field(ge=0, le=100)
    attribution: tuple[str, ...]
    license: str
    retrieved_at: datetime
    notes: tuple[str, ...]


@dataclass(frozen=True)
class HistoryMap:
    document: HistoryDocument
    content: bytes
    """타일 파일 내용. 해시를 확인한 바이트다."""

    @property
    def version(self) -> str:
        """주소의 `?v=`."""
        return self.document.tiles.sha256[:12]


class HistoryUnavailableError(Exception):
    """만든 결과가 있지만 그대로 쓸 수 없다. 원인은 저장소가 로그에 남긴다."""


@dataclass(frozen=True)
class _Cached:
    key: tuple[bytes, tuple[int, int] | None]
    loaded: HistoryMap | None
    problem: str | None


class HistoryStore:
    """`data_dir/histmap`의 결과를 읽기 전용으로 내준다. 파일이 바뀌면 다시 읽는다."""

    def __init__(self, data_dir: Path) -> None:
        self._folder = data_dir / HISTORY_DIRNAME
        self._lock = threading.Lock()
        self._cached: _Cached | None = None

    def current(self) -> HistoryMap | None:
        """만든 지도. 아직 만들지 않았으면 None, 쓸 수 없으면 `HistoryUnavailableError`."""
        try:
            text = (self._folder / DOCUMENT_NAME).read_bytes()
        except FileNotFoundError:
            return None
        except OSError as error:
            logger.error("%s을 읽지 못했습니다: %s", DOCUMENT_NAME, error)
            raise HistoryUnavailableError(str(error)) from error
        with self._lock:
            key = (text, self._tiles_stamp())
            cached = self._cached
            if cached is None or cached.key != key:
                cached = self._read(key)
                self._cached = cached
        if cached.problem is not None:
            raise HistoryUnavailableError(cached.problem)
        return cached.loaded

    def _tiles_stamp(self) -> tuple[int, int] | None:
        try:
            status = (self._folder / TILES_NAME).stat()
        except OSError:
            return None
        return status.st_size, status.st_mtime_ns

    def _read(self, key: tuple[bytes, tuple[int, int] | None]) -> _Cached:
        try:
            return _Cached(key, self._load(key[0]), None)
        except HistoryUnavailableError as error:
            logger.error("과거 지도를 사용할 수 없습니다: %s", error)
            return _Cached(key, None, str(error))

    def _load(self, text: bytes) -> HistoryMap:
        try:
            document = HistoryDocument.model_validate_json(text)
        except ValidationError as error:
            fields = sorted({".".join(map(str, e["loc"])) or "(전체)" for e in error.errors()})
            raise HistoryUnavailableError(
                f"{DOCUMENT_NAME}의 형식이 올바르지 않습니다(항목: {', '.join(fields[:5])})"
            ) from error
        try:
            content = (self._folder / TILES_NAME).read_bytes()
        except OSError as error:
            raise HistoryUnavailableError(f"{TILES_NAME}을 읽을 수 없습니다: {error}") from error
        expected = document.tiles
        if (
            len(content) != expected.size_bytes
            or hashlib.sha256(content).hexdigest() != expected.sha256
        ):
            raise HistoryUnavailableError(f"{TILES_NAME}이 {DOCUMENT_NAME}의 기록과 다릅니다.")
        return HistoryMap(document, content)
