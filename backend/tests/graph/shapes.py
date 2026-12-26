"""공간 관계 시험의 지어낸 정사각형. EPSG:5179의 경주 부근 자리에 두었다."""

from shapely.geometry import MultiPolygon

from chigis.graph.spatial import SiteShape, site_shape

EAST, NORTH = 1_180_000.0, 1_760_000.0


def square(x: float, y: float, width: float, height: float | None = None) -> MultiPolygon:
    """왼쪽 아래가 기준점에서 (x, y)m인 직사각형. context.gpkg처럼 MultiPolygon이다."""
    left, bottom = EAST + x, NORTH + y
    right, top = left + width, bottom + (width if height is None else height)
    corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
    return MultiPolygon([(corners, [])])


def site(
    code: str,
    designated: MultiPolygon | None = None,
    protection: MultiPolygon | None = None,
) -> SiteShape:
    return site_shape(
        code,
        [] if designated is None else [designated],
        [] if protection is None else [protection],
    )
