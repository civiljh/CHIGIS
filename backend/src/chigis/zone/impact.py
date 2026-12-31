"""개발 조건에 따른 영향 (ADR-0006 "개발 조건에 따른 영향").

도형의 면적만 비교하는 가정 기반 계산이다. 훼손 가능성이나 매장 깊이는 다루지 않는다.
면적은 응답에 함께 보이는 값(분석한 육지와 등급표의 '높음' 이상 줄)으로 받는다. 그래야 응답의
면적과 범위를 화면의 숫자로 다시 계산할 수 있다.
"""

from dataclasses import dataclass

from chigis.display import display_measure
from chigis.zone.geometry import AREA_NOISE_M2
from chigis.zone.models import DevelopmentConditions, ExcavationRange, ImpactSummary


@dataclass(frozen=True)
class ImpactResult:
    summary: ImpactSummary
    # 입력한 굴착 면적이 분석한 육지보다 넓었을 때의 (입력값, 응답에 보이는 육지 면적).
    excess: tuple[float, float] | None


def avoidable_by_layout(high_risk_m2: float, minimum_m2: float) -> bool | None:
    """배치를 조정해 '높음' 이상 구간을 피할 수 있는지. 그런 구간이 없으면 `None`이다.

    `minimum_m2`는 '높음' 이상 구간에서 굴착될 수 있는 면적의 최소이며, 0.0으로 보이면 피할 수 있다.
    """
    if high_risk_m2 < AREA_NOISE_M2:
        return None
    return display_measure(minimum_m2) == 0.0


def assess_impact(
    conditions: DevelopmentConditions, *, land_m2: float, high_risk_m2: float
) -> ImpactResult:
    """굴착 예상 면적·부피와 '높음' 이상 구간에서 굴착될 수 있는 면적의 범위.

    `land_m2`는 응답의 구역 내부 면적, `high_risk_m2`는 등급표에서 '높음' 이상 줄에 보이는 면적의
    합이며 둘 다 0.1㎡ 단위의 값이다. 표에 0.0으로 보이면 '높음' 이상이 없는 것으로 다룬다.
    """
    building = conditions.building_area_m2
    infrastructure = conditions.infrastructure_area_m2
    assumed = building is None and infrastructure is None
    requested = (building or 0.0) + (infrastructure or 0.0)
    excess = (requested, land_m2) if not assumed and requested - land_m2 > AREA_NOISE_M2 else None

    excavation = land_m2 if assumed else min(requested, land_m2)
    below_high = land_m2 - high_risk_m2
    minimum = max(0.0, excavation - below_high)
    maximum = min(excavation, high_risk_m2)

    depth = conditions.excavation_depth_m
    summary = ImpactSummary(
        conditions=conditions,
        excavation_area_m2=display_measure(excavation),
        excavation_area_assumed=assumed,
        excavation_volume_m3=None if depth is None else display_measure(excavation * depth),
        high_risk_area_m2=display_measure(high_risk_m2),
        excavation_in_high_risk_m2=ExcavationRange(
            min=display_measure(minimum), max=display_measure(maximum)
        ),
        avoidable_by_layout=avoidable_by_layout(high_risk_m2, minimum),
    )
    return ImpactResult(summary=summary, excess=excess)
