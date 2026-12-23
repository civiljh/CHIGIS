"""지도 자료를 만들 때 쓰는 값. 도형은 모두 EPSG:5179의 원본이다."""

from dataclasses import dataclass

from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class HeritageShape:
    """지정구역이나 보호구역 도형 하나."""

    code: str
    zone_kind: str  # "designated" 또는 "protection"
    geometry: BaseGeometry
    name: str
    designation: str
    type: str | None  # 유형 코드. 자연유산 등은 None
    era: str | None


@dataclass(frozen=True)
class Waterway:
    kind: str  # "river", "stream", "canal"
    name: str | None
    geometry: BaseGeometry
