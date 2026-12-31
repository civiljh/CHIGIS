"""도시 프로필의 형식. 도시마다 다른 값은 모두 여기의 칸에 담는다(ADR-0018 결정 3).

값은 `profiles/<이름>.json`에 두고 `loader`가 읽어 이 형식으로 확인한다. 좌표는 EPSG:4326의
경도·위도(도)다. 프로필의 값은 분석 ID의 계산에 넣지 않는다. 넣으면 이미 공개한 ID가 바뀐다.
"""

from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from chigis.region.josa import ends_in_hangul


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)


def _hangul_ending(value: str) -> str:
    if not ends_in_hangul(value):
        raise ValueError("조사를 붙일 수 있게 한글로 끝나야 합니다.")
    return value


def _ascending(value: tuple[float, float]) -> tuple[float, float]:
    if value[0] >= value[1]:
        raise ValueError("앞의 값이 뒤의 값보다 작아야 합니다.")
    return value


Text = Annotated[str, Field(min_length=1)]
HangulName = Annotated[str, Field(min_length=1), AfterValidator(_hangul_ending)]
Range = Annotated[tuple[float, float], AfterValidator(_ascending)]
Latitude = Annotated[int, Field(ge=0, le=89)]
Longitude = Annotated[int, Field(ge=0, le=179)]
TileName = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")]


class Names(_Part):
    """문장에 넣는 이름."""

    ko: HangulName
    """시·군·구 이름(예: 경주시). 국가유산 목록의 `ccsiName`과 견주는 값이기도 하다."""
    short_ko: HangulName
    """"경주 주변"처럼 쓰는 짧은 이름."""
    en: Text
    province_ko: Text
    """소속 시·도."""


class Khs(_Part):
    """국가유산청에 요청하고 자료를 읽을 때의 값."""

    region_code: Annotated[str, Field(pattern=r"^[A-Z]{3}[0-9]{7}$")]
    """지리정보 사이트의 시·군·구 코드(경계 ZIP을 요청할 때)."""
    province_code: Annotated[str, Field(pattern=r"^[0-9]{2}$")]
    """유산 목록 API의 시·도 코드(`ccbaCtcd`)."""
    museum_name: HangulName | None
    """주소에 이 이름이 있으면 옮겨 둔 유물로 본다. null이면 판정하지 않는다."""
    coordinate_remark: Text | None
    """속성 자료의 설명에 괄호로 넣는, 이 도시의 API 좌표에서 본 일. 없으면 null."""


class Bbox(_Part):
    """경위도 사각형."""

    west: float
    south: float
    east: float
    north: float

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.west >= self.east or self.south >= self.north:
            raise ValueError("west < east, south < north여야 합니다.")
        return self


class Osm(_Part):
    """OpenStreetMap에 요청할 때의 값."""

    boundary_relation_id: Annotated[int, Field(gt=0)]
    """행정경계 relation의 번호."""
    boundary_includes_sea: bool
    """경계가 바다를 포함하는지. 설명 문장에 쓴다."""
    waterway_bbox: Bbox
    """하천을 요청하는 범위."""


class Tiles(_Part):
    """받을 타일. 도시 경계를 넉넉히 덮어야 한다(덮지 못하면 수집의 검사가 실패한다)."""

    dem_latitudes: Annotated[tuple[Latitude, ...], Field(min_length=1)]
    """표고(Copernicus GLO-30) 1° 타일의 남서쪽 위도."""
    dem_longitudes: Annotated[tuple[Longitude, ...], Field(min_length=1)]
    landcover_latitudes: Annotated[tuple[Latitude, ...], Field(min_length=1)]
    """토지피복(ESA WorldCover) 3° 타일의 남서쪽 위도."""
    landcover_longitudes: Annotated[tuple[Longitude, ...], Field(min_length=1)]
    aef: Annotated[tuple[Text, ...], Field(min_length=1)]
    """위성 임베딩(2021년, UTM 52N) 타일의 파일 이름. 서쪽부터 적는다."""
    wsf_evolution: Annotated[tuple[TileName, ...], Field(min_length=1)]
    """연도별 시가지(WSF Evolution) 타일 이름. 겹치는 곳은 앞 타일의 값을 쓴다."""


class LonLatRange(_Part):
    lon: Range
    lat: Range


class ElevationPoint(_Part):
    """표고를 확인하는 지점. 둘레가 평지여야 한다(3×3 화소의 중앙값을 범위와 견준다)."""

    check_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    """품질 검사 결과에 남는 식별자."""
    name: Text
    lon: float
    lat: float
    range_m: Range


class Checks(_Part):
    """수집한 자료를 확인하는 기준."""

    wide: LonLatRange
    """경도·위도의 순서나 좌표계가 틀린 것을 잡는 넓은 범위."""
    bounds: LonLatRange
    """유산 경계가 이 범위를 벗어나면 다른 지역 자료가 섞였는지 확인하라고 경고한다."""
    area_km2: Range
    """행정경계의 면적(㎢)."""
    min_waterways: Annotated[int, Field(gt=0)]
    """하천 선이 이보다 적으면 자료가 일부만 온 것으로 본다."""
    waterway_names: tuple[HangulName, ...]
    """꼭 있어야 하는 하천 이름. 비우면 이 검사를 건너뛴다."""
    elevation_point: ElevationPoint | None
    """null이면 표고 지점 검사를 건너뛴다."""
    basis: Text | None
    """면적과 하천 수의 기준을 정할 때 본 자료."""


class RegionProfile(_Part):
    """도시 하나의 값."""

    names: Names
    khs: Khs
    osm: Osm
    tiles: Tiles
    checks: Checks

    @model_validator(mode="after")
    def _inside_the_ranges(self) -> Self:
        wide, bounds, box = self.checks.wide, self.checks.bounds, self.osm.waterway_bbox
        for label, lon, lat in (
            ("checks.bounds", bounds.lon, bounds.lat),
            ("osm.waterway_bbox", (box.west, box.east), (box.south, box.north)),
        ):
            if not (
                wide.lon[0] <= lon[0]
                and lon[1] <= wide.lon[1]
                and wide.lat[0] <= lat[0]
                and lat[1] <= wide.lat[1]
            ):
                raise ValueError(f"{label}이(가) checks.wide 밖으로 나갑니다.")
        point = self.checks.elevation_point
        if point is not None and not (
            bounds.lon[0] <= point.lon <= bounds.lon[1]
            and bounds.lat[0] <= point.lat <= bounds.lat[1]
        ):
            raise ValueError("checks.elevation_point가 checks.bounds 밖에 있습니다.")
        return self
