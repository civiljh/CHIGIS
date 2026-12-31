"""타일 하나를 함께 갖는 후속 기능의 결과(연도별 변화, 3D 지형). 문서를 읽는 방식은
`chigis.results`와 같다.

결과 문서는 타일 파일의 크기와 SHA-256을 적는다. 파일이 없거나 다르면 타일을 내주지 않는다.
서버의 파일 경로는 응답에도 로그에도 남기지 않는다.
"""

import hashlib
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from chigis.errors import AppError
from chigis.results import ResultStore, ResultUnavailableError

logger = logging.getLogger(__name__)


class ResultTiles(BaseModel):
    """결과 문서의 `tiles`: 타일 파일의 크기와 SHA-256."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TiledDocument(BaseModel):
    """타일을 가리키는 결과 문서의 공통 항목. 기능마다 자기 항목을 더해 쓴다."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal[1]
    created_at: AwareDatetime
    tiles: ResultTiles


@dataclass(frozen=True)
class TileBytes:
    content: bytes
    """타일 파일 내용. 크기와 SHA-256을 확인한 바이트다."""
    sha256: str

    @property
    def version(self) -> str:
        """주소의 `?v=`."""
        return self.sha256[:12]


# (문서에 적힌 SHA-256과 크기, 파일의 크기와 수정 시각)
type _Key = tuple[str, int, tuple[int, int] | None]


class TiledResultStore[T: TiledDocument](ResultStore[T]):
    """결과 문서와, 문서가 가리키는 타일을 읽기 전용으로 내준다. 바뀌었을 때만 다시 읽는다."""

    def __init__(self, document_path: Path, tiles_path: Path, model: type[T], label: str) -> None:
        super().__init__(document_path, model, label)
        self._tiles_path = tiles_path
        self._tiles_lock = threading.Lock()
        self._tiles_cache: tuple[_Key, TileBytes | str] | None = None
        self._tiles_logged: tuple[_Key, str] | None = None

    def tiles(self) -> TileBytes | None:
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
            cached = self._tiles_cache
            if cached is None or cached[0] != key:
                try:
                    cached = (key, self._check(self._tiles_path.read_bytes(), expected))
                except OSError as error:
                    # 권한처럼 크기와 수정 시각이 그대로인 채 풀리는 원인이 있어 기억하지 않는다.
                    self._tiles_cache = None
                    reason = error.strerror or type(error).__name__
                    problem = f"{self._tiles_path.name}을 읽을 수 없습니다: {reason}"
                    self._report_tiles(key, problem)
                    # str(error)에는 서버의 파일 경로가 있으므로 원인을 잇지 않는다.
                    raise ResultUnavailableError(problem) from None
                self._tiles_cache = cached
            found = cached[1]
            if isinstance(found, str):
                self._report_tiles(key, found)
                raise ResultUnavailableError(found)
            self._tiles_logged = None
            return found

    def _check(self, content: bytes, expected: ResultTiles) -> TileBytes | str:
        """타일, 또는 문서의 기록과 다르다는 까닭."""
        if (
            len(content) != expected.size_bytes
            or hashlib.sha256(content).hexdigest() != expected.sha256
        ):
            return f"{self._tiles_path.name}이 {self._path.name}의 기록과 다릅니다."
        return TileBytes(content, expected.sha256)

    def _report_tiles(self, key: _Key, problem: str) -> None:
        """같은 파일의 같은 원인은 한 번만 적는다."""
        if self._tiles_logged != (key, problem):
            logger.error("%s 결과를 사용할 수 없습니다: %s", self._label, problem)
            self._tiles_logged = (key, problem)


def read_tiles[T: TiledDocument](
    store: TiledResultStore[T], unavailable_message: str
) -> TileBytes | None:
    """라우터용. 쓸 수 없는 결과나 타일은 503 `data_not_ready`로 바꾼다. 결과가 없으면 None."""
    try:
        return store.tiles()
    except ResultUnavailableError:
        # 원인은 저장소가 로그에 남긴다.
        raise AppError("data_not_ready", unavailable_message, 503) from None
