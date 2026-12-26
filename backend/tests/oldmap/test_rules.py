"""변화의 규칙, 보일 것과 숨길 것, 채점."""

from dataclasses import replace

import numpy as np
import pytest

from chigis.oldmap import change, display, scoring
from chigis.oldmap.assets import CellLabel, Mark, Window
from chigis.oldmap.codes import CLASSES, COVERS, KINDS
from chigis.oldmap.errors import OldmapError


def test_now_is_the_widest_cover_and_the_rest_is_other() -> None:
    fractions = np.array(
        [[0.2, 0.5, 0.1, 0.1], [0, 0, 0, 0], [0.5, 0.5, 0, 0], [0.1, 0.1, 0.1, 0.6]],
        dtype=np.float32,
    )

    assert [COVERS[i] for i in change.now_covers(fractions)] == [
        "cropland",
        "other",
        "forest",
        "water",
    ]


@pytest.mark.parametrize(
    ("old", "codes"),
    [
        ("paddy", [1, 0, 2, 4, 4]),
        ("dry", [1, 0, 2, 4, 4]),
        ("village", [1, 3, 0, 4, 4]),
        ("forest", [0, 3, 2, 4, 4]),
        ("waste", [1, 3, 2, 4, 0]),
        ("sand", [1, 3, 2, 0, 0]),
    ],
)
def test_change_codes(old: str, codes: list[int]) -> None:
    number = np.full(5, [str(c) for c in CLASSES].index(old))

    assert change.change_codes(number, np.arange(5)).tolist() == codes


def test_wilson_range() -> None:
    share, low, high = scoring.wilson(0, 10)

    z = scoring.Z_90**2
    assert share == 0
    assert low == pytest.approx(0)
    assert high == pytest.approx(z / 10 / (1 + z / 10))
    assert scoring.wilson(5, 10)[0] == 0.5
    with pytest.raises(ValueError, match="칸이 없습니다"):
        scoring.wilson(0, 0)


def test_kappa_compares_with_chance() -> None:
    first, second = np.array([0, 0, 1, 1]), np.array([0, 1, 1, 1])

    assert scoring.kappa(first, second) == pytest.approx(0.5)
    assert scoring.kappa(np.array([2, 2]), np.array([2, 2])) == 1.0


def test_each_found_point_pairs_with_one_label_in_the_cells_it_reaches() -> None:
    # 창 안 화소 (45, 5)는 10화소 걸침으로 칸 (0, 0)과 (1, 0)에 닿는다.
    matched, wrong = scoring.window_counts(
        [(45, 5), (45, 6), (200, 200), (125, 125)], [(0, 0), (1, 0)], {(3, 3)}
    )

    assert (matched, wrong) == (2, 1)  # (125, 125)는 확실하지 않은 칸이라 세지 않는다
    assert scoring.window_counts([], [(0, 0)], set()) == (0, 0)
    assert scoring.window_counts([(5, 5)], [], set()) == (0, 1)


def test_symbol_counts_use_the_frame_of_each_window_and_the_threshold() -> None:
    window = Window("s", 500, 600, (Mark(3, 3, "paddy", False), Mark(0, 0, "paddy", True)))
    paddy = KINDS.index("paddy")
    found = np.array(
        [
            [paddy, 500 - 120 + 140, 600 - 120 + 140, 0.9],  # 칸 (3, 3)
            [paddy, 500 - 120 + 220, 600 - 120 + 220, 0.5],  # 문턱 아래
            [paddy, 500 - 120 + 3, 600, 0.9],  # 창 가장자리 6화소 안
        ]
    )

    counts = scoring.symbol_counts({"s": found}, (window,), {k: 0.55 for k in KINDS}, half_px=120)

    assert counts["paddy"].tolist() == [[1, 0, 1]]
    assert counts["waste"].tolist() == [[0, 0, 0]]


def test_symbol_score_resamples_the_windows_the_same_way_every_time() -> None:
    per_window = np.array([[8, 2, 10], [5, 0, 10], [0, 0, 0], [9, 1, 9]])

    first, second = scoring.symbol_score(per_window), scoring.symbol_score(per_window)

    assert first == second
    assert (first.labels, first.found, first.matched) == (29, 25, 22)
    assert first.precision[0] == 22 / 25
    assert first.recall[0] == 22 / 29
    assert first.precision[1] <= first.precision[0] <= first.precision[2]


def _cell(number: int, label: str | None, certain: bool = True) -> CellLabel:
    return CellLabel(f"c{number}", label, certain, "forest")  # type: ignore[arg-type]


def test_cell_test_counts_only_read_cells_and_keeps_the_sure_ones_apart() -> None:
    test = [_cell(0, "paddy"), _cell(1, "forest", False), _cell(2, None), _cell(3, "forest")]
    train = [_cell(4, "waste"), _cell(5, "waste"), _cell(6, "forest")]

    result = scoring.cell_test(np.array([0, 3, 0, 4]), np.array([3, 2, 1, 1]), test, train)

    assert (result.sure.cells, result.sure.matched) == (2, 1)
    assert (result.known.cells, result.known.matched) == (3, 2)
    assert result.unread == 1
    assert result.terrain_only[0] == pytest.approx(2 / 3)
    assert result.most_common[0] == 0  # 학습 칸에서 가장 많은 것은 황무지다
    assert result.matrix[3][4] == 1
    assert result.matrix[0][0] == 1
    assert [(r.cells, r.matched) for r in result.levels] == [(1, 0), (1, 1), (1, 1)]
    assert result.classes[3] == scoring.ClassRow(labelled=2, shown=1, shown_matched=1)


def test_city_shares_come_from_the_labels_alone() -> None:
    cells = [_cell(i, "forest", i % 2 == 0) for i in range(40)]
    cells += [_cell(40 + i, "paddy") for i in range(10)] + [_cell(50, None)]
    now = np.array([0] * 36 + [1] * 4 + [1] * 10 + [0])

    sample = scoring.city_sample(cells, now)

    assert (sample.cells, sample.read, sample.ambiguous) == (51, 50, 20)
    assert [s.cells for s in sample.old] == [10, 0, 0, 40, 0, 0]
    assert sample.old[3].share[0] == 0.8
    forest, paddy = sample.now[3], sample.now[0]
    assert [c for c, _ in forest.to] == [36, 4, 0, 0, 0]
    assert forest.to[0][1] is not None
    assert forest.to[0][1][0] == 0.9
    assert all(ratio is None for _, ratio in paddy.to)  # 30칸이 안 되면 비율을 적지 않는다


def _ratio(value: float, low: float | None = None) -> tuple[float, float, float]:
    return value, value - 0.05 if low is None else low, value + 0.05


def _test_result(**changes: object) -> scoring.CellTest:
    agreement = scoring.Agreement(100, 80, _ratio(0.8, 0.7), 0.7)
    values: dict[str, object] = {
        "sure": agreement,
        "known": agreement,
        "terrain_only": _ratio(0.5),
        "most_common": _ratio(0.4),
        "unread": 0,
        "matrix": (),
        "levels": tuple(scoring.LevelRow(n, 10, m) for n, m in ((1, 5), (2, 7), (3, 9))),
        "classes": tuple(scoring.ClassRow(20, 20, 10) for _ in CLASSES),
    }
    return scoring.CellTest(**(values | changes))  # type: ignore[arg-type]


def _scores(**changes: object) -> dict[str, scoring.SymbolScore]:
    good = scoring.SymbolScore(30, 30, 21, _ratio(0.7), _ratio(0.5))
    return {kind: replace(good, **changes) for kind in KINDS}  # type: ignore[arg-type]


def test_rules_show_a_good_result() -> None:
    shown = display.decide(_test_result(), _scores())  # type: ignore[arg-type]

    assert shown.map_shown
    assert shown.levels_shown
    assert shown.low_readable
    assert shown.shown_symbols == set(KINDS)
    assert shown.few_tests == frozenset()
    assert shown.often_wrong == ()
    display.check_publishable(shown)


@pytest.mark.parametrize(
    "changes",
    [{"labels": 29}, {"precision": _ratio(0.69)}, {"recall": _ratio(0.49)}],
)
def test_a_symbol_below_any_limit_is_hidden(changes: dict[str, object]) -> None:
    assert not display.symbol_shown(_scores(**changes)["paddy"])


def test_map_needs_the_lower_end_above_both_baselines() -> None:
    agreement = scoring.Agreement(100, 80, _ratio(0.8, 0.5), 0.7)

    assert not display.map_shown(_test_result(known=agreement))
    assert display.map_shown(_test_result())


def test_levels_must_rise_and_the_low_one_must_be_readable() -> None:
    rows = tuple(scoring.LevelRow(n, 10, m) for n, m in ((1, 4), (2, 9), (3, 9)))

    result = _test_result(levels=rows)

    assert not display.levels_shown(result)
    assert not display.low_readable(result)
    empty = tuple(scoring.LevelRow(n, 0, 0) for n in (1, 2, 3))
    assert not display.levels_shown(_test_result(levels=empty))


def test_classes_with_few_test_cells_are_not_judged() -> None:
    rows = tuple(
        scoring.ClassRow(labelled, shown, matched)
        for labelled, shown, matched in (
            (14, 14, 0),
            (15, 15, 7),
            (15, 0, 0),
            (15, 10, 5),
            (100, 100, 90),
            (0, 0, 0),
        )
    )
    result = _test_result(classes=rows)

    assert display.few_tests(result) == {"paddy", "sand"}
    assert display.often_wrong(result) == ("dry",)


def test_results_that_the_format_cannot_hide_are_not_made() -> None:
    hidden = display.Display(False, False, False, frozenset(), (), frozenset())

    with pytest.raises(OldmapError) as caught:
        display.check_publishable(hidden)

    for words in ("지도를 보일 수 없습니다", "세 단계", "절반", "기호가 없습니다"):
        assert words in str(caught.value)
