"""공개 COG 타일에서 필요한 범위만 읽어 하나로 이어 붙인다(표고·토지피복).

타일 전체를 받지 않고 GDAL의 `/vsicurl/` 범위 읽기를 쓴다. 결과는 **타일이 가진 화소 격자**에
맞춰 요청 범위를 바깥으로 넓힌 것이며, 원본 값을 다시 표본화하지 않고 정수 화소 오프셋으로 옮긴다.
타일 격자가 서로 다르면 추측해 맞추지 않고 실패한다. 어느 타일도 덮지 않은 화소는 `covered`가
False이고 `fill` 값을 그대로 둔다. 타일이 겹치는 화소는 뒤 타일의 값이 덮어쓴다. `keep_first`면
앞 타일의 값을 남기고 값이 다른 화소를 센다.
"""

import logging
import math
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import urlsplit

import numpy as np
import rasterio
import rasterio.env
import rasterio.errors
from numpy.typing import NDArray
from rasterio._err import CPLE_BaseError  # 일부 GDAL 오류는 RasterioError가 아니다
from rasterio.transform import Affine
from rasterio.windows import Window

from chigis.ingest.errors import FetchError, IngestError, InvalidDownloadError, SourceRefusedError
from chigis.ingest.http import USER_AGENT

GDAL_OPTIONS: Final = {
    # 같은 폴더의 다른 파일(.aux.xml 등)을 찾으러 가지 않는다.
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_USERAGENT": USER_AGENT,
    "GDAL_HTTP_TIMEOUT": "60",
    "GDAL_HTTP_MAX_RETRY": "2",
    "GDAL_HTTP_RETRY_DELAY": "5",
    # GDAL의 기본값은 429도 다시 시도한다. 서버가 거부하면 바로 멈추도록 5xx만 다시 시도한다.
    "GDAL_HTTP_RETRY_CODES": "500,502,503,504",
}
# 타일 모서리의 실수 오차. 이보다 크게 어긋나면 다른 격자로 본다.
GRID_TOLERANCE_PX: Final = 0.01
_REMOTE: Final = ("https://", "http://")
_REFUSAL: Final = re.compile(r"(?:response|error) code(?: on \S+)?\s*:?\s*(403|429)\b")

Bounds = tuple[float, float, float, float]
"""(west, south, east, north), 도."""


@dataclass(frozen=True, eq=False)
class Mosaic:
    data: NDArray[Any]
    transform: Affine
    covered: NDArray[np.bool_]
    tiles: tuple[str, ...]
    """결과에 값을 보탠 타일 주소(요청한 순서)."""
    conflicts: int = 0
    """`keep_first`로 읽었을 때, 앞 타일과 값이 달라 버린 뒤 타일의 화소 수."""

    @property
    def bounds(self) -> Bounds:
        height, width = self.data.shape
        west, north = self.transform.c, self.transform.f
        return (
            west,
            north + height * self.transform.e,
            west + width * self.transform.a,
            north,
        )


def gdal_path(source: str) -> str:
    return f"/vsicurl/{source}" if source.startswith(_REMOTE) else source


def current_option(name: str) -> str | None:
    """지금 적용 중인 GDAL 설정 값."""
    value = rasterio.env.getenv().get(name)
    return None if value is None else str(value)


@contextmanager
def gdal_messages() -> Iterator[list[str]]:
    """GDAL이 예외 없이 로그로만 알리는 HTTP 상태를 놓치지 않으려고 모은다."""
    messages: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            messages.append(record.getMessage())

    logger = logging.getLogger("rasterio")
    handler = Collect()
    logger.addHandler(handler)
    try:
        yield messages
    finally:
        logger.removeHandler(handler)


def _causes(exc: BaseException) -> list[str]:
    texts: list[str] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen and len(seen) < 10:
        seen.add(id(current))
        texts.append(str(current))
        current = current.__cause__ or current.__context__
    return texts


def read_failure(exc: BaseException, messages: list[str], source: str, label: str) -> IngestError:
    for text in [*_causes(exc), *messages]:
        if (found := _REFUSAL.search(text)) is not None:
            host = urlsplit(source).hostname or source
            return SourceRefusedError(host, f"HTTP {found.group(1)}", label=label)
    return FetchError(f"{label}에서 자료를 읽지 못했습니다({type(exc).__name__}: {exc}).")


@dataclass(frozen=True)
class _Grid:
    """첫 타일의 화소 격자. 왼쪽 위 (west, north)에서 오른쪽·아래로 번호를 센다."""

    west: float
    north: float
    step_x: float
    step_y: float
    col0: int
    col1: int
    row0: int
    row1: int

    @classmethod
    def covering(cls, transform: Affine, bounds: Bounds) -> "_Grid":
        west, north, step_x, step_y = transform.c, transform.f, transform.a, -transform.e
        lon0, lat0, lon1, lat1 = bounds
        slack = 1e-6  # 화소 경계에 정확히 놓인 값이 실수 오차로 한 화소 더 넓어지지 않게 한다.
        return cls(
            west,
            north,
            step_x,
            step_y,
            col0=math.floor((lon0 - west) / step_x + slack),
            col1=math.ceil((lon1 - west) / step_x - slack),
            row0=math.floor((north - lat1) / step_y + slack),
            row1=math.ceil((north - lat0) / step_y - slack),
        )

    @property
    def shape(self) -> tuple[int, int]:
        return self.row1 - self.row0, self.col1 - self.col0

    @property
    def transform(self) -> Affine:
        return Affine(
            self.step_x,
            0.0,
            self.west + self.col0 * self.step_x,
            0.0,
            -self.step_y,
            self.north - self.row0 * self.step_y,
        )

    def offsets(self, transform: Affine, label: str, source: str) -> tuple[int, int]:
        """타일 왼쪽 위 화소의 (열, 행) 번호. 격자에서 어긋나면 InvalidDownloadError."""
        col = (transform.c - self.west) / self.step_x
        row = (self.north - transform.f) / self.step_y
        if max(abs(col - round(col)), abs(row - round(row))) > GRID_TOLERANCE_PX:
            raise InvalidDownloadError(
                f"{label} 타일의 화소 격자가 맞지 않습니다(열 {col:.3f}, 행 {row:.3f}): {source}"
            )
        return round(col), round(row)


def _check_tile(dataset: Any, source: str, label: str, step: float, dtype: str) -> None:
    if dataset.crs is None or dataset.crs.to_epsg() != 4326:
        raise InvalidDownloadError(f"{label} 타일의 좌표계가 EPSG:4326이 아닙니다: {source}")
    if dataset.count != 1:
        raise InvalidDownloadError(f"{label} 타일의 밴드가 {dataset.count}개입니다: {source}")
    if dataset.dtypes[0] != dtype:
        raise InvalidDownloadError(
            f"{label} 타일의 값 형식이 {dataset.dtypes[0]}입니다({dtype}이어야 합니다): {source}"
        )
    transform = dataset.transform
    if transform.b != 0 or transform.d != 0 or transform.a <= 0 or transform.e >= 0:
        raise InvalidDownloadError(f"{label} 타일이 북쪽이 위인 격자가 아닙니다: {source}")
    if not (
        math.isclose(transform.a, step, rel_tol=1e-6)
        and math.isclose(-transform.e, step, rel_tol=1e-6)
    ):
        raise InvalidDownloadError(
            f"{label} 타일의 해상도가 기대({step:.9f}°)와 다릅니다({transform.a:.9f}°): {source}"
        )


def _copy_tile(
    dataset: Any,
    grid: _Grid,
    source: str,
    label: str,
    out: NDArray[Any],
    covered: NDArray[np.bool_],
    *,
    keep_first: bool,
) -> int | None:
    """타일 가운데 결과 범위와 겹치는 부분만 읽어 옮긴다. 겹치지 않으면 None.

    `keep_first`면 앞 타일이 채운 화소는 그대로 두고, 그 화소에서 값이 다른 수를 돌려준다.
    그렇지 않으면 뒤 타일의 값으로 덮어쓰고 0을 돌려준다.
    """
    col, row = grid.offsets(dataset.transform, label, source)
    left, right = max(grid.col0, col), min(grid.col1, col + dataset.width)
    top, bottom = max(grid.row0, row), min(grid.row1, row + dataset.height)
    if left >= right or top >= bottom:
        return None
    block = dataset.read(1, window=Window(left - col, top - row, right - left, bottom - top))
    nodata = dataset.nodata
    if nodata is not None and np.issubdtype(block.dtype, np.floating):
        block = np.where(block == nodata, np.nan, block)
    target = (
        slice(top - grid.row0, bottom - grid.row0),
        slice(left - grid.col0, right - grid.col0),
    )
    conflicts = 0
    if keep_first:
        filled = covered[target]
        current = out[target]
        differing = filled & (block != current)
        if np.issubdtype(block.dtype, np.floating):
            differing &= ~(np.isnan(block) & np.isnan(current))
        conflicts = int(differing.sum())
        block = np.where(filled, current, block)
    out[target] = block
    covered[target] = True
    return conflicts


def read_mosaic(
    sources: Sequence[str],
    bounds: Bounds,
    *,
    step: float,
    dtype: str,
    fill: float,
    label: str,
    keep_first: bool = False,
) -> Mosaic:
    """`sources`(주소 또는 파일)에서 `bounds`를 덮는 범위를 읽는다.

    `step`은 기대하는 화소 크기(도)이고 `dtype`은 기대하는 값 형식이다. 거부당하면(403·429)
    `SourceRefusedError`, 읽지 못하면 `FetchError`, 형식이 다르면 `InvalidDownloadError`다.
    """
    if not sources:
        raise ValueError("타일 주소가 없습니다.")
    grid: _Grid | None = None
    used: list[str] = []
    conflicts = 0
    out = np.empty((0, 0), dtype=dtype)
    covered = np.zeros((0, 0), dtype=np.bool_)
    with gdal_messages() as messages, rasterio.Env(**GDAL_OPTIONS):
        for source in sources:
            try:
                with rasterio.open(gdal_path(source)) as dataset:
                    _check_tile(dataset, source, label, step, dtype)
                    if grid is None:
                        grid = _Grid.covering(dataset.transform, bounds)
                        out = np.full(grid.shape, fill, dtype=dtype)
                        covered = np.zeros(grid.shape, dtype=np.bool_)
                    differing = _copy_tile(
                        dataset, grid, source, label, out, covered, keep_first=keep_first
                    )
                    if differing is not None:
                        used.append(source)
                        conflicts += differing
            except (rasterio.errors.RasterioError, CPLE_BaseError, OSError) as exc:
                raise read_failure(exc, messages, source, label) from exc
    if grid is None:  # sources가 비어 있지 않고 오류는 위에서 올라가므로 여기 오지 않는다.
        raise ValueError("타일을 읽지 못했습니다.")
    return Mosaic(out, grid.transform, covered, tuple(used), conflicts)
