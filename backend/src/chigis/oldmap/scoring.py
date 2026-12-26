"""AI가 읽은 라벨과 견주기. 규칙은 결과를 보기 전에 정한 것이다(ADR-0012).

- 기호: 시험 창마다 40화소 칸 안에서(10화소 걸침 포함) 같은 종류끼리 하나씩 짝짓는다.
- 땅 쓰임: 시험 칸의 지도 종류와 라벨. 시 전체의 비율은 지도와 상관없이 무작위 칸의 라벨로 잰다.

비율은 0–1이며 90% 범위를 함께 낸다. 라벨을 AI가 읽었으므로 정확도라고 부르지 않는다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment

from chigis.oldmap.assets import CellLabel, Window
from chigis.oldmap.codes import CLASSES, COVERS, KINDS, SymbolId

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

Z_90: Final = 1.6448536269514722
BOOTSTRAP_RUNS: Final = 4000
BOOTSTRAP_SEED: Final = 20261224
MIN_CHANGE_CELLS: Final = 30
"""옛 쓰임의 칸이 이보다 적으면 지금의 비율을 적지 않는다."""
_CELL_PX: Final = 40
_WINDOW_CELLS: Final = 6
_EDGE_PX: Final = 6
"""창 가장자리에서 이 거리 안의 점은 세지 않는다."""
_REACH_PX: Final = 10

Ratio = tuple[float, float, float]
"""(값, 90% 범위의 아래 끝, 위 끝), 0–1."""
Cell = tuple[int, int]


def wilson(count: int, total: int) -> Ratio:
    if total <= 0:
        raise ValueError("비율을 낼 칸이 없습니다.")
    share = count / total
    center = (share + Z_90 * Z_90 / (2 * total)) / (1 + Z_90 * Z_90 / total)
    half = (
        Z_90
        * sqrt(share * (1 - share) / total + Z_90 * Z_90 / (4 * total * total))
        / (1 + Z_90 * Z_90 / total)
    )
    return share, center - half, center + half


def kappa(first: IntArray, second: IntArray) -> float:
    observed = float(np.mean(first == second))
    expected = float(sum(np.mean(first == c) * np.mean(second == c) for c in range(len(CLASSES))))
    if expected >= 1:  # 양쪽이 모두 한 종류뿐이면 우연과 견줄 수 없다.
        return float(observed >= 1)
    return (observed - expected) / (1 - expected)


# --- 기호 --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SymbolScore:
    labels: int
    """확실한 라벨의 수."""
    found: int
    """센 점의 수(짝 + 틀림)."""
    matched: int
    precision: Ratio
    recall: Ratio


def _reach(x: float, y: float) -> set[Cell]:
    """점(창 안 화소)에서 닿는 칸들."""

    def clamp(value: float) -> int:
        return min(max(int(value // _CELL_PX), 0), _WINDOW_CELLS - 1)

    offsets = (-_REACH_PX, 0, _REACH_PX)
    return {(clamp(x + dx), clamp(y + dy)) for dx in offsets for dy in offsets}


def window_counts(
    points: Sequence[tuple[float, float]], gold: Sequence[Cell], unsure: set[Cell]
) -> tuple[int, int]:
    """(짝의 수, 틀린 점의 수). 짝이 없어도 확실하지 않은 라벨에 닿으면 틀린 것으로 세지 않는다."""
    if not points:
        return 0, 0
    reach = [_reach(x, y) for x, y in points]
    table = np.array([[1.0 if cell in r else 0.0 for cell in gold] for r in reach])
    table = table.reshape(len(points), len(gold))
    matched: set[int] = set()
    if gold:
        rows, columns = linear_sum_assignment(-table)
        matched = {int(a) for a, b in zip(rows, columns, strict=True) if table[a, b] > 0}
    wrong = sum(1 for i, r in enumerate(reach) if i not in matched and not (r & unsure))
    return len(matched), wrong


def symbol_counts(
    found: Mapping[str, FloatArray],
    windows: Sequence[Window],
    limits: Mapping[SymbolId, float],
    half_px: int,
) -> dict[SymbolId, IntArray]:
    """종류마다 (창, [짝, 틀림, 라벨]). `found`는 도엽 ID → 찾은 기호(종류 번호, x, y, 확률)."""
    counts = {kind: np.zeros((len(windows), 3), dtype=np.int64) for kind in KINDS}
    for number, window in enumerate(windows):
        rows = found[window.sheet]
        inner = half_px - _EDGE_PX
        near = (np.abs(rows[:, 1] - window.x) < inner) & (np.abs(rows[:, 2] - window.y) < inner)
        points: dict[SymbolId, list[tuple[float, float]]] = {kind: [] for kind in KINDS}
        for kind_number, x, y, value in rows[near]:
            kind = KINDS[int(kind_number)]
            if value >= limits[kind]:
                points[kind].append((x - window.x + half_px, y - window.y + half_px))
        for kind in KINDS:
            gold = [(m.column, m.row) for m in window.marks if not m.unsure and m.kind == kind]
            unsure = {
                (m.column, m.row) for m in window.marks if m.unsure and m.kind in (None, kind)
            }
            matched, wrong = window_counts(points[kind], gold, unsure)
            counts[kind][number] = matched, wrong, len(gold)
    return counts


def symbol_score(per_window: IntArray) -> SymbolScore:
    """창별 (짝, 틀림, 라벨)의 합과 비율. 90% 범위는 창을 다시 뽑아 잰다."""
    matched, wrong, labels = (int(v) for v in per_window.sum(axis=0))
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    chosen = rng.integers(0, len(per_window), (BOOTSTRAP_RUNS, len(per_window)))
    sums = per_window[chosen].sum(axis=1)
    precision = sums[:, 0] / np.maximum(sums[:, 0] + sums[:, 1], 1)
    recall = sums[:, 0] / np.maximum(sums[:, 2], 1)
    low_p, high_p = np.percentile(precision, [5, 95])
    low_r, high_r = np.percentile(recall, [5, 95])
    return SymbolScore(
        labels=labels,
        found=matched + wrong,
        matched=matched,
        precision=(matched / max(matched + wrong, 1), float(low_p), float(high_p)),
        recall=(matched / max(labels, 1), float(low_r), float(high_r)),
    )


# --- 땅 쓰임 ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Agreement:
    cells: int
    matched: int
    share: Ratio
    kappa: float


@dataclass(frozen=True)
class LevelRow:
    level: int
    cells: int
    matched: int


@dataclass(frozen=True)
class ClassRow:
    labelled: int
    """라벨이 이 종류인 시험 칸."""
    shown: int
    """지도가 이 종류로 보인 시험 칸(읽은 칸)."""
    shown_matched: int


@dataclass(frozen=True, eq=False)
class CellTest:
    sure: Agreement
    known: Agreement
    terrain_only: Ratio
    most_common: Ratio
    unread: int
    matrix: tuple[tuple[int, ...], ...]
    """줄 = 라벨, 칸 = 지도, 차례는 `CLASSES`."""
    levels: tuple[LevelRow, ...]
    classes: tuple[ClassRow, ...]


def class_numbers(cells: Sequence[CellLabel]) -> IntArray:
    """라벨의 종류 번호. 모름은 −1."""
    return np.array(
        [-1 if c.label is None else CLASSES.index(c.label) for c in cells], dtype=np.int64
    )


def most_common_class(train: Sequence[CellLabel]) -> int:
    """무작위 학습 칸에서 가장 많은 종류(기준선). 같으면 차례가 앞선 것이다."""
    numbers = class_numbers(train)
    return int(np.argmax([(numbers == c).sum() for c in range(len(CLASSES))]))


def cell_test(
    classes: IntArray,
    levels: IntArray,
    test: Sequence[CellLabel],
    train: Sequence[CellLabel],
) -> CellTest:
    """`classes`와 `levels`는 시험 칸의 지도 종류와 단계(`test`와 같은 차례)."""
    labels = class_numbers(test)
    known = labels >= 0
    sure = known & np.array([c.certain for c in test], dtype=bool)
    baseline = np.array(
        [-1 if c.terrain_only is None else CLASSES.index(c.terrain_only) for c in test]
    )
    top = most_common_class(train)

    def agreement(mask: NDArray[np.bool_]) -> Agreement:
        matched = int((classes[mask] == labels[mask]).sum())
        total = int(mask.sum())
        return Agreement(total, matched, wilson(matched, total), kappa(classes[mask], labels[mask]))

    total = int(known.sum())
    matrix = tuple(
        tuple(int((known & (labels == a) & (classes == b)).sum()) for b in range(len(CLASSES)))
        for a in range(len(CLASSES))
    )
    level_rows = tuple(
        LevelRow(
            level,
            int((known & (levels == level)).sum()),
            int((known & (levels == level) & (classes == labels)).sum()),
        )
        for level in (1, 2, 3)
    )
    class_rows = tuple(
        ClassRow(
            labelled=int((labels == c).sum()),
            shown=int((known & (classes == c)).sum()),
            shown_matched=int((known & (classes == c) & (labels == c)).sum()),
        )
        for c in range(len(CLASSES))
    )
    return CellTest(
        sure=agreement(sure),
        known=agreement(known),
        terrain_only=wilson(int((baseline[known] == labels[known]).sum()), total),
        most_common=wilson(int((labels[known] == top).sum()), total),
        unread=int((~known).sum()),
        matrix=matrix,
        levels=level_rows,
        classes=class_rows,
    )


# --- 시 전체(무작위 칸) -------------------------------------------------------------------------


@dataclass(frozen=True)
class ClassShare:
    cells: int
    share: Ratio


@dataclass(frozen=True)
class NowRow:
    cells: int
    to: tuple[tuple[int, Ratio | None], ...]
    """지금의 땅(`COVERS` 차례)마다 (칸 수, 비율). 칸이 적으면 비율은 None."""


@dataclass(frozen=True)
class CitySample:
    cells: int
    read: int
    ambiguous: int
    old: tuple[ClassShare, ...]
    now: tuple[NowRow, ...]


def city_sample(cells: Sequence[CellLabel], now: IntArray) -> CitySample:
    """무작위로 고른 칸의 라벨과 그 칸의 지금의 땅(`cells`와 같은 차례)."""
    labels = class_numbers(cells)
    known = labels >= 0
    read = int(known.sum())
    old, later = [], []
    for c in range(len(CLASSES)):
        mask = known & (labels == c)
        count = int(mask.sum())
        old.append(ClassShare(count, wilson(count, read)))
        to = []
        for cover in range(len(COVERS)):
            became = int((now[mask] == cover).sum())
            to.append((became, wilson(became, count) if count >= MIN_CHANGE_CELLS else None))
        later.append(NowRow(count, tuple(to)))
    ambiguous = int(sum(1 for c in cells if c.label is not None and not c.certain))
    return CitySample(len(cells), read, ambiguous, tuple(old), tuple(later))
