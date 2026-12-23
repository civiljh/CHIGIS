"""모델 매개변수와 이름. 수치는 docs/DECISIONS/0004-risk-index.md의 표를 그대로 옮긴 것이다.

값을 바꾸면 모델이 달라진다. 바꿀 때는 MODEL_VERSION과 ADR, docs/MODEL_CARD.md를 함께 고친다.
검증 결과를 좋게 만들려고 이 값을 바꾸지 않는다.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

MODEL_VERSION: Final = "risk-1.0"
ANALYSIS_ID_PREFIX: Final = "R1-"
ANALYSIS_ID_HEX_LENGTH: Final = 10
DATA_STATUS: Final = "experimental"


class Component(StrEnum):
    """유형별 점수를 이루는 요소."""

    ENVIRONMENT = "environment"
    PROXIMITY = "proximity"
    RULE = "rule"


COMPONENT_ORDER: Final = (Component.ENVIRONMENT, Component.PROXIMITY, Component.RULE)
COMPONENT_NAMES: Final = {
    Component.ENVIRONMENT: "환경 유사도",
    Component.PROXIMITY: "근접도",
    Component.RULE: "입지 규칙",
}
COMPONENT_DESCRIPTIONS: Final = {
    Component.ENVIRONMENT: (
        "표고·경사·주변 저지대와의 높이 차·하천 거리를 구간으로 나누고, 같은 유형 유산이 "
        "많이 놓인 구간일수록 높다. 구간마다 ln(유산 비율 ÷ 면적 비율)을 구해 평균한다."
    ),
    Component.PROXIMITY: "같은 유형 유산까지의 거리 d에 대해 exp(−d ÷ 2km)를 더한 값이다.",
    Component.RULE: "울산 선사 생활유적 연구의 입지 등급표를 표고·경사·하천 거리에 적용해 평균한다",
}

# --- 격자와 몰림 보정 ---------------------------------------------------------------------------
CELL_SIZE_M: Final = 100
# 같은 유형 유산이 대표점 기준 이 거리(포함) 안에 몰려 있으면 그 수로 나눠 센다.
CLUSTER_RADIUS_M: Final = 500.0

# --- 근접도·환경 유사도 -------------------------------------------------------------------------
DECAY_M: Final = 2000.0
# 구간마다 이 건수만큼의 가상 표본을 면적 비율대로 더한다.
ALPHA: Final = 5.0
# 표본이 이 건수 미만인 유형은 환경 요소를 쓰지 않는다(유형 이름이 아니라 건수로 판단한다).
MIN_SAMPLE_FOR_ENVIRONMENT: Final = 20


@dataclass(frozen=True)
class EnvironmentFeature:
    """환경 유사도에 쓰는 피처. `edges`로 나눈 구간 번호는 0부터이며 경계값은 위쪽 구간에 속한다."""

    name: str
    label: str
    unit: str
    edges: tuple[float, ...]

    @property
    def bin_count(self) -> int:
        return len(self.edges) + 1


ENVIRONMENT_FEATURES: Final = (
    EnvironmentFeature("elevation_m", "표고", "m", (50.0, 80.0, 120.0, 180.0, 250.0, 400.0)),
    EnvironmentFeature("slope_deg", "경사", "°", (3.0, 6.0, 10.0, 15.0, 20.0, 25.0)),
    EnvironmentFeature(
        "relief_500m", "주변 저지대와의 높이 차", "m", (5.0, 15.0, 30.0, 60.0, 100.0, 150.0)
    ),
    EnvironmentFeature(
        "dist_water_m", "하천 거리", "m", (100.0, 200.0, 400.0, 700.0, 1100.0, 1600.0)
    ),
)


@dataclass(frozen=True)
class RuleFeature:
    """입지 규칙의 피처. `edges`로 나눈 구간마다 등급 하나가 있다(경계값은 위쪽 구간)."""

    name: str
    label: str
    unit: str
    edges: tuple[float, ...]
    grades: tuple[int, ...]


# 이한동·김교원(2012) 표 2의 자연결점법 등급. 경사 등급의 빈틈(5.7–5.8)은 5.75로 채웠다.
RULE_FEATURES: Final = (
    RuleFeature("elevation_m", "표고", "m", (37.4, 77.0, 126.0, 193.9), (5, 4, 3, 2, 1)),
    RuleFeature("slope_deg", "경사", "°", (5.75, 10.0, 15.6, 26.5), (4, 5, 3, 2, 1)),
    RuleFeature("dist_water_m", "하천 거리", "m", (106.1, 286.3, 572.7, 1134.7), (5, 4, 3, 2, 1)),
)
RULE_GRADE_MIN: Final = 1
RULE_GRADE_MAX: Final = 5
RULE_SOURCE_TITLE: Final = "이한동·김교원(2012)"
RULE_SOURCE_URL: Final = "https://koreascience.kr/article/JAKO201232155111276.pdf"
RULE_SOURCE_CITATION: Final = (
    "이한동·김교원(2012), 「GIS를 이용한 울산지역 선사유적 입지분석 및 분포예측」, "
    "한국지리정보학회지 15(3), 표 2 자연결점법 등급"
)

# --- 신뢰도 -------------------------------------------------------------------------------------
# 시 전체 감점(키, 이유, 점수). 이유 문구는 docs/API.md 4장과 같다.
CITY_DEDUCTIONS: Final = (
    ("survey_history", "지표·발굴조사 이력 자료가 없다", 15.0),
    ("geology", "지질·토양 자료가 없다", 10.0),
    ("history_map", "과거 지도와 옛길을 계산에 반영하지 않았다", 5.0),
)
TREE_LABEL: Final = "표고 자료가 나무 높이를 포함한다"
BUILT_LABEL: Final = "표고 자료가 건물 높이를 포함하고 지형이 바뀌었을 수 있다"
DISTANCE_LABEL: Final = "가까운 곳에 비교할 유산이 적다"
TREE_POINTS_AT_FULL: Final = 20.0
BUILT_POINTS_AT_FULL: Final = 10.0
DISTANCE_FREE_M: Final = 1000.0
DISTANCE_FULL_M: Final = 5000.0
DISTANCE_POINTS_AT_FULL: Final = 20.0
CONFIDENCE_START: Final = 100.0

# --- 예측 불확실성 ------------------------------------------------------------------------------
UNCERTAINTY_RUNS: Final = 1000
RANDOM_SEED: Final = 20261218
DIRICHLET_CONCENTRATION: Final = (4.0, 4.0, 4.0)  # (환경, 근접, 규칙) 비중
DECAY_RANGE_M: Final = (1000.0, 4000.0)  # 로그 균등
ALPHA_RANGE: Final = (2.0, 10.0)  # 균등
SPREAD_LOW_PERCENT: Final = 10.0
SPREAD_HIGH_PERCENT: Final = 90.0

# 동시에 쓰는 작업 프로세스 수의 상한. 결과는 작업 수와 관계없이 같다.
MAX_JOBS: Final = 4

# --- 검증 ---------------------------------------------------------------------------------------
BLOCK_SIZE_M: Final = 5000
# 앞의 두 값(0, 1000)은 비교 기준·유형별 결과까지 낸다. 모든 값은 `by_distance`에도 들어간다.
DETAILED_BUFFERS_M: Final = (0, 1000)
VALIDATION_BUFFERS_M: Final = (0, 1000, 2000, 3000, 5000)
REPRESENTATIVE_BUFFER_M: Final = 1000
TOP_AREA_PERCENTS: Final = (5, 15, 35, 65)
# 해석 문장에서 '상위 15%'와 '상위 65%'를 비교한다. 65%의 나머지(100 − 65)가 '매우 낮음'이다.
HEADLINE_AREA_PERCENT: Final = 15
WIDE_AREA_PERCENT: Final = 65
# `by_distance` 해석 문장에서 무작위(면적 비율)와 비교하는 완충 거리.
FINDING_BUFFERS_M: Final = (3000, 5000)
BOOTSTRAP_RUNS: Final = 2000
INTERVAL_PERCENT: Final = 90
# 지정 연도 기준 시험: 이 해까지 지정된 유산으로 계산하고, 그 뒤에 지정된 유산을 찾는다.
YEAR_CUTOFFS: Final = (1975, 1985, 1995, 2005)
REPRESENTATIVE_YEAR: Final = 1985
# `later_apart`: 계산에 쓴 모든 유산과 대표점 거리가 이 값을 넘는 시험 유산.
APART_DISTANCE_M: Final = 1000
# 가장 가까운 분석 유산이 이보다 먼 육지 격자의 비율을 산출물과 모델 카드에 적는다.
FAR_DISTANCES_M: Final = (3000, 5000)
