"""분석 격자의 칸 가운데가 어느 도엽의 어느 화소인지, 찾은 기호가 땅의 어디인지.

자리는 자동 위치 맞춤 시험판(`data/georef/georef.json`, ADR-0009)의 변환으로 정한다. 칸은
`georef/tiles.py`와 같은 방법(지금 방식의 화소를 옮기고 도곽 안으로 당김)을, 기호는 화소 → 땅의
맞춘 변환을 바로 쓴다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from pydantic import ValidationError

from chigis.georef.corners import ground_of_lonlat
from chigis.georef.result import DIRNAME, DOCUMENT_NAME, GeorefDocument
from chigis.georef.tiles import ShiftGrid, mover, shift_grid
from chigis.georef.transforms import FitError, InverseError, Mapping, fit
from chigis.histmap.georef import locate, wgs84_to_tokyo
from chigis.histmap.sheets import Sheet
from chigis.oldmap.errors import OldmapError

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

_HINT = "backend 폴더에서 `uv run python -m chigis.georef`를 먼저 실행하세요."


@dataclass(frozen=True, eq=False)
class Trial:
    """도엽마다의 시험판 변환."""

    grids: tuple[ShiftGrid, ...]
    """지금 방식의 화소를 옮기는 양."""
    mappings: tuple[Mapping, ...]
    """화소 → EPSG:5179."""


def _read_georef(data_dir: Path) -> GeorefDocument:
    try:
        content = (data_dir / DIRNAME / DOCUMENT_NAME).read_bytes()
    except FileNotFoundError:
        raise OldmapError(f"자동 위치 맞춤 결과가 없습니다. {_HINT}") from None
    except OSError as error:
        reason = error.strerror or type(error).__name__
        raise OldmapError(f"자동 위치 맞춤 결과를 읽을 수 없습니다: {reason}") from None
    try:
        return GeorefDocument.model_validate_json(content)
    except ValidationError as error:
        raise OldmapError(f"자동 위치 맞춤 결과의 형식이 올바르지 않습니다. {_HINT}") from error


def load_trial(data_dir: Path, sheets: Sequence[Sheet]) -> Trial:
    document = _read_georef(data_dir)
    grids, mappings = [], []
    for sheet in sheets:
        used = [p for p in document.points if p.sheet == sheet.sheet_id and p.used]
        if not used:
            raise OldmapError(
                f"자동 위치 맞춤 결과에 {sheet.name_ko} 도엽의 기준점이 없습니다. {_HINT}"
            )
        pixels = np.array([p.pixel for p in used], dtype=np.float64)
        target = ground_of_lonlat(np.array([p.target for p in used], dtype=np.float64))
        try:
            mapping = fit(document.trial.transform, pixels, target)
            grids.append(shift_grid(sheet, mapping))
        except (FitError, InverseError) as error:
            raise OldmapError(
                f"{sheet.name_ko} 도엽의 변환을 만들 수 없습니다: {error} {_HINT}"
            ) from error
        mappings.append(mapping)
    return Trial(tuple(grids), tuple(mappings))


def place_cells(
    sheets: Sequence[Sheet], trial: Trial, lon: FloatArray, lat: FloatArray
) -> tuple[IntArray, FloatArray]:
    """칸 가운데(WGS84)마다 (도엽 번호, 원본 화소). 옛 지도가 없으면 번호는 −1이다."""
    located = mover(sheets, trial.grids)(locate(sheets, *wgs84_to_tokyo(lon, lat)))
    sheet = located.sheet.astype(np.int64)  # 그리지 않는 점은 NOT_DRAWN(−1)이다.
    return sheet, np.column_stack([located.x, located.y])


def symbol_ground(trial: Trial, sheet: int, pixels: FloatArray) -> FloatArray:
    """한 도엽의 화소 (N, 2) → EPSG:5179 (N, 2)."""
    if not len(pixels):
        return np.empty((0, 2), dtype=np.float64)
    return np.asarray(trial.mappings[sheet](pixels), dtype=np.float64)
