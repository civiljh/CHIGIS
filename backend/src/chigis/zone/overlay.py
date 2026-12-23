"""격자 칸과 도형이 겹친 면적.

칸이 통째로 도형 안에 있으면 면적은 칸 면적이고, 경계에 걸친 칸만 실제로 교차해 구한다.
표시하면 0.0㎡가 되는 겹침은 닿기만 한 것으로 보고 버린다. 그러지 않으면 면적이 거의 없는
이웃 칸이 최댓값과 격자 수에 섞인다.
"""

from dataclasses import dataclass

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely import STRtree
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from chigis.zone.geometry import AREA_NOISE_M2


@dataclass(frozen=True)
class CellOverlap:
    """겹친 격자의 행 번호(오름차순)와 겹친 면적."""

    indices: NDArray[np.intp]
    areas: NDArray[np.float64]

    @property
    def total_m2(self) -> float:
        return float(self.areas.sum())


class CellIndex:
    """격자 칸 사각형과 그 공간 색인. 만들 때 한 번만 계산한다."""

    def __init__(
        self, easting: NDArray[np.int64], northing: NDArray[np.int64], cell_size: int
    ) -> None:
        west = easting.astype(np.float64)
        south = northing.astype(np.float64)
        self._boxes = shapely.box(west, south, west + cell_size, south + cell_size)
        self._boxes.flags.writeable = False
        self._tree = STRtree(self._boxes)
        # 색인은 처음 질의할 때 만들어지므로, 여러 스레드가 함께 쓰기 전인 지금 만든다.
        self._tree.query(Point(0.0, 0.0))
        self._cell_area = float(cell_size * cell_size)

    @property
    def boxes(self) -> NDArray[np.object_]:
        return self._boxes

    def overlaps(self, geometry: BaseGeometry) -> CellOverlap:
        found = np.sort(self._tree.query(geometry, predicate="intersects"))
        areas = np.full(found.size, self._cell_area)
        if found.size:
            shapely.prepare(geometry)
            partial = ~shapely.contains(geometry, self._boxes[found])
            areas[partial] = shapely.area(
                shapely.intersection(self._boxes[found[partial]], geometry)
            )
        keep = areas >= AREA_NOISE_M2
        return CellOverlap(found[keep], areas[keep])
