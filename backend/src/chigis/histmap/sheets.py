"""도엽 네 장의 크기·모서리·경위도와 위치를 확인하는 지점.

스탠퍼드대학교 도서관의 朝鮮 五万分一地形圖(朝鮮總督府·陸地測量部), 묶음 `ng525ny5879`.
모서리 픽셀, 여백에 인쇄된 경위도(도쿄 측지계), 확인 지점은 2026-12-22에 원본 그림(full 크기,
왼쪽 위가 (0, 0))에서 직접 읽은 값이다. 결과가 좋아 보이도록 이 값을 고치지 않는다.
"""

import math
from dataclasses import dataclass
from typing import Final

Point = tuple[float, float]
"""원본 그림의 (x, y) 화소."""


@dataclass(frozen=True)
class Extension:
    """도곽선 동쪽 밖에도 지도를 이어 그린 도엽에서 이어 쓰는 범위(원본 화소)."""

    max_px: float
    """도곽선에서 밖으로 이 거리까지."""
    steps: tuple[tuple[float, float], ...]
    """(y_until, x_max): 위에서부터, y가 y_until보다 작은 줄은 x를 x_max까지만 쓴다. 마지막 y_until
    아래 줄에는 연장하지 않는다. 여백의 테두리선과 글자를 빼기 위한 값이다."""


@dataclass(frozen=True)
class Inset:
    """도곽선 안쪽으로 들어가 읽는 최소 거리(원본 화소).

    도곽선은 종이가 늘어 모서리를 잇는 직선에서 안팎으로 몇 화소 휘어 있다. 안쪽으로 휜 만큼에 선
    굵기 3화소를 더한 값이다. 직선에서는 이만큼 안을 읽고, 안으로 갈수록 당기는 양이 줄어든다.
    """

    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True)
class Sheet:
    sheet_id: str
    name: str
    """도엽에 인쇄된 이름."""
    name_ko: str
    size: tuple[int, int]
    """(너비, 높이) 화소. 다르면 모서리 값을 쓸 수 없다."""
    surveyed: int
    revised: int
    west: float
    south: float
    east: float
    north: float
    """여백에 인쇄된 경위도(도쿄 측지계, 도)."""
    top_left: Point
    top_right: Point
    bottom_left: Point
    bottom_right: Point
    inset: Inset
    reference_sha256: str
    """모서리 픽셀을 읽은 그림의 SHA-256. 새로 받은 그림이 달라도 오류는 아니다(기록에 남긴다)."""
    extension: Extension | None = None


@dataclass(frozen=True)
class Checkpoint:
    """옛 지도의 삼각점·표고점과 같은 봉우리의 표고 자료 최고점."""

    sheet_id: str
    pixel: Point
    target: tuple[float, float]
    """(easting, northing) EPSG:5179."""


@dataclass(frozen=True)
class Atlas:
    sheets: tuple[Sheet, ...]
    checkpoints: tuple[Checkpoint, ...]
    expected_median_m: float
    expected_max_m: float
    """확인 지점에서 잰 차이의 중앙값과 최댓값. 계산값이 1m 넘게 다르면 만들기를 멈춘다."""


def _degrees(degree: int, minute: int = 0, second: float = 0.0) -> float:
    return degree + minute / 60 + second / 3600


# 인쇄된 경도에는 10.4초가 이미 더해져 있다.
_WEST: Final = _degrees(129, 0, 10.4)
_MIDDLE: Final = _degrees(129, 15, 10.4)
_EAST: Final = _degrees(129, 30, 10.4)
_NORTH: Final = _degrees(36)
_CENTER: Final = _degrees(35, 50)
_SOUTH: Final = _degrees(35, 40)

SHEETS: Final = (
    Sheet(
        sheet_id="jx966fj0824",
        name="慶州",
        name_ko="경주",
        size=(9364, 7224),
        surveyed=1915,
        revised=1936,
        west=_WEST,
        south=_CENTER,
        east=_MIDDLE,
        north=_NORTH,
        top_left=(1462, 723),
        top_right=(8539, 729),
        bottom_left=(1458, 6593),
        bottom_right=(8564, 6592),
        inset=Inset(left=3, top=9, right=7, bottom=3),
        reference_sha256="7b5002b84bd9dbcfb66a4354a0efd0f036b1b105bf32455770578eebb615593e",
    ),
    Sheet(
        sheet_id="sg357gh7396",
        name="毛良里",
        name_ko="모량리",
        size=(9397, 7234),
        surveyed=1914,
        revised=1937,
        west=_WEST,
        south=_SOUTH,
        east=_MIDDLE,
        north=_CENTER,
        top_left=(1455, 770),
        top_right=(8580, 770),
        bottom_left=(1466, 6616),
        bottom_right=(8572, 6602),
        inset=Inset(left=5, top=8, right=6, bottom=3),
        reference_sha256="5c7a89ec79e12b7fe1e9feee4c2587646a6e6f5bb362aa57b1b633658792c521",
    ),
    Sheet(
        sheet_id="yc341pg5979",
        name="朝陽",
        name_ko="조양",
        size=(9372, 7250),
        surveyed=1914,
        revised=1936,
        west=_MIDDLE,
        south=_SOUTH,
        east=_EAST,
        north=_CENTER,
        top_left=(1385, 744),
        top_right=(8511, 741),
        bottom_left=(1394, 6601),
        bottom_right=(8541, 6582),
        inset=Inset(left=10, top=9, right=7, bottom=5),
        reference_sha256="5929b3b7b8f11adda8505dab783e986690104ff1033a3ef89f91e6e4f6bc68fb",
        # 동쪽 해안이 도곽선 밖 480px 안쪽까지 더 그려져 있다. y≈1962부터는 여백의 테두리선
        # (x≈8625–8660)과 도엽 번호 '慶州十號'가 있고, y≈2368부터는 도곽선이 다시 그려져 있다.
        extension=Extension(max_px=480, steps=((1955, math.inf), (2365, 8620))),
    ),
    Sheet(
        sheet_id="pn384zy5026",
        name="延日",
        name_ko="연일",
        size=(9394, 7426),
        surveyed=1915,
        revised=1936,
        west=_MIDDLE,
        south=_CENTER,
        east=_EAST,
        north=_NORTH,
        top_left=(1377, 968),
        top_right=(8473, 968),
        bottom_left=(1371, 6786),
        bottom_right=(8481, 6772),
        inset=Inset(left=10, top=6, right=8, bottom=3),
        reference_sha256="2b393c4677c118d83bf4dae8f0906f292f4dfbddf68b9a408adfec83f0402271",
    ),
)

CHECKPOINTS: Final = (
    Checkpoint("jx966fj0824", (5298.7, 4882.7), (1147679, 1766584)),
    Checkpoint("jx966fj0824", (1819.0, 6255.4), (1136663, 1762091)),
    Checkpoint("sg357gh7396", (2414.3, 6390.0), (1138839, 1743295)),
    Checkpoint("sg357gh7396", (5380.7, 5751.1), (1148258, 1745481)),
    Checkpoint("sg357gh7396", (3969.1, 2247.2), (1143579, 1756530)),
    Checkpoint("sg357gh7396", (5991.9, 1816.4), (1149958, 1757930)),
    Checkpoint("yc341pg5979", (4081.9, 1972.8), (1166709, 1757737)),
    Checkpoint("yc341pg5979", (5989.0, 3992.8), (1172885, 1751413)),
    Checkpoint("pn384zy5026", (3855.1, 6525.1), (1165995, 1762347)),
    Checkpoint("pn384zy5026", (2623.2, 1501.0), (1161738, 1778235)),
    Checkpoint("pn384zy5026", (6132.6, 4833.6), (1173140, 1767879)),
)

ATLAS: Final = Atlas(
    sheets=SHEETS, checkpoints=CHECKPOINTS, expected_median_m=32.0, expected_max_m=68.0
)
