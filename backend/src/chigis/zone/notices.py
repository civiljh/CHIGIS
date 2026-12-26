"""결과를 읽을 때 주의할 점(`warnings`, docs/API.md 6장). 표의 순서로 만든다.

파일 이름이 표준 모듈 `warnings`와 겹치지 않게 `notices`라고 부른다.
"""

from typing import Final

from chigis.display import display_measure
from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.zone import texts
from chigis.zone.geometry import AREA_NOISE_M2
from chigis.zone.models import WarningCode, ZoneWarning
from chigis.zone.texts import ZoneTexts

CELL_AREA_M2: Final = float(DEFAULT_CELL_SIZE**2)
# 분석에서 빠진 면적이 이보다 넓으면 알린다(면적 합의 허용 오차와 같다).
PARTLY_THRESHOLD_M2: Final = 1.0
FAR_FROM_SITES_M: Final = 3000.0


def _warning(code: WarningCode, message: str) -> ZoneWarning:
    return ZoneWarning(code=code, message=message)


def _outside_tenths(zone_area_m2: float, analyzed_m2: float, water_m2: float) -> int:
    """구역 가운데 분석 범위 밖의 비율(0.1% 단위의 정수).

    화면은 분석한 비율을 응답의 면적으로 구해 버려 적는다. 같은 값(0.1㎡)으로 분석한 땅과 수면의
    비율을 버려 1000에서 빼면, 수면이 없을 때 두 비율의 합이 언제나 100.0이 된다.
    """
    zone, analyzed, water = (
        round(display_measure(value) * 10) for value in (zone_area_m2, analyzed_m2, water_m2)
    )
    return 1000 - (analyzed + water) * 1000 // zone


def build_warnings(
    *,
    zone_area_m2: float,
    analyzed_m2: float,
    water_m2: float,
    outside_m2: float,
    excess: tuple[float, float] | None,
    nearest_distance_m: float | None,
    wording: ZoneTexts = texts,
) -> list[ZoneWarning]:
    """면적과 거리는 반올림하기 전 값이다. `excess`는 (입력한 굴착 면적, 응답의 분석 면적)이다.

    문장에 쓰는 면적과 비율은 응답에 실리는 값에서 구한다.
    """
    result = []
    # 표시하면 10,000.0㎡가 되는 면적은 한 칸보다 작다고 하지 않는다.
    if zone_area_m2 < CELL_AREA_M2 - AREA_NOISE_M2:
        result.append(_warning("zone_smaller_than_cell", wording.warning_smaller_than_cell()))
    if water_m2 > PARTLY_THRESHOLD_M2:
        result.append(_warning("zone_partly_water", wording.warning_partly_water(water_m2)))
    if outside_m2 > PARTLY_THRESHOLD_M2:
        percent = _outside_tenths(zone_area_m2, analyzed_m2, water_m2) / 10
        result.append(
            _warning(
                "zone_partly_outside", wording.warning_partly_outside(outside_m2, percent=percent)
            )
        )
    if excess is not None:
        requested, land = excess
        result.append(
            _warning(
                "excavation_exceeds_zone",
                wording.warning_excavation_exceeds(requested_m2=requested, land_m2=land),
            )
        )
    # 지정유산이 하나도 없으면 3km 안에도 없다.
    if nearest_distance_m is None or nearest_distance_m > FAR_FROM_SITES_M:
        result.append(_warning("far_from_known_sites", wording.FAR_FROM_KNOWN_SITES_MESSAGE))
    return result
