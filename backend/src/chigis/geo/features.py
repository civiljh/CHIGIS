"""피처 정의와 산출 매개변수.

피처의 이름·단위·원본 데이터셋·원본 해상도·설명은 이 파일 한 곳에서만 정한다.
확보하지 못한 피처는 `missing`으로 같은 목록에 두며, 그 열의 값은 만들지 않는다.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

FEATURE_SET_VERSION: Final = "features-1.0"

# docs/DATA_CATALOG.md의 dataset_id
DEM_DATASET: Final = "cop_dem_glo30"
OSM_DATASET: Final = "osm_gyeongju"
LANDCOVER_DATASET: Final = "esa_worldcover_2021"

# 계산에 쓰는 래스터는 EPSG:5179로 바꿔 격자 경계에 맞춘다.
DEM_PIXEL_M: Final = 25
LANDCOVER_PIXEL_M: Final = 10
# 반경 안의 판단은 "화소 중심까지의 거리 ≤ 반경"이다. 원 둘레 위의 화소도 포함한다.
NEIGHBORHOOD_RADIUS_M: Final = 500
# 가장자리에서 값이 왜곡되지 않도록 표고 래스터는 경계 상자 바깥으로 이만큼 더 만든다.
WORK_MARGIN_M: Final = 3000
# 표고 래스터에서 이 범위를 벗어난 값은 nodata 표시가 빠진 값으로 보고 멈춘다.
# (한반도 육지·연안의 표고 범위를 넉넉히 덮는다. 0m 근처의 바다 값은 정상 값이다.)
ELEVATION_PLAUSIBLE_RANGE_M: Final = (-500.0, 3000.0)

# 격자 안 화소 중 수면(코드 80)이 절반 이상이면 분석에서 뺀다. 정수 개수로 비교한다.
WATER_CODE: Final = 80
EXCLUSION_REASON_WATER: Final = "water"
# ESA WorldCover v200 분류 코드
LANDCOVER_KNOWN_CODES: Final = frozenset({10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100})


class FeatureStatus(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"


@dataclass(frozen=True)
class FeatureDefinition:
    name: str
    status: FeatureStatus
    unit: str | None
    source_dataset: str | None
    source_resolution_m: float | None
    description: str

    def as_dict(self) -> dict[str, str | float | None]:
        return {
            "name": self.name,
            "status": self.status.value,
            "unit": self.unit,
            "source_dataset": self.source_dataset,
            "source_resolution_m": self.source_resolution_m,
            "description": self.description,
        }


def _available(
    name: str,
    unit: str,
    dataset: str,
    resolution_m: float | None,
    description: str,
) -> FeatureDefinition:
    return FeatureDefinition(
        name, FeatureStatus.AVAILABLE, unit, dataset, resolution_m, description
    )


def _missing(name: str, description: str) -> FeatureDefinition:
    return FeatureDefinition(name, FeatureStatus.MISSING, None, None, None, description)


_DEM_NOTE = "표고 자료는 지면이 아니라 나무·건물 높이를 포함한 표면 모형이다."
_RADIUS = f"반경 {NEIGHBORHOOD_RADIUS_M}m"

# 이 순서가 features.parquet의 열 순서다.
FEATURE_DEFINITIONS: Final[tuple[FeatureDefinition, ...]] = (
    _available(
        "elevation_m",
        "m",
        DEM_DATASET,
        30.0,
        f"표고를 EPSG:5179 {DEM_PIXEL_M}m로 양선형 변환한 뒤, 격자 안 화소 16개의 평균. "
        f"원본은 약 30m(1초각)다. {_DEM_NOTE}",
    ),
    _available(
        "slope_deg",
        "°",
        DEM_DATASET,
        30.0,
        f"{DEM_PIXEL_M}m 표고에 Horn(3×3) 방법을 적용한 경사의 격자 안 평균. {_DEM_NOTE}",
    ),
    _available(
        "relief_500m",
        "m",
        DEM_DATASET,
        30.0,
        f"{DEM_PIXEL_M}m 표고에서 {_RADIUS} 원 안의 최저 표고를 뺀 값의 격자 안 평균. "
        "주변 저지대와의 높이 차를 뜻한다.",
    ),
    _available(
        "tpi_500m",
        "m",
        DEM_DATASET,
        30.0,
        f"{DEM_PIXEL_M}m 표고에서 {_RADIUS} 원 안의 평균 표고를 뺀 값(TPI)의 격자 안 평균. "
        "양수는 주변보다 높은 자리, 음수는 낮은 자리다.",
    ),
    _available(
        "dist_water_m",
        "m",
        OSM_DATASET,
        None,
        "격자 중심에서 가장 가까운 하천(river) 또는 소하천(stream)까지의 거리. "
        "근대 시설이 많은 수로(canal)는 뺐다. 벡터 자료라 해상도는 없고, "
        "위치 오차는 확인하지 못했다.",
    ),
    _available(
        "dist_river_m",
        "m",
        OSM_DATASET,
        None,
        "격자 중심에서 가장 가까운 하천(river)까지의 거리. 벡터 자료라 해상도는 없고 "
        "위치 오차는 확인하지 못했다.",
    ),
    _available(
        "tree_fraction",
        "비율(0–1)",
        LANDCOVER_DATASET,
        float(LANDCOVER_PIXEL_M),
        "토지피복을 EPSG:5179 10m로 최근접 변환한 뒤, 격자 안 화소 100개 중 수목(코드 10)의 비율.",
    ),
    _available(
        "crop_fraction",
        "비율(0–1)",
        LANDCOVER_DATASET,
        float(LANDCOVER_PIXEL_M),
        "격자 안 10m 화소 100개 중 경작지(코드 40)의 비율.",
    ),
    _available(
        "built_fraction",
        "비율(0–1)",
        LANDCOVER_DATASET,
        float(LANDCOVER_PIXEL_M),
        "격자 안 10m 화소 100개 중 시가지·건물(코드 50)의 비율. 2021년 기준이다.",
    ),
    _available(
        "water_fraction",
        "비율(0–1)",
        LANDCOVER_DATASET,
        float(LANDCOVER_PIXEL_M),
        "격자 안 10m 화소 100개 중 수면(코드 80)의 비율. 50% 이상인 격자는 분석에서 뺐으므로 "
        "이 표에는 0.5 미만의 값만 있다.",
    ),
    _missing("geology", "지질 자료를 확보하지 못했다. 값을 만들지 않는다."),
    _missing("soil", "토양 자료를 확보하지 못했다. 값을 만들지 않는다."),
    _missing("historical_waterways", "과거 수계 자료를 확보하지 못했다. 값을 만들지 않는다."),
    _missing("historic_roads", "옛길 자료를 확보하지 못했다. 값을 만들지 않는다."),
    _missing("historical_maps", "과거 지도에서 뽑은 피처가 없다. 값을 만들지 않는다."),
    _missing(
        "survey_history",
        "지표·발굴조사 이력 자료를 확보하지 못했다. 조사되지 않은 곳을 유적이 없는 곳으로 "
        "보지 않으며, 값을 만들지 않는다.",
    ),
)

AVAILABLE_FEATURES: Final[tuple[str, ...]] = tuple(
    d.name for d in FEATURE_DEFINITIONS if d.status is FeatureStatus.AVAILABLE
)
MISSING_FEATURES: Final[tuple[str, ...]] = tuple(
    d.name for d in FEATURE_DEFINITIONS if d.status is FeatureStatus.MISSING
)

# 토지피복 비율 열과 WorldCover 코드
FRACTION_CODES: Final[dict[str, int]] = {
    "tree_fraction": 10,
    "crop_fraction": 40,
    "built_fraction": 50,
    "water_fraction": WATER_CODE,
}
DISTANCE_FEATURES: Final = ("dist_water_m", "dist_river_m")
