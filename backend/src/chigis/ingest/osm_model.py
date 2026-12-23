"""OpenStreetMap 경주시 자료(`osm_gyeongju`)의 메모리 표현. 좌표는 EPSG:4326(경도, 위도)이다.

서버에서 받은 응답과 저장소의 스냅샷은 모두 이 모양으로 읽은 뒤 같은 코드로 가공한다.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from shapely.geometry import LineString, MultiPolygon

OSM_ID: Final = "osm_gyeongju"
BOUNDARY_RELATION_ID: Final = 7740688
WATERWAY_KINDS: Final = ("river", "stream", "canal")
# 소수점 6자리는 약 0.1m다. 스냅샷의 크기를 줄이고, 서버에서 받은 자료와 스냅샷에서 읽은 자료가
# 같은 값이 되도록 서버 응답도 같은 자리에서 반올림한다.
COORDINATE_DECIMALS: Final = 6


@dataclass(frozen=True)
class SourceStamp:
    """질의 하나의 출처. 경계 질의와 하천 질의는 각각 따로 받으므로 자료 시점이 다를 수 있다."""

    query: str
    osm_base_timestamp: str
    """Overpass 응답의 `osm3s.timestamp_osm_base` 원문(예: 2026-12-18T14:36:33Z)."""
    retrieved_at: datetime
    """이 질의를 서버에 보낸 시각(UTC, 초 단위)."""


@dataclass(frozen=True)
class OsmBoundary:
    osm_id: int
    name: str | None
    geometry: MultiPolygon
    stamp: SourceStamp


@dataclass(frozen=True)
class OsmWaterway:
    osm_id: int
    kind: str
    name: str | None
    geometry: LineString


@dataclass(frozen=True)
class OsmWaterways:
    items: tuple[OsmWaterway, ...]
    """osm_id 오름차순."""
    stamp: SourceStamp
    dropped_degenerate: int = 0
    """반올림한 뒤 서로 다른 점이 하나만 남아 뺀 선의 수."""


@dataclass(frozen=True)
class OsmData:
    boundary: OsmBoundary
    waterways: OsmWaterways

    @property
    def record_count(self) -> int:
        return 1 + len(self.waterways.items)
