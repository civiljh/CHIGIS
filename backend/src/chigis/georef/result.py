"""`data/georef/georef.json`의 형식과, 서버가 쓰는 읽기(시험판 타일 포함).

georef.json은 타일 파일의 크기와 SHA-256을 적는다. 다르면 타일을 내주지 않는다. 같은 입력이면
바이트까지 같아야 하므로 만든 시각은 넣지 않는다. 좌표는 [경도, 위도] 소수 7자리, m는 소수 1자리,
화소는 소수 1자리다.
"""

import hashlib
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chigis.georef.evaluate import Stats
from chigis.georef.match import Reason
from chigis.georef.transforms import TransformId
from chigis.histmap.result import TileFile
from chigis.results import ResultStore, ResultUnavailableError

DIRNAME: Final = "georef"
DOCUMENT_NAME: Final = "georef.json"
TILES_NAME: Final = "georef.pmtiles"
_LABEL: Final = "자동 위치 맞춤"

logger = logging.getLogger(__name__)

LonLat = tuple[float, float]
"""[경도, 위도]."""
Offset = tuple[float, float]
"""[동, 북] (m)."""
Outline = tuple[LonLat, LonLat, LonLat, LonLat]
"""네 모서리: 서북, 동북, 동남, 서남."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


def meters(value: float) -> float:
    """m를 소수 1자리로. -0.0은 0.0으로 적는다."""
    return round(float(value), 1) + 0.0


class GeorefSettingsOut(_Model):
    """화면의 설명에 쓰는 숫자."""

    window_m: float
    step_m: float
    search_m: float
    min_contrast: float
    min_ratio: float
    block_px: int
    exclusion_px: int


class GeorefSheet(_Model):
    id: str
    name: str
    name_ko: str
    windows: int = Field(ge=0)
    used: int = Field(ge=0)
    outline: Outline
    """도곽 네 모서리(지금 방식)."""


class GeorefPoint(_Model):
    id: str
    sheet: str
    pixel: tuple[float, float]
    old: LonLat
    """지금 방식으로 놓인 자리."""
    target: LonLat
    """맞춰 찾은 자리."""
    contrast: float
    used: bool
    reason: Reason | None
    residual: Offset | None
    """시험판의 교차검증에서 놓인 자리 − target."""


class GeorefStats(_Model):
    points: int = Field(gt=0)
    median_m: float = Field(ge=0)
    p90_m: float = Field(ge=0)
    rmse_m: float = Field(ge=0)


def stats_out(stats: Stats | None) -> GeorefStats | None:
    if stats is None:
        return None
    return GeorefStats(
        points=stats.points,
        median_m=meters(stats.median_m),
        p90_m=meters(stats.p90_m),
        rmse_m=meters(stats.rmse_m),
    )


class GeorefTransform(_Model):
    id: TransformId
    name: str
    overall: GeorefStats | None
    sheets: dict[str, GeorefStats | None]


class GeorefTrial(_Model):
    transform: TransformId
    name: str


class GeorefErrors(_Model):
    median_m: float = Field(ge=0)
    p90_m: float = Field(ge=0)
    mean_m: float = Field(ge=0)


class GeorefChange(_Model):
    """(시험판 오차 − 지금 오차)의 평균과 90% 범위."""

    mean_m: float
    low_m: float
    high_m: float


class GeorefCompared(_Model):
    points: int = Field(gt=0)
    blocks: int = Field(gt=0)
    now: GeorefErrors
    trial: GeorefErrors
    change: GeorefChange


class GeorefVerification(_Model):
    clear: GeorefCompared
    all: GeorefCompared
    better: bool
    statement: str
    note: str | None


class GeorefSummit(_Model):
    sheet: str
    printed_m: float
    old: LonLat
    target: LonLat
    clear: bool
    now_m: float = Field(ge=0)
    trial_m: float = Field(ge=0)


class GeorefCell(_Model):
    corners: Outline
    now_m: int | None
    trial_m: int | None


class GeorefErrorMap(_Model):
    cell_m: int
    unknown_beyond_m: int
    cells: tuple[GeorefCell, ...]


class GeorefDocument(_Model):
    schema_version: Literal[1]
    title: str
    settings: GeorefSettingsOut
    sheets: tuple[GeorefSheet, ...]
    points: tuple[GeorefPoint, ...]
    transforms: tuple[GeorefTransform, ...]
    trial: GeorefTrial
    verification: GeorefVerification
    summits: tuple[GeorefSummit, ...]
    error_map: GeorefErrorMap
    tiles: TileFile
    notes: tuple[str, ...]
    attribution: tuple[str, ...]
    license: str

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        for label, ids in (
            ("도엽", [sheet.id for sheet in self.sheets]),
            ("기준점", [point.id for point in self.points]),
            ("변환", [transform.id for transform in self.transforms]),
        ):
            if len(set(ids)) != len(ids):
                raise ValueError(f"{label} ID가 겹칩니다.")
        sheets = {sheet.id for sheet in self.sheets}
        for point in self.points:
            if point.used != (point.reason is None):
                raise ValueError("쓰는 기준점에는 버린 까닭이 없고, 버린 점에는 있어야 합니다.")
            if point.sheet not in sheets:
                raise ValueError("기준점의 도엽이 도엽 목록에 없습니다.")
        names = {transform.id for transform in self.transforms}
        if self.trial.transform == "corners" or self.trial.transform not in names:
            raise ValueError("시험판은 변환 목록에 있는 맞춘 변환이어야 합니다.")
        if not all(map(_finite, self.tiles.bounds)):
            raise ValueError("타일의 범위가 숫자가 아닙니다.")
        return self


def _finite(value: float) -> bool:
    return value - value == 0


@dataclass(frozen=True)
class GeorefTiles:
    content: bytes
    """타일 파일 내용. 크기와 SHA-256을 확인한 바이트다."""
    sha256: str

    @property
    def version(self) -> str:
        """주소의 `?v=`."""
        return self.sha256[:12]


# (georef.json의 SHA-256, 크기, 파일의 크기와 수정 시각)
type _Key = tuple[str, int, tuple[int, int] | None]


class GeorefStore(ResultStore[GeorefDocument]):
    """georef.json과, 그것이 가리키는 타일을 읽기 전용으로 내준다. 바뀌었을 때만 다시 읽는다."""

    def __init__(self, data_dir: Path) -> None:
        super().__init__(data_dir / DIRNAME / DOCUMENT_NAME, GeorefDocument, _LABEL)
        self._tiles_path = data_dir / DIRNAME / TILES_NAME
        self._tiles_lock = threading.Lock()
        self._tiles_cache: tuple[_Key, GeorefTiles | str] | None = None
        self._tiles_logged: _Key | None = None

    def tiles(self) -> GeorefTiles | None:
        """타일. 결과가 없으면 None, 읽을 수 없거나 기록과 다르면 `ResultUnavailableError`."""
        document = self.current()
        if document is None:
            return None
        expected = document.tiles
        with self._tiles_lock:
            try:
                status = self._tiles_path.stat()
                stamp: tuple[int, int] | None = (status.st_size, status.st_mtime_ns)
            except OSError:
                stamp = None
            key = (expected.sha256, expected.size_bytes, stamp)
            if self._tiles_cache is None or self._tiles_cache[0] != key:
                self._tiles_cache = (key, self._read_tiles(expected))
            found = self._tiles_cache[1]
            if isinstance(found, str):
                if self._tiles_logged != key:
                    logger.error("%s 결과를 사용할 수 없습니다: %s", _LABEL, found)
                    self._tiles_logged = key
                raise ResultUnavailableError(found)
            return found

    def _read_tiles(self, expected: TileFile) -> GeorefTiles | str:
        """타일 또는 쓸 수 없는 까닭. 까닭에는 파일의 경로를 넣지 않는다."""
        try:
            content = self._tiles_path.read_bytes()
        except OSError as error:
            reason = error.strerror or type(error).__name__
            return f"{TILES_NAME}을 읽을 수 없습니다: {reason}"
        if (
            len(content) != expected.size_bytes
            or hashlib.sha256(content).hexdigest() != expected.sha256
        ):
            return f"{TILES_NAME}이 {DOCUMENT_NAME}의 기록과 다릅니다."
        return GeorefTiles(content, expected.sha256)
