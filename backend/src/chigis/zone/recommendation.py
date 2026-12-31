"""조사 우선순위 의견 (ADR-0006 "조사 우선순위 의견"). 위에서부터 먼저 맞는 한 줄을 쓴다.

비율의 분모는 구역에서 분석한 육지다(수면과 경계 밖은 뺀다). 등급표가 문장과 함께 보이므로
문장의 비율은 표에 보이는 값(소수 첫째 자리, 합이 100.0)을 더한 것이고, 기준에 닿았는지도 그
값으로 판정한다. 부동소수점 오차가 끼지 않게 0.1% 단위의 정수로 더하고 비교한다.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Final

from chigis.zone import texts
from chigis.zone.context import MetricKey
from chigis.zone.geometry import AREA_NOISE_M2
from chigis.zone.heritage import SiteRef
from chigis.zone.models import ClassArea, ClassDefinition, Recommendation, RecommendationKey
from chigis.zone.texts import ZoneTexts

HIGH_PERCENT: Final = 25  # '높음' 이상이 이 비율 이상
MIDDLE_PERCENT: Final = 50  # '보통' 이상이 이 비율 이상
WEAK_PERCENT: Final = 50  # 자료가 부족한 면적이 이 비율을 넘음
_TENTHS: Final = 10

# 의견이 말하는 등급의 번호(1–5). 이름은 `classes`에서 가져온다.
HIGH_LEVEL: Final = 4  # '높음'
MIDDLE_LEVEL: Final = 3  # '보통'
LOW_CONFIDENCE_LEVEL: Final = 2  # 신뢰도 '낮음' 이하
HIGH_UNCERTAINTY_LEVEL: Final = 4  # 불확실성 '높음' 이상

# 의견의 종류. 위의 것일수록 먼저 쓴다(개발 대안은 구역들의 의견 가운데 앞선 것을 쓴다).
PRIORITY: Final[tuple[RecommendationKey, ...]] = (
    "consult_first",
    "onsite_review_first",
    "onsite_review_with_layout",
    "no_strong_signal",
)


def _label(classes: Sequence[ClassDefinition], level: int) -> str:
    return classes[level - 1].label


def _shown_tenths(rows: Iterable[ClassArea]) -> int:
    """등급표의 줄에 보이는 비율을 더한다(0.1% 단위의 정수)."""
    return sum(round(row.percent * _TENTHS) for row in rows)


def high_risk_percent(risk_classes: Sequence[ClassArea]) -> float:
    """등급표에서 '높음' 이상인 줄의 비율 합(소수 첫째 자리). 의견의 25% 기준도 이 값으로 본다."""
    return _shown_tenths(row for row in risk_classes if row.level >= HIGH_LEVEL) / _TENTHS


def weak_rows_tenths(
    *,
    weak_m2: float,
    low_confidence_m2: float,
    high_uncertainty_m2: float,
    confidence: Sequence[ClassArea],
    uncertainty: Sequence[ClassArea],
) -> int | None:
    """자료가 부족한 면적과 같은 값이 등급표에 있으면 그 줄들의 비율 합(0.1% 단위).

    한 조건이 다른 조건을 모두 품으면, 둘 중 하나라도 해당하는 면적은 넓은 쪽 표의 줄을 더한
    것과 같다. 두 조건이 일부만 겹치면 어느 표에도 같은 값이 없어 `None`이다.
    """
    if weak_m2 - low_confidence_m2 < AREA_NOISE_M2:
        return _shown_tenths(row for row in confidence if row.level <= LOW_CONFIDENCE_LEVEL)
    if weak_m2 - high_uncertainty_m2 < AREA_NOISE_M2:
        return _shown_tenths(row for row in uncertainty if row.level >= HIGH_UNCERTAINTY_LEVEL)
    return None


def recommend(
    *,
    overlapping: Sequence[SiteRef],
    risk_classes: Sequence[ClassArea],
    analyzed_m2: float,
    weak_m2: float,
    weak_rows: int | None,
    classes: Mapping[MetricKey, Sequence[ClassDefinition]],
    wording: ZoneTexts = texts,
) -> Recommendation:
    """`risk_classes`는 응답에 싣는 구역 내부의 위험도 등급표다.

    `analyzed_m2`는 분석한 육지, `weak_m2`는 그 가운데 신뢰도가 '낮음' 이하이거나 불확실성이
    '높음' 이상인 면적이다(겹치는 면적은 한 번만 센다). `weak_rows`는 `weak_rows_tenths`의 값이다.
    """
    risk = classes["risk"]
    high = _shown_tenths(row for row in risk_classes if row.level >= HIGH_LEVEL)
    middle = _shown_tenths(row for row in risk_classes if row.level >= MIDDLE_LEVEL)
    key: RecommendationKey
    note: str
    if overlapping:
        key = "consult_first"
        listing = wording.format_heritage_list([(s.name, s.designation) for s in overlapping])
        note = wording.recommendation_note_consult(listing)
    elif high >= HIGH_PERCENT * _TENTHS:
        key = "onsite_review_first"
        note = wording.recommendation_note_high(_label(risk, HIGH_LEVEL), high / _TENTHS)
    elif middle >= MIDDLE_PERCENT * _TENTHS:
        key = "onsite_review_with_layout"
        note = wording.recommendation_note_middle(_label(risk, MIDDLE_LEVEL), middle / _TENTHS)
    else:
        key = "no_strong_signal"
        note = wording.recommendation_note_none(
            _label(risk, HIGH_LEVEL), high / _TENTHS, _label(risk, MIDDLE_LEVEL), middle / _TENTHS
        )

    notes = [note]
    # "절반을 넘으면": 표에 같은 값이 있으면 그 값으로, 없으면 면적 합의 실수 오차만 빼고 비교한다.
    if weak_rows is None:
        weak = weak_m2 / analyzed_m2 * 100
        more_than_half = round(weak, 5) > WEAK_PERCENT
    else:
        weak = weak_rows / _TENTHS
        more_than_half = weak_rows > WEAK_PERCENT * _TENTHS
    if more_than_half:
        notes.append(
            wording.recommendation_note_weak_data(
                _label(classes["confidence"], LOW_CONFIDENCE_LEVEL),
                _label(classes["uncertainty"], HIGH_UNCERTAINTY_LEVEL),
                weak,
            )
        )
    return Recommendation(key=key, text=wording.RECOMMENDATION_TEXTS[key], notes=notes)
