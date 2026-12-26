"""`data/oldmap/oldmap.json`의 형식(docs/API.md 10장)과, 서버가 쓰는 읽기(타일 두 개 포함).

oldmap.json은 타일 파일의 크기와 SHA-256을 적는다. 다르면 타일을 내주지 않는다. 비율은
[값, 아래 끝, 위 끝](0–100, 소수 1자리, 90% 범위)이며 라벨을 AI가 읽었으므로 정확도가 아니다.
"""

import hashlib
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chigis.oldmap.codes import CLASSES, COVERS, KINDS, ClassId, CoverId, SymbolId
from chigis.results import ResultStore, ResultUnavailableError

DIRNAME: Final = "oldmap"
DOCUMENT_NAME: Final = "oldmap.json"
LAND_TILES_NAME: Final = "oldmap.pmtiles"
SYMBOL_TILES_NAME: Final = "oldmap-symbols.pmtiles"
LAND_LAYER: Final = "land"
SYMBOL_LAYER: Final = "symbols"
TileName = Literal["oldmap.pmtiles", "oldmap-symbols.pmtiles"]
_LABEL: Final = "옛 지도 읽기"

logger = logging.getLogger(__name__)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


Count = Annotated[int, Field(ge=0)]
Percent = Annotated[float, Field(ge=0, le=100)]
Share = tuple[Percent, Percent, Percent]
"""[값, 90% 범위의 아래 끝, 위 끝]."""
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class OldmapClass(_Model):
    id: ClassId
    name: str
    legend: str
    cells: Count
    """지도에 보인 칸."""
    few_tests: bool


class OldmapSymbol(_Model):
    id: SymbolId
    name: str
    count: Count
    """도곽 안, 시 경계 안에서 찾은 수."""
    shown: bool
    labels: Count
    found: Count
    matched: Count
    precision: Share | None
    recall: Share | None


class OldmapAgreement(_Model):
    cells: Count
    matched: Count
    share: Share
    kappa: float


class OldmapLevel(_Model):
    level: Literal[1, 2, 3]
    name: str
    cells: Count
    matched: Count


class OldmapTest(_Model):
    sure: OldmapAgreement
    known: OldmapAgreement
    terrain_only: Share
    most_common: Share
    unread: Count
    matrix: tuple[tuple[Count, ...], ...]
    """줄 = 라벨, 칸 = 지도, 차례는 `classes`."""
    levels: tuple[OldmapLevel, ...]


class OldmapOld(_Model):
    class_: ClassId = Field(alias="class")
    cells: Count
    share: Share


class OldmapTo(_Model):
    cover: CoverId
    cells: Count
    share: Share | None


class OldmapNow(_Model):
    class_: ClassId = Field(alias="class")
    cells: Count
    to: tuple[OldmapTo, ...]


class OldmapSample(_Model):
    cells: Count
    read: Count
    ambiguous: Count
    old: tuple[OldmapOld, ...]
    now: tuple[OldmapNow, ...]


class OldmapCover(_Model):
    id: CoverId
    name: str


class OldmapChange(_Model):
    id: Literal[0, 1, 2, 3, 4]
    name: str
    cells: Count


class OldmapTiles(_Model):
    sha256: Sha256
    size_bytes: int = Field(gt=0)
    count: int = Field(gt=0)
    """타일 수."""
    min_zoom: Count
    max_zoom: Count
    layer: str
    bounds: tuple[float, float, float, float]
    """(west, south, east, north), EPSG:4326."""


class OldmapLabelSource(_Model):
    reader: Literal["ai"]
    expert_review: Literal[False]
    train_cells: Count
    test_cells: Count
    test_windows: Count
    random_cells: Count


class OldmapModel(_Model):
    name: str
    parameters: int = Field(gt=0)
    weights_sha256: Sha256
    classifier_sha256: Sha256


class OldmapDocument(_Model):
    schema_version: Literal[1]
    created_at: datetime
    title: str
    cell_m: int = Field(gt=0)
    levels: tuple[float, float]
    classes: tuple[OldmapClass, ...]
    symbols: tuple[OldmapSymbol, ...]
    test: OldmapTest
    sample: OldmapSample
    covers: tuple[OldmapCover, ...]
    changes: tuple[OldmapChange, ...]
    land_tiles: OldmapTiles
    symbol_tiles: OldmapTiles
    labels: OldmapLabelSource
    model: OldmapModel
    notes: tuple[str, ...]
    attribution: tuple[str, ...]
    license: str

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        # 타일의 속성은 목록의 번호다. 차례가 다르면 화면이 다른 이름을 붙인다.
        for label, found, wanted in (
            ("classes", tuple(c.id for c in self.classes), CLASSES),
            ("symbols", tuple(s.id for s in self.symbols), KINDS),
            ("covers", tuple(c.id for c in self.covers), COVERS),
            ("sample.old", tuple(o.class_ for o in self.sample.old), CLASSES),
            ("sample.now", tuple(n.class_ for n in self.sample.now), CLASSES),
        ):
            if found != wanted:
                raise ValueError(f"{label}의 차례가 정한 것과 다릅니다.")
        if tuple(c.id for c in self.changes) != (0, 1, 2, 3, 4):
            raise ValueError("changes의 차례가 정한 것과 다릅니다.")
        if tuple(level.level for level in self.test.levels) != (1, 2, 3):
            raise ValueError("test.levels는 단계 1–3이어야 합니다.")
        size = len(CLASSES)
        if len(self.test.matrix) != size or any(len(row) != size for row in self.test.matrix):
            raise ValueError("test.matrix는 6×6이어야 합니다.")
        return self


@dataclass(frozen=True)
class OldmapTileFile:
    content: bytes
    """타일 파일 내용. 크기와 SHA-256을 확인한 바이트다."""
    sha256: str

    @property
    def version(self) -> str:
        """주소의 `?v=`."""
        return self.sha256[:12]


# (oldmap.json의 SHA-256, 크기, 파일의 크기와 수정 시각)
type _Key = tuple[str, int, tuple[int, int] | None]


class OldmapStore(ResultStore[OldmapDocument]):
    """oldmap.json과, 그것이 가리키는 타일 둘을 읽기 전용으로 내준다. 바뀌었을 때만 다시 읽는다."""

    def __init__(self, data_dir: Path) -> None:
        super().__init__(data_dir / DIRNAME / DOCUMENT_NAME, OldmapDocument, _LABEL)
        self._folder = data_dir / DIRNAME
        self._tiles_lock = threading.Lock()
        self._tiles_cache: dict[TileName, tuple[_Key, OldmapTileFile | str]] = {}
        self._tiles_logged: dict[TileName, _Key] = {}

    def tiles(self, name: TileName) -> OldmapTileFile | None:
        """타일. 결과가 없으면 None, 읽을 수 없거나 기록과 다르면 `ResultUnavailableError`."""
        document = self.current()
        if document is None:
            return None
        expected = document.land_tiles if name == LAND_TILES_NAME else document.symbol_tiles
        with self._tiles_lock:
            try:
                status = (self._folder / name).stat()
                stamp: tuple[int, int] | None = (status.st_size, status.st_mtime_ns)
            except OSError:
                stamp = None
            key = (expected.sha256, expected.size_bytes, stamp)
            cached = self._tiles_cache.get(name)
            if cached is None or cached[0] != key:
                cached = (key, self._read_tiles(name, expected))
                self._tiles_cache[name] = cached
            found = cached[1]
            if isinstance(found, str):
                if self._tiles_logged.get(name) != key:
                    logger.error("%s 결과를 사용할 수 없습니다: %s", _LABEL, found)
                    self._tiles_logged[name] = key
                raise ResultUnavailableError(found)
            return found

    def _read_tiles(self, name: TileName, expected: OldmapTiles) -> OldmapTileFile | str:
        """타일 또는 쓸 수 없는 까닭. 까닭에는 파일의 경로를 넣지 않는다."""
        try:
            content = (self._folder / name).read_bytes()
        except OSError as error:
            reason = error.strerror or type(error).__name__
            return f"{name}을 읽을 수 없습니다: {reason}"
        if (
            len(content) != expected.size_bytes
            or hashlib.sha256(content).hexdigest() != expected.sha256
        ):
            return f"{name}이 {DOCUMENT_NAME}의 기록과 다릅니다."
        return OldmapTileFile(content, expected.sha256)
