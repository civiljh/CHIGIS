"""연도별 지수와 통계. 파일을 읽거나 쓰지 않는 순수 함수다.

어느 해의 지수는 그해까지 지정된 유산만 남기고 지금의 계산식(`type_parts` → `combine`)을 그대로
돌린 종합 점수다. 두 해의 차이는 타일과 같이 소수점 아래를 버린 정수 점수로 센다.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from chigis.risk.heritage_types import TYPE_NAMES, TYPE_ORDER, HeritageType
from chigis.risk.levels import LEVEL_COUNT, LEVEL_LABELS, RISK, classes, levels_of, to_stored_score
from chigis.risk.params import MIN_SAMPLE_FOR_ENVIRONMENT
from chigis.risk.percentile import percentile_rank
from chigis.risk.score import ScoringData, combine, overall_score, type_parts
from chigis.timeline.result import (
    ChangeClassId,
    TimelineAdded,
    TimelineAgainstOfficial,
    TimelineCaptured,
    TimelineChange,
    TimelineChangeClass,
    TimelineKnown,
    TimelineKnownType,
    TimelineLater,
    TimelineLaterApartGroup,
    TimelineLaterGroup,
    TimelineLevel,
    TimelineSettled,
    TimelineSettledLevel,
    TimelineTypeCount,
)

YEARS: Final = (1965, 1975, 1985, 1995, 2005, 2015, 2026)
OFFICIAL_YEAR: Final = YEARS[-1]
SETTLED_YEARS: Final = (1985, 1995, 2005, 2015)
"""시가지 자료(1985–2015)를 견주는 기준 해."""
PIXELS_PER_CELL: Final = 100
"""100m 격자 하나의 10m 화소 수."""
_PIXELS_PER_KM2: Final = 10_000

CHANGE_CLASSES: Final[tuple[tuple[ChangeClassId, str, int, int], ...]] = (
    ("up_large", "많이 올라감", 15, 100),
    ("up", "올라감", 5, 14),
    ("similar", "비슷함", -4, 4),
    ("down", "내려감", -14, -5),
    ("down_large", "많이 내려감", -100, -15),
)
"""(id, 이름, 최소, 최대). 값은 고른 해 − 견줄 해의 정수 점수 차이이며 양 끝을 포함한다."""

BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
Float32Array = NDArray[np.float32]


def level_entries() -> list[TimelineLevel]:
    """위험도 등급의 경계. `meta`의 위험도 등급과 같은 값이다."""
    return [
        TimelineLevel.model_validate(
            {
                "level": entry["level"],
                "name": entry["label"],
                "min": entry["min"],
                "max": entry["max"],
            }
        )
        for entry in classes(RISK)
    ]


def change_class_entries() -> list[TimelineChangeClass]:
    return [
        TimelineChangeClass(id=key, name=name, min=low, max=high)
        for key, name, low, high in CHANGE_CLASSES
    ]


def known_mask(site_years: IntArray, year: int) -> BoolArray:
    """그해까지 지정된 유산. 지정 연도를 모르면(-1) 어느 해에도 없다."""
    return np.asarray((site_years >= 0) & (site_years <= year), dtype=np.bool_)


def year_scores(data: ScoringData, known: BoolArray) -> Float32Array:
    """`known`인 유산만으로 계산한 종합 점수(저장 형식 float32)."""
    parts = type_parts(data, known.astype(np.float64))
    return to_stored_score(overall_score(combine(parts)))


def _count(types: Sequence[HeritageType], chosen: BoolArray, kind: HeritageType) -> int:
    return sum(1 for item, keep in zip(types, chosen, strict=True) if keep and item == kind)


def known_summary(types: Sequence[HeritageType], known: BoolArray) -> TimelineKnown:
    by_type = []
    for kind in TYPE_ORDER:
        count = _count(types, known, kind)
        by_type.append(
            TimelineKnownType(
                type=kind.value,
                name=TYPE_NAMES[kind],
                count=count,
                few=count < MIN_SAMPLE_FOR_ENVIRONMENT,
            )
        )
    return TimelineKnown(total=int(known.sum()), by_type=by_type)


def added_summary(types: Sequence[HeritageType], added: BoolArray) -> TimelineAdded:
    return TimelineAdded(
        total=int(added.sum()),
        by_type=[
            TimelineTypeCount(
                type=kind.value, name=TYPE_NAMES[kind], count=_count(types, added, kind)
            )
            for kind in TYPE_ORDER
        ],
    )


def change_counts(current: NDArray[np.int32], earlier: NDArray[np.int32]) -> list[int]:
    """`CHANGE_CLASSES` 순서의 칸 수."""
    difference = current.astype(np.int64) - earlier.astype(np.int64)
    return [
        int(((difference >= low) & (difference <= high)).sum())
        for _, _, low, high in CHANGE_CLASSES
    ]


def changes_from(
    year: int, integer_scores: Mapping[int, NDArray[np.int32]]
) -> list[TimelineChange]:
    """앞선 기준 해마다 하나씩, 가까운 해부터."""
    earlier = sorted((other for other in integer_scores if other < year), reverse=True)
    return [
        TimelineChange(
            from_year=other, counts=change_counts(integer_scores[year], integer_scores[other])
        )
        for other in earlier
    ]


def against_official(scores: Float32Array, official: Float32Array) -> TimelineAgainstOfficial:
    """그해의 점수와 지금 점수를 견준다. 등급은 저장 형식의 점수로 나눈다."""
    ours, theirs = percentile_rank(scores), percentile_rank(official)
    correlation = None
    if np.ptp(ours) > 0 and np.ptp(theirs) > 0:
        correlation = round(float(np.corrcoef(ours, theirs)[0, 1]), 4)
    matrix = np.zeros((LEVEL_COUNT, LEVEL_COUNT), dtype=np.int64)
    rows = levels_of(scores, RISK.bounds) - 1
    columns = levels_of(official, RISK.bounds) - 1
    np.add.at(matrix, (rows, columns), 1)
    return TimelineAgainstOfficial(
        rank_correlation=correlation,
        same_level_cells=int(np.trace(matrix)),
        matrix=matrix.tolist(),
    )


def later_summary(found: Mapping[str, Any]) -> TimelineLater:
    """`year_test`의 결과에서 지금 방식(`full`)의 값만 옮긴다."""

    def captured(group: Mapping[str, Any]) -> list[TimelineCaptured]:
        return [TimelineCaptured.model_validate(entry) for entry in group["full"]]

    later, apart = found["later"], found["later_apart"]
    return TimelineLater(
        later=TimelineLaterGroup(
            site_count=later["site_count"],
            block_count=later["block_count"],
            captured=captured(later),
        ),
        later_apart=TimelineLaterApartGroup(
            min_distance_m=apart["min_distance_m"],
            site_count=apart["site_count"],
            block_count=apart["block_count"],
            captured=captured(apart),
        ),
    )


def settled_summary(pixels: IntArray, official_levels: NDArray[np.int8]) -> TimelineSettled:
    """격자마다 시가지 화소 수(0–100)를 모두, 지금의 위험도 등급별로 합친다.

    넓이는 화소(10m × 10m) 수로 센다.
    """
    by_level = []
    for level, name in enumerate(LEVEL_LABELS, start=1):
        chosen = official_levels == level
        cells, settled = int(chosen.sum()), int(pixels[chosen].sum())
        by_level.append(
            TimelineSettledLevel(
                level=level,
                name=name,
                cells=cells,
                settled_km2=round(settled / _PIXELS_PER_KM2, 4),
                share_percent=_percent(settled, cells),
            )
        )
    total = int(pixels.sum())
    share = _percent(total, pixels.size)
    return TimelineSettled(
        area_km2=round(total / _PIXELS_PER_KM2, 4),
        share_percent=0.0 if share is None else share,
        by_level=by_level,
    )


def _percent(pixels: int, cells: int) -> float | None:
    """`cells`칸의 화소 가운데 `pixels`개의 비율(%)."""
    if cells == 0:
        return None
    return round(100 * pixels / (cells * PIXELS_PER_CELL), 2)
