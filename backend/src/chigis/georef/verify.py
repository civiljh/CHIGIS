"""새 확인 지점으로 시험판이 지금 방식보다 나은지 판정한다 (ADR-0009).

지점마다 지금 방식과 시험판이 놓은 자리에서 표고 자료의 봉우리까지의 거리를 잰다. 가까운 지점은
서로 비슷하므로 (시험판 − 지금)의 평균은 1,600화소 블록(도엽 포함)을 단위로 10,000번 복원 추출해
90% 범위를 구한다. 확인 지점 55곳의 범위가 모두 0보다 작을 때만 나아졌다고 한다. 그때도 오차의
90% 값이 줄지 않았으면, 크게 어긋난 곳까지 나아진 것은 아니라고 덧붙인다.
"""

from collections.abc import Mapping as MappingType
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.geo.crs import analysis_to_lonlat_array
from chigis.georef import corners, texts
from chigis.georef.summits import Summit
from chigis.georef.transforms import Mapping
from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]

DRAWS: Final = 10_000
SEED: Final = 20261224
_INTERVAL: Final = (5.0, 95.0)
_P90: Final = 90.0


@dataclass(frozen=True)
class Errors:
    median_m: float
    p90_m: float
    mean_m: float


@dataclass(frozen=True)
class Change:
    """(시험판 오차 − 지금 오차)의 평균과 90% 범위."""

    mean_m: float
    low_m: float
    high_m: float


@dataclass(frozen=True)
class Compared:
    points: int
    blocks: int
    now: Errors
    trial: Errors
    change: Change


@dataclass(frozen=True)
class Verdict:
    clear: Compared
    all: Compared
    better: bool
    statement: str
    note: str | None


@dataclass(frozen=True, eq=False)
class SummitErrors:
    """확인 지점마다의 자리와 오차. 순서는 주어진 지점 순서다."""

    sheet_numbers: IntArray
    pixels: FloatArray
    old: FloatArray
    """지금 방식으로 놓인 자리(경위도)."""
    target: FloatArray
    """표고 자료의 봉우리(경위도)."""
    printed_m: FloatArray
    clear: BoolArray
    now_m: FloatArray
    trial_m: FloatArray


def measure(
    sheets: Sequence[Sheet], summits: Sequence[Summit], trial: MappingType[str, Mapping]
) -> SummitErrors:
    """`trial`은 도엽 ID별 시험판 변환(화소 → m)이다."""
    numbers = {sheet.sheet_id: number for number, sheet in enumerate(sheets)}
    count = len(summits)
    pixels = np.array([s.pixel for s in summits], dtype=np.float64).reshape(count, 2)
    targets = np.array([s.target for s in summits], dtype=np.float64).reshape(count, 2)
    old = np.empty((count, 2))
    now = np.empty(count)
    moved = np.empty(count)
    for sheet in sheets:
        here = np.array([s.sheet_id == sheet.sheet_id for s in summits], dtype=bool)
        if not here.any():
            continue
        old[here] = corners.to_lonlat(sheet, pixels[here])
        now[here] = np.linalg.norm(corners.to_ground(sheet, pixels[here]) - targets[here], axis=1)
        moved[here] = np.linalg.norm(trial[sheet.sheet_id](pixels[here]) - targets[here], axis=1)
    lon, lat = analysis_to_lonlat_array(targets[:, 0], targets[:, 1])
    return SummitErrors(
        sheet_numbers=np.array([numbers[s.sheet_id] for s in summits], dtype=np.int64),
        pixels=pixels,
        old=old,
        target=np.column_stack([lon, lat]),
        printed_m=np.array([s.printed_m for s in summits], dtype=np.float64),
        clear=np.array([s.clear for s in summits], dtype=bool),
        now_m=now,
        trial_m=moved,
    )


def block_labels(sheet_numbers: IntArray, pixels: FloatArray, block_px: int) -> IntArray:
    """(도엽, x // block, y // block)마다의 번호. 번호는 그 순서로 정렬한 차례다."""
    keys = np.column_stack([sheet_numbers, np.floor_divide(pixels, block_px).astype(np.int64)])
    _, labels = np.unique(keys, axis=0, return_inverse=True)
    return np.asarray(labels.reshape(-1), dtype=np.int64)


def interval(change: FloatArray, labels: IntArray) -> tuple[float, float]:
    """블록을 복원 추출한 평균(뽑힌 블록의 모든 지점의 평균)의 5%·95% 분위수."""
    blocks = int(labels.max()) + 1
    sums = np.bincount(labels, weights=change, minlength=blocks)
    counts = np.bincount(labels, minlength=blocks)
    draws = np.random.default_rng(SEED).integers(0, blocks, size=(DRAWS, blocks))
    means = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    low, high = np.percentile(means, _INTERVAL)
    return float(low), float(high)


def _errors(values: FloatArray) -> Errors:
    return Errors(
        median_m=float(np.median(values)),
        p90_m=float(np.percentile(values, _P90)),
        mean_m=float(np.mean(values)),
    )


def compare(now: FloatArray, trial: FloatArray, labels: IntArray) -> Compared:
    """`labels`는 지점마다의 블록 번호(0부터 빈틈없이)다."""
    change = trial - now
    low, high = interval(change, labels)
    return Compared(
        points=len(change),
        blocks=int(labels.max()) + 1,
        now=_errors(now),
        trial=_errors(trial),
        change=Change(float(np.mean(change)), low, high),
    )


def _written(value: float) -> float:
    """문서에 적는 m 값(소수 1자리, -0.0은 0.0)."""
    return round(value, 1) + 0.0


def _meter(value: float) -> str:
    return f"{_written(value):.1f}"


def _sentence(template: str, compared: Compared) -> str:
    return template.format(
        points=compared.points,
        mean=_meter(compared.change.mean_m),
        low=_meter(compared.change.low_m),
        high=_meter(compared.change.high_m),
    )


def judge(clear: Compared, every: Compared) -> Verdict:
    """확인 지점 55곳(`clear`)의 90% 범위로 판정한다. 전체의 판정이 다르면 덧붙인다.

    나아졌다고 해도 55곳 오차의 90% 값이 (적는 값으로) 줄지 않았으면 판정 문장에 그 사실을 잇는다.
    """
    better = clear.change.high_m < 0
    note = None
    if better != (every.change.high_m < 0):
        note = _sentence(texts.NOTE_ALL_NOT_BETTER if better else texts.NOTE_ALL_BETTER, every)
    statement = _sentence(texts.STATEMENT_BETTER if better else texts.STATEMENT_NOT_BETTER, clear)
    if better and _written(clear.trial.p90_m) >= _written(clear.now.p90_m):
        statement += texts.STATEMENT_P90_NOT_REDUCED.format(
            now=_meter(clear.now.p90_m), trial=_meter(clear.trial.p90_m)
        )
    return Verdict(clear=clear, all=every, better=better, statement=statement, note=note)


def verify(errors: SummitErrors, block_px: int) -> Verdict:
    def compared(chosen: BoolArray) -> Compared:
        labels = block_labels(errors.sheet_numbers[chosen], errors.pixels[chosen], block_px)
        return compare(errors.now_m[chosen], errors.trial_m[chosen], labels)

    return judge(compared(errors.clear), compared(np.ones(len(errors.clear), dtype=bool)))
