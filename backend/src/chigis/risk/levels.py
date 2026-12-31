"""세 지표의 등급 정의와 점수 → 등급 변환.

경계값은 위 등급에 속한다. 등급은 **float32로 저장하는 값**으로 나눈다. float64 값이 84.99999여도
float32로 저장하면 85.0이 되어 서버와 타일이 같은 값으로 등급을 나누지 못하기 때문이다.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis import region

LEVEL_LABELS: Final = ("매우 낮음", "낮음", "보통", "높음", "매우 높음")
LEVEL_COUNT: Final = len(LEVEL_LABELS)
SCORE_MAX: Final = 100.0


@dataclass(frozen=True)
class Metric:
    """위험도·신뢰도·불확실성 중 하나."""

    key: str
    name: str
    description_template: str
    """설명. `{city}` 자리에는 지금 도시의 이름이 들어간다."""
    bounds: tuple[float, float, float, float]
    column: str
    level_column: str

    @property
    def description(self) -> str:
        return self.description_template.replace("{city}", region.current().names.ko)


RISK: Final = Metric(
    key="risk",
    name="종합 위험도",
    description_template="{city} 안에서 문화유산 관련 신호가 강한 순서. 발견 확률이 아니다.",
    bounds=(35.0, 65.0, 85.0, 95.0),
    column="risk_score",
    level_column="risk_level",
)
CONFIDENCE: Final = Metric(
    key="confidence",
    name="데이터 신뢰도",
    description_template="입력 자료의 품질과 비교할 근거의 충분함. 위험도와 따로 계산한다.",
    bounds=(20.0, 40.0, 60.0, 80.0),
    column="data_confidence",
    level_column="confidence_level",
)
UNCERTAINTY: Final = Metric(
    key="uncertainty",
    name="예측 불확실성",
    description_template=(
        "모형의 가정을 바꿔 다시 계산했을 때 종합 위험도 순위가 흔들리는 폭"
        "(상위 10%와 하위 10%의 차이). 자료에 없는 유산으로 생기는 불확실성은 담지 못한다."
    ),
    bounds=(5.0, 10.0, 20.0, 30.0),
    column="prediction_uncertainty",
    level_column="uncertainty_level",
)
METRICS: Final = (RISK, CONFIDENCE, UNCERTAINTY)


def to_stored_score(values: NDArray[np.float64]) -> NDArray[np.float32]:
    """parquet에 저장하는 형식(float32)으로 바꾼다. 등급은 이 값으로 나눈다."""
    return values.astype(np.float32)


def levels_of(scores: NDArray[np.float32], bounds: tuple[float, ...]) -> NDArray[np.int8]:
    """점수를 1(매우 낮음)–5(매우 높음)로 나눈다. 경계값은 위 등급이다."""
    counts = np.searchsorted(np.asarray(bounds, dtype=np.float64), scores, side="right")
    return (counts + 1).astype(np.int8)


def level_of(score: float, bounds: tuple[float, ...]) -> int:
    """점수 하나의 등급."""
    return int(np.searchsorted(np.asarray(bounds, dtype=np.float64), score, side="right")) + 1


def classes(metric: Metric) -> list[dict[str, object]]:
    """API 문서의 `metrics[].classes` 형식. 마지막 등급의 max는 100이다."""
    edges = (0.0, *metric.bounds, SCORE_MAX)
    return [
        {
            "level": index + 1,
            "label": LEVEL_LABELS[index],
            "min": edges[index],
            "max": edges[index + 1],
        }
        for index in range(LEVEL_COUNT)
    ]
