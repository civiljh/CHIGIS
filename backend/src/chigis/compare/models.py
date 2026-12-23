"""모델 학습과 격자 값. 두 패키지는 여기서만, 실행할 때 가져온다.

모델 안의 스레드는 작업 수(`--jobs`)와 관계없이 1개다. XGBoost는 스레드 수가 달라지면 분할이
달라질 수 있어, 나누는 일은 블록 단위 프로세스로만 한다(`evaluate`).

값(`predict_proba`의 유산 쪽 열)은 확률로 읽지 않는다. 순서만 쓰려고 육지 격자 안의 백분위로
바꾼다.
"""

from importlib import import_module
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.compare.errors import MissingPackagesError
from chigis.compare.params import (
    SCORE_DECIMALS,
    BoostSettings,
    ForestSettings,
)
from chigis.compare.sampling import Training
from chigis.risk.percentile import percentile_rank

FloatArray = NDArray[np.float64]

INSTALL_HINT: Final = "backend 폴더에서 `uv sync`를 실행해 scikit-learn과 xgboost-cpu를 설치하세요."
_MODULES: Final = ("sklearn", "sklearn.ensemble", "xgboost")


def require_packages() -> dict[str, str]:
    """두 패키지를 가져올 수 있는지 확인하고 버전을 돌려준다. 없으면 `MissingPackagesError`."""
    try:
        modules = {name: import_module(name) for name in _MODULES}
    except ImportError as error:
        raise MissingPackagesError(
            f"모델 비교에 필요한 패키지를 가져올 수 없습니다({error}). {INSTALL_HINT}"
        ) from error
    return {
        "scikit-learn": str(modules["sklearn"].__version__),
        "xgboost": str(modules["xgboost"].__version__),
        "numpy": np.__version__,
    }


def ranked(values: NDArray[np.floating]) -> FloatArray:
    """모델 값(또는 두 모델 백분위의 평균)을 육지 격자 안의 백분위로 바꾼다."""
    rounded = np.round(np.asarray(values, dtype=np.float64), SCORE_DECIMALS)
    return percentile_rank(rounded)


def forest_values(
    inputs: FloatArray,
    training: Training,
    settings: ForestSettings,
    site_count: int,
    random_state: int,
) -> FloatArray:
    """랜덤 포레스트를 학습해 모든 육지 격자의 값을 구한다."""
    from sklearn.ensemble import RandomForestClassifier

    model = RandomForestClassifier(
        n_estimators=settings.n_estimators,
        min_samples_leaf=settings.min_samples_leaf,
        max_features=settings.max_features,
        max_samples=max(settings.max_samples_floor, settings.max_samples_per_site * site_count),
        bootstrap=True,
        random_state=random_state,
        n_jobs=1,
    )
    model.fit(inputs[training.rows], training.is_heritage, sample_weight=training.weight)
    # 두 번째 열이 유산(True) 쪽이다. 학습 자료에는 언제나 두 쪽이 다 있다.
    return np.asarray(model.predict_proba(inputs)[:, 1], dtype=np.float64)


def boost_values(
    inputs: FloatArray, training: Training, settings: BoostSettings, random_state: int
) -> FloatArray:
    """XGBoost를 학습해 모든 육지 격자의 값을 구한다."""
    from xgboost import XGBClassifier

    model = XGBClassifier(
        n_estimators=settings.n_estimators,
        learning_rate=settings.learning_rate,
        tree_method=settings.tree_method,
        grow_policy=settings.grow_policy,
        max_leaves=settings.max_leaves,
        max_depth=settings.max_depth,
        min_child_weight=settings.min_child_weight,
        reg_lambda=settings.reg_lambda,
        subsample=settings.subsample,
        colsample_bytree=settings.colsample_bytree,
        random_state=random_state,
        n_jobs=1,
    )
    model.fit(
        inputs[training.rows],
        training.is_heritage.astype(np.int64),
        sample_weight=training.weight,
    )
    return np.asarray(model.predict_proba(inputs)[:, 1], dtype=np.float64)
