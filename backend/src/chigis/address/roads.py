"""같은 이름의 도로 조각을 이어 선 하나(가장 긴 최단 경로)로 만든다. 좌표는 EPSG:5179(m)."""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

from chigis.address.settings import GAP_M

FloatArray = NDArray[np.float64]
_FINE_STEP_M = 5.0


@dataclass(frozen=True, eq=False)
class Road:
    """선을 따라간 거리로 자리를 가리키는 도로."""

    line: FloatArray
    """(N, 2) 꼭짓점."""
    cumulative: FloatArray
    """꼭짓점까지 선을 따라간 거리."""
    length: float
    gaps: tuple[tuple[float, float], ...]
    """긴 틈을 곧은 선으로 이은 구간(거리의 시작과 끝). 그 안의 모양은 알 수 없다."""
    fine: FloatArray
    """약 5m 간격의 거리. 가까운 곳을 찾을 때 쓴다."""
    tree: Any

    def at(self, distance: float | FloatArray) -> FloatArray:
        return _interpolate(self.line, self.cumulative, distance)

    def hole(self, distance: float) -> float:
        """그 거리가 이은 틈 안이면 틈의 길이, 아니면 0."""
        return next((end - start for start, end in self.gaps if start < distance < end), 0.0)

    def where(self, points: FloatArray) -> tuple[FloatArray, FloatArray]:
        """점마다 (선을 따라간 거리, 선까지의 거리)."""
        distance, index = self.tree.query(points)
        return self.fine[index], distance


def _interpolate(
    line: FloatArray, cumulative: FloatArray, distance: float | FloatArray
) -> FloatArray:
    """선을 따라간 거리의 자리. 선을 벗어난 거리는 끝점이다."""
    clipped = np.clip(distance, 0, cumulative[-1])
    x = np.interp(clipped, cumulative, line[:, 0])
    y = np.interp(clipped, cumulative, line[:, 1])
    return np.stack([x, y], -1)


def _graph_of(ways: Sequence[FloatArray]) -> tuple[FloatArray, list[tuple[int, int]]]:
    """조각의 꼭짓점을 0.1m로 맞춰 점 목록과 이웃 쌍으로 만든다."""
    points: list[tuple[float, float]] = []
    edges: list[tuple[int, int]] = []
    index: dict[tuple[float, float], int] = {}
    for way in ways:
        last: int | None = None
        for point in np.round(way, 1):
            vertex = (float(point[0]), float(point[1]))
            if vertex not in index:
                index[vertex] = len(points)
                points.append(vertex)
            if last is not None and index[vertex] != last:
                edges.append((last, index[vertex]))
            last = index[vertex]
    return np.array(points, float), edges


def _matrix(edges: NDArray[Any], weights: FloatArray, size: int) -> Any:
    # 같은 쌍이 두 번 있으면 길이가 더해진다(겹쳐 그린 선). 기준 결과와 같으려면 그대로 둔다.
    return coo_matrix((weights, (edges[:, 0], edges[:, 1])), (size, size)).tocsr()


def _connected(
    points: FloatArray, pairs: list[tuple[int, int]]
) -> tuple[Any, NDArray[Any], FloatArray]:
    """끊긴 조각을 가장 큰 조각에 가까운 것부터 곧은 선으로 이어 하나로 만든다.

    한 시 안에서 도로 이름은 하나뿐이라 떨어져 있어도 같은 도로다.
    """
    edges = np.array(pairs)
    weights = np.hypot(*(points[edges[:, 0]] - points[edges[:, 1]]).T)
    graph = _matrix(edges, weights, len(points))
    count, labels = connected_components(graph, False)
    while count > 1:
        main = labels == np.bincount(labels).argmax()
        distance, nearest = cKDTree(points[main]).query(points[~main])
        closest = distance.argmin()
        link = [np.flatnonzero(~main)[closest], np.flatnonzero(main)[nearest[closest]]]
        edges = np.vstack([edges, link])
        weights = np.append(weights, max(distance[closest], 0.01))
        graph = _matrix(edges, weights, len(points))
        count, labels = connected_components(graph, False)
    return graph, edges, weights


def _longest_path(graph: Any) -> list[int]:
    """점 0에서 가장 먼 점을 찾고, 거기서 다시 가장 먼 점까지 가는 가장 짧은 길."""
    start = int(dijkstra(graph, False, 0).argmax())
    distances, previous = dijkstra(graph, False, start, return_predecessors=True)
    path = [int(distances.argmax())]
    while path[-1] != start:
        path.append(int(previous[path[-1]]))
    return path[::-1]


def join_road(ways: Sequence[FloatArray]) -> Road | None:
    """EPSG:5179의 선 조각들 → 도로. 길이가 있는 조각이 없으면 None."""
    points, pairs = _graph_of(ways)
    if not pairs:
        return None
    graph, edges, weights = _connected(points, pairs)
    added = len(pairs)
    joined = {
        frozenset(map(int, link))
        for link, weight in zip(edges[added:], weights[added:], strict=True)
        if weight > GAP_M
    }
    path = _longest_path(graph)
    line = points[path]
    cumulative = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
    length = float(cumulative[-1])
    gaps = tuple(
        (float(cumulative[i]), float(cumulative[i + 1]))
        for i, pair in enumerate(itertools.pairwise(path))
        if frozenset(pair) in joined
    )
    fine = np.linspace(0, length, max(int(length // _FINE_STEP_M), 1) + 1)
    tree = cKDTree(_interpolate(line, cumulative, fine))
    return Road(line, cumulative, length, gaps, fine, tree)
