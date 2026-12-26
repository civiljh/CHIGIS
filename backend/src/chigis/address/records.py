"""스냅샷 표의 한 줄. 필드 이름이 곧 CSV의 열 이름이고, 그 차례대로 쓴다."""

from typing import NamedTuple


class Key(NamedTuple):
    """주소 하나를 가리키는 값. 정렬 차례가 도로명코드·(지하)·본번·부번이다."""

    road_code: str
    underground: int
    main: int
    sub: int


class AddressRow(NamedTuple):
    road_code: str
    underground: int
    main: int
    sub: int
    town_code: str
    mountain: int
    lot_main: int
    lot_sub: int
    postal_code: str
    building_name: str

    @property
    def key(self) -> Key:
        return Key(self.road_code, self.underground, self.main, self.sub)


class LotRow(NamedTuple):
    """대표 지번이 아닌 관련 지번."""

    road_code: str
    underground: int
    main: int
    sub: int
    town_code: str
    mountain: int
    lot_main: int
    lot_sub: int

    @property
    def key(self) -> Key:
        return Key(self.road_code, self.underground, self.main, self.sub)


class BuildingRow(NamedTuple):
    """가게가 있는 건물의 자리(가게 좌표의 주소별 중앙값)."""

    road_code: str
    underground: int
    main: int
    sub: int
    lon: float
    lat: float
    shops: int

    @property
    def key(self) -> Key:
        return Key(self.road_code, self.underground, self.main, self.sub)


class HouseRow(NamedTuple):
    """OpenStreetMap에 번지가 적힌 건물. 오차를 확인할 때만 쓴다."""

    road_code: str
    main: int
    sub: int
    lon: float
    lat: float

    @property
    def key(self) -> Key:
        # OSM의 번지는 지상 건물의 것이다.
        return Key(self.road_code, 0, self.main, self.sub)


class RoadLine(NamedTuple):
    osm_id: int
    name: str
    coords: list[tuple[float, float]]
    """(경도, 위도)의 차례."""


class Names(NamedTuple):
    roads: dict[str, str]
    """도로명코드 → 도로명."""
    towns: dict[str, tuple[str, str]]
    """법정동코드 → (읍·면·동, 리). 동 지역의 리는 빈 글자다."""
