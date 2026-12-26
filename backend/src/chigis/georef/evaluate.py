"""블록을 하나씩 빼는 교차검증과 어긋남의 요약.

도엽의 화소 블록(1,600)을 하나 빼고, 뺀 블록의 기준점에서 800화소 안의 기준점도 빼고 맞춘 뒤 뺀
블록에서 어긋남을 잰다. 남은 점이 12곳보다 적은 블록은 모든 변환에서 건너뛴다. 어느 변환을
건너뛰지 않은 블록에서 맞출 수 없으면, 다른 변환과 같은 점에서 잰 값이 아니므로 그 변환의 값은
없다(None).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.georef.settings import GeorefSettings
from chigis.georef.transforms import FITTED, TRANSFORMS, FitError, TransformId, fit

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

_P90: Final = 90.0


@dataclass(frozen=True)
class Stats:
    points: int
    median_m: float
    p90_m: float
    rmse_m: float


@dataclass(frozen=True, eq=False)
class CrossValidation:
    """한 도엽의 교차검증."""

    evaluated: BoolArray
    """블록을 건너뛰지 않은 점."""
    residuals: Mapping[TransformId, FloatArray]
    """변환마다 (놓인 자리 − 맞춘 자리)(N, 2). 건너뛰었거나 맞추지 못한 점은 NaN."""
    failed: frozenset[TransformId]
    """건너뛰지 않은 블록 가운데 맞추지 못한 곳이 있는 변환."""


def _near(points: FloatArray, others: FloatArray, limit: float) -> BoolArray:
    """`points`마다 `others` 가운데 거리가 `limit` 이하인 것이 있는지."""
    delta = points[:, None, :] - others[None, :, :]
    return np.asarray((np.hypot(delta[..., 0], delta[..., 1]) <= limit).any(axis=1), dtype=bool)


def cross_validate(
    pixels: FloatArray, current: FloatArray, target: FloatArray, settings: GeorefSettings
) -> CrossValidation:
    """`pixels`(N, 2)는 소수 1자리로 맞춘 화소, `current`는 지금 방식, `target`은 맞춘 자리(m)다."""
    count = len(pixels)
    residuals = {kind: np.full((count, 2), np.nan) for kind in TRANSFORMS}
    evaluated = np.zeros(count, dtype=bool)
    failed: set[TransformId] = set()
    blocks = np.floor_divide(pixels, settings.block_px).astype(np.int64)
    for block in np.unique(blocks, axis=0) if count else []:
        test = np.all(blocks == block, axis=1)
        train = ~test & ~_near(pixels, pixels[test], settings.exclusion_px)
        if int(train.sum()) < settings.min_train:
            continue
        evaluated |= test
        residuals["corners"][test] = current[test] - target[test]
        for kind in FITTED:
            try:
                mapping = fit(kind, pixels[train], target[train])
                residuals[kind][test] = mapping(pixels[test]) - target[test]
            except FitError:
                failed.add(kind)
    return CrossValidation(evaluated, residuals, frozenset(failed))


def summarize(residuals: FloatArray) -> Stats | None:
    """어긋남 (M, 2)의 크기 요약. 점이 없으면 None."""
    if len(residuals) == 0:
        return None
    distance = np.hypot(residuals[:, 0], residuals[:, 1])
    return Stats(
        points=len(distance),
        median_m=float(np.median(distance)),
        p90_m=float(np.percentile(distance, _P90)),
        rmse_m=float(np.sqrt(np.mean(distance**2))),
    )


def sheet_stats(result: CrossValidation, kind: TransformId) -> Stats | None:
    if kind in result.failed:
        return None
    return summarize(result.residuals[kind][result.evaluated])


def pooled_stats(results: Sequence[CrossValidation], kind: TransformId) -> Stats | None:
    """모든 도엽의 점을 합친 요약. 어느 도엽에서 맞추지 못했으면 None."""
    if any(kind in result.failed for result in results):
        return None
    parts = [result.residuals[kind][result.evaluated] for result in results]
    return summarize(np.concatenate(parts)) if parts else None


def smallest_median(
    stats: Mapping[TransformId, Stats | None], kinds: Sequence[TransformId]
) -> TransformId | None:
    """`kinds` 가운데 교차검증 중앙값이 가장 작은 변환. 잴 수 있는 것이 없으면 None."""
    medians = [(entry.median_m, kind) for kind in kinds if (entry := stats.get(kind)) is not None]
    if not medians:
        return None
    best = min(median for median, _ in medians)
    return next(kind for median, kind in medians if median == best)
