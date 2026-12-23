"""한 번 읽은 분석 결과(읽기 전용).

한 요청은 스냅샷 하나만 쓰므로 결과가 다시 만들어져도 새 값과 옛 값이 섞이지 않는다.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from typing import Final

from chigis.store.cells import CellLookup, CellRecord
from chigis.store.documents import ModelDocument, ValidationDocument
from chigis.store.heritage import CellHeritage, HeritageIndex
from chigis.zone.context import ZoneContext
from chigis.zone.models import AnalysisInfo

# docs/API.md 2장의 지도 파일 이름과 응답 형식
TILE_MEDIA_TYPES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "grid.pmtiles": "application/vnd.pmtiles",
        "boundary.geojson": "application/geo+json",
        "excluded.geojson": "application/geo+json",
        "waterways.geojson": "application/geo+json",
        "heritage.geojson": "application/geo+json",
        "heritage_points.geojson": "application/geo+json",
    }
)


@dataclass(frozen=True)
class Tile:
    """지도 파일 하나. 내용은 manifest의 SHA-256과 같은지 확인한 바이트다."""

    name: str
    content: bytes = field(repr=False)
    sha256: str
    media_type: str

    @property
    def version(self) -> str:
        """지도 파일 주소의 `v`(docs/API.md 2장). 내용이 바뀌면 달라진다."""
        return self.sha256[:12]


@dataclass(frozen=True)
class Source:
    """분석에 쓴 데이터셋 하나."""

    dataset_id: str
    title: str
    attribution: tuple[str, ...]
    retrieved_at: datetime | None


@dataclass(frozen=True)
class MissingInputReason:
    """분석에 넣지 못한 입력 하나."""

    key: str
    name: str
    reason: str


@dataclass(frozen=True)
class AnalysisSnapshot:
    analysis: AnalysisInfo
    model: ModelDocument
    validation: ValidationDocument | None  # 검증을 건너뛰고 만든 결과면 None
    missing_inputs: tuple[MissingInputReason, ...]  # 순서는 model.missing_inputs와 같다
    inputs: Mapping[str, datetime | None]  # 데이터셋 ID → 수집 시각, manifest 순서
    cells: CellLookup
    heritage: HeritageIndex
    zone_context: ZoneContext
    tiles: Mapping[str, Tile]

    def cell(self, cell_id: str) -> CellRecord:
        return self.cells.by_id(cell_id)

    def cell_at(self, lon: float, lat: float) -> CellRecord:
        return self.cells.by_position(lon, lat)

    def heritage_around(self, cell: CellRecord) -> CellHeritage:
        return self.heritage.around(cell.polygon, cell.center)

    def tile(self, name: str) -> Tile:
        """지도 파일. 목록에 없는 이름이면 KeyError."""
        return self.tiles[name]
