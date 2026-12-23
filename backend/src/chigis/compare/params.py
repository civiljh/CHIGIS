"""모델 비교의 고정 설정(작업 지시서 MODEL-001).

설정·지표·채택 기준은 비교를 실행하기 전에 정했다. **결과를 본 뒤 바꾸지 않는다.** 설정이
라이브러리 버전 때문에 돌아가지 않으면 다른 값으로 바꾸지 않고 멈춘다. 지금 위험도(`risk-1.0`)의
매개변수는 `risk.params`에 있고 여기서 바꾸지 않는다.
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

from chigis.risk.params import RANDOM_SEED, REPRESENTATIVE_BUFFER_M

COMPARISON_FILE: Final = "model_comparison.json"
DOCUMENT_NAME: Final = "MODEL_COMPARISON.md"


class ModelKey(StrEnum):
    CURRENT = "current"
    RANDOM_FOREST = "random_forest"
    XGBOOST = "xgboost"
    ENSEMBLE = "ensemble"


MODEL_ORDER: Final = (
    ModelKey.CURRENT,
    ModelKey.RANDOM_FOREST,
    ModelKey.XGBOOST,
    ModelKey.ENSEMBLE,
)
# 지금 방식(`current`)과 견주는 모델
COMPARED_MODELS: Final = MODEL_ORDER[1:]
MODEL_NAMES: Final = {
    ModelKey.CURRENT: "지금 방식(구간별 비율)",
    ModelKey.RANDOM_FOREST: "랜덤 포레스트",
    ModelKey.XGBOOST: "XGBoost",
    ModelKey.ENSEMBLE: "두 모델의 평균",
}
# 난수열을 정하는 수. 모델마다 다른 난수열을 쓴다.
MODEL_NUMBERS: Final = {ModelKey.RANDOM_FOREST: 1, ModelKey.XGBOOST: 2}

# 모델 입력: 지금 환경 유사도와 같은 네 피처의 원래 값. 하천 거리는 log1p로 바꿔 넣는다.
INPUT_FEATURES: Final = ("elevation_m", "slope_deg", "relief_500m", "dist_water_m")
LOG_FEATURES: Final = frozenset({"dist_water_m"})
# 순위를 내기 전에 소수 이 자리로 반올림한다. 스레드 순서에 따른 마지막 자리 차이가 동점을 가르지
# 않게 하기 위해서다.
SCORE_DECIMALS: Final = 12


@dataclass(frozen=True)
class ForestSettings:
    """랜덤 포레스트. 유산 격자는 가중치에 비례해, 배경은 고르게 복원 추출한다."""

    heritage_samples: int = 2000
    background_samples: int = 2000
    n_estimators: int = 400
    min_samples_leaf: int = 10
    max_features: int = 2
    # 나무 하나의 표본 수 max_samples = max(max_samples_floor, max_samples_per_site × 남은 유산 수)
    max_samples_floor: int = 60
    max_samples_per_site: int = 2


@dataclass(frozen=True)
class BoostSettings:
    """XGBoost. 유산 격자는 모두 쓰고 가중치 합을 배경 수에 맞춘다. 배경은 복원 없이 뽑는다."""

    background_samples: int = 10_000
    n_estimators: int = 150
    learning_rate: float = 0.05
    tree_method: str = "hist"
    grow_policy: str = "lossguide"
    max_leaves: int = 8
    max_depth: int = 0
    min_child_weight: float = 10.0
    reg_lambda: float = 5.0
    # 행·열 표본 추출을 하지 않는다.
    subsample: float = 1.0
    colsample_bytree: float = 1.0


@dataclass(frozen=True)
class Candidate:
    """학습하는 모델 한 벌(설정과 난수 시작값). `key`가 결과의 이름이다."""

    key: str
    model: ModelKey
    name: str
    settings: ForestSettings | BoostSettings
    seed: int = RANDOM_SEED


FOREST: Final = ForestSettings()
BOOST: Final = BoostSettings()

# 민감도는 이 완충 거리에서만 구한다.
SENSITIVITY_BUFFER_M: Final = REPRESENTATIVE_BUFFER_M


def sensitivity_candidates(forest: ForestSettings, boost: BoostSettings) -> tuple[Candidate, ...]:
    """설정을 바꾼 넷과 모델마다 난수 시작값을 바꾼 둘.

    설정만 바꾼 것은 기본 모델과 같은 난수 시작값을 써서 설정의 차이만 보이게 한다.
    """
    rf, xgb = ModelKey.RANDOM_FOREST, ModelKey.XGBOOST
    rf_name, xgb_name = MODEL_NAMES[rf], MODEL_NAMES[xgb]
    changed = (
        Candidate(
            "random_forest_leaf_5",
            rf,
            f"{rf_name}, min_samples_leaf 5",
            replace(forest, min_samples_leaf=5),
        ),
        Candidate(
            "random_forest_leaf_20",
            rf,
            f"{rf_name}, min_samples_leaf 20",
            replace(forest, min_samples_leaf=20),
        ),
        Candidate(
            "xgboost_leaves_4_trees_100",
            xgb,
            f"{xgb_name}, max_leaves 4·n_estimators 100",
            replace(boost, max_leaves=4, n_estimators=100),
        ),
        Candidate(
            "xgboost_leaves_16_trees_300",
            xgb,
            f"{xgb_name}, max_leaves 16·n_estimators 300",
            replace(boost, max_leaves=16, n_estimators=300),
        ),
    )
    reseeded = tuple(
        Candidate(
            f"{model.value}_seed_{offset}",
            model,
            f"{MODEL_NAMES[model]}, 난수 시작값 {RANDOM_SEED + offset}",
            settings,
            RANDOM_SEED + offset,
        )
        for model, settings in ((rf, forest), (xgb, boost))
        for offset in (1, 2)
    )
    return changed + reseeded


@dataclass(frozen=True)
class Plan:
    """비교 한 번에 쓰는 설정. 기본값이 지시서의 설정이고, 시험에서만 작은 값으로 바꾼다."""

    forest: ForestSettings = FOREST
    boost: BoostSettings = BOOST

    @property
    def sensitivity(self) -> tuple[Candidate, ...]:
        return sensitivity_candidates(self.forest, self.boost)

    @property
    def base_candidates(self) -> tuple[Candidate, Candidate]:
        rf, xgb = ModelKey.RANDOM_FOREST, ModelKey.XGBOOST
        return (
            Candidate(rf.value, rf, MODEL_NAMES[rf], self.forest),
            Candidate(xgb.value, xgb, MODEL_NAMES[xgb], self.boost),
        )


# --- 채택 기준(미리 정함) -----------------------------------------------------------------------

ADOPTION_RULE: Final = (
    "1km 완충에서 상위 15%와 65%의 차이가 90% 범위까지 모두 0보다 크고, 3km와 5km 완충의 네 면적 "
    "가운데 90% 범위가 모두 0보다 작은 항목이 없으면 다음 버전의 후보로 삼는다."
)
ADOPTION_BUFFER_M: Final = REPRESENTATIVE_BUFFER_M
ADOPTION_AREA_PERCENTS: Final = (15, 65)
HARM_BUFFERS_M: Final = (3000, 5000)
