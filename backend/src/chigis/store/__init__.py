"""이미 계산한 분석 결과를 읽는 저장소 (ADR-0006).

API는 `AnalysisStore`와 스냅샷만 쓰고 파일 경로나 parquet을 직접 다루지 않는다.
"""

from chigis.store.cells import CellRecord
from chigis.store.errors import (
    CellNotFoundError,
    DataNotReadyError,
    OutsideStudyAreaError,
    WaterCellError,
)
from chigis.store.heritage import CellHeritage, HeritageMatch, NearestHeritage
from chigis.store.snapshot import TILE_MEDIA_TYPES, AnalysisSnapshot, Source, Tile
from chigis.store.store import AnalysisStore

__all__ = [
    "TILE_MEDIA_TYPES",
    "AnalysisSnapshot",
    "AnalysisStore",
    "CellHeritage",
    "CellNotFoundError",
    "CellRecord",
    "DataNotReadyError",
    "HeritageMatch",
    "NearestHeritage",
    "OutsideStudyAreaError",
    "Source",
    "Tile",
    "WaterCellError",
]
