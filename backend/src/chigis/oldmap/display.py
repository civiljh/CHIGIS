"""결과에 따라 보일 것과 숨길 것. 시험을 채점하기 전에 정한 규칙이다(ADR-0012 9, PROTOCOL).

1. 땅 쓰임 지도: 읽은 칸 모두의 비율의 90% 아래 끝이 두 기준선보다 모두 높아야 보인다.
2. 확실함 세 단계: 읽은 칸의 비율이 낮음 < 보통 < 높음이어야 보인다. 아니면 변화 지도도 없다.
3. 낮음의 비율이 50%보다 낮으면 그 칸의 종류를 칠하지 않는다.
4. 시험 칸이 15곳 이상인 종류에서 그 종류로 보인 칸의 비율이 50%보다 낮으면 '자주 틀림',
   15곳보다 적으면 '판단하기 어려움'이다.
5. 기호 점: 확실한 라벨 30개 이상, 맞은 비율 70% 이상, 찾은 비율 50% 이상인 종류만 보인다.

화면에 있는 형식으로 나타낼 수 없는 경우(1·2·3이 깨지거나 보일 기호가 없음)에는 결과를 만들지
않는다(`check_publishable`).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from chigis.oldmap.codes import CLASSES, KINDS, ClassId, SymbolId
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.scoring import CellTest, SymbolScore

MIN_TEST_CELLS: Final = 15
MIN_CLASS_SHARE: Final = 0.5
MIN_LOW_SHARE: Final = 0.5
MIN_SYMBOL_LABELS: Final = 30
MIN_PRECISION: Final = 0.7
MIN_RECALL: Final = 0.5


@dataclass(frozen=True)
class Display:
    map_shown: bool
    levels_shown: bool
    low_readable: bool
    few_tests: frozenset[ClassId]
    often_wrong: tuple[ClassId, ...]
    shown_symbols: frozenset[SymbolId]


def map_shown(test: CellTest) -> bool:
    lower = test.known.share[1]
    return lower > test.terrain_only[0] and lower > test.most_common[0]


def levels_shown(test: CellTest) -> bool:
    if any(row.cells == 0 for row in test.levels):
        return False
    low, middle, high = (row.matched / row.cells for row in test.levels)
    return low < middle < high


def low_readable(test: CellTest) -> bool:
    low = test.levels[0]
    return low.cells > 0 and low.matched / low.cells >= MIN_LOW_SHARE


def few_tests(test: CellTest) -> frozenset[ClassId]:
    return frozenset(
        c for c, row in zip(CLASSES, test.classes, strict=True) if row.labelled < MIN_TEST_CELLS
    )


def often_wrong(test: CellTest) -> tuple[ClassId, ...]:
    return tuple(
        c
        for c, row in zip(CLASSES, test.classes, strict=True)
        if row.labelled >= MIN_TEST_CELLS
        and row.shown > 0
        and row.shown_matched / row.shown < MIN_CLASS_SHARE
    )


def symbol_shown(score: SymbolScore) -> bool:
    return (
        score.labels >= MIN_SYMBOL_LABELS
        and score.precision[0] >= MIN_PRECISION
        and score.recall[0] >= MIN_RECALL
    )


def decide(test: CellTest, symbols: Mapping[SymbolId, SymbolScore]) -> Display:
    return Display(
        map_shown=map_shown(test),
        levels_shown=levels_shown(test),
        low_readable=low_readable(test),
        few_tests=few_tests(test),
        often_wrong=often_wrong(test),
        shown_symbols=frozenset(kind for kind in KINDS if symbol_shown(symbols[kind])),
    )


def check_publishable(display: Display) -> None:
    """결과 형식(docs/API.md 10장)에는 지도·단계·낮음 칸을 숨기는 자리가 없다. 그런 결과는
    만들지 않고 까닭을 알린다."""
    reasons = []
    if not display.map_shown:
        reasons.append(
            "읽은 칸의 비율이 두 기준선보다 뚜렷이 높지 않아 땅 쓰임 지도를 보일 수 없습니다"
        )
    if not display.levels_shown:
        reasons.append("확실함의 세 단계가 시험에서 차례대로 맞지 않습니다")
    if not display.low_readable:
        reasons.append("확실함이 낮은 칸의 비율이 절반에 못 미칩니다")
    if not display.shown_symbols:
        reasons.append("점으로 보일 기호가 없습니다")
    if reasons:
        raise OldmapError(
            f"{'. '.join(reasons)}. 숨겨야 하는 결과는 지금의 결과 형식으로 나타낼 수 없어 만들지 "
            "않았습니다(ADR-0012 9)."
        )
