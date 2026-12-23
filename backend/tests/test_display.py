"""화면·응답에 보이는 숫자 규칙(docs/API.md 1장)을 확인한다."""

import numpy as np
import pytest

from chigis.display import display_measure, display_measure_parts, display_score


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # 지시서가 정한 값
        (61.3, 61.3),
        (84.96, 84.9),
        (84.9998, 84.9),
        (85, 85.0),
        (100, 100.0),
        (np.float32(61.3), 61.3),
        # 버림이지 반올림이 아니다
        (0.0, 0.0),
        (0.04, 0.0),
        (0.0999, 0.0),
        (0.1, 0.1),
        (34.99, 34.9),
        (35.0, 35.0),
        (99.99, 99.9),
        # 십진수로 적은 값은 이진 오차 때문에 한 칸 내려가지 않는다
        (0.1 + 0.2, 0.3),
        (4.35, 4.3),
        (1.1, 1.1),
        (61.29999999999999, 61.3),
        (np.float64(61.3), 61.3),
        (np.float32(0.7), 0.7),
        (np.float32(99.9), 99.9),
        (np.float32(84.96), 84.9),
    ],
)
def test_display_score_truncates_to_one_decimal(value: float, expected: float) -> None:
    result = display_score(value)

    assert result == expected
    assert type(result) is float


def test_display_score_of_a_mean_of_float32_values_is_not_pulled_down() -> None:
    # 61.3과 61.1을 float32로 저장했다가 평균을 내면 61.19999886…이 된다. 61.2로 보여야 한다.
    stored = np.array([61.3, 61.1], dtype=np.float32)
    mean = stored.astype(np.float64).mean()

    assert mean < 61.2
    assert display_score(mean) == 61.2


def test_display_score_keeps_float32_values_just_below_a_boundary_below_it() -> None:
    # 등급 경계(85) 바로 아래의 float32는 85.0으로 보이면 안 된다(등급과 어긋남).
    just_below = np.nextafter(np.float32(85.0), np.float32(0.0))

    assert just_below < 85
    assert display_score(just_below) == 84.9
    assert display_score(np.float32(34.999996)) == 34.9


def test_display_score_never_returns_negative_zero() -> None:
    assert str(display_score(-0.0)) == "0.0"
    assert str(display_score(np.float32(-0.0))) == "0.0"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), np.float32("nan")])
def test_display_score_rejects_non_finite_values(value: float) -> None:
    with pytest.raises(ValueError, match="유한한 숫자"):
        display_score(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, 0.0),
        (12345.25, 12345.3),  # 정확히 반인 값은 올린다
        (12345.2499, 12345.2),
        (0.05, 0.1),
        (0.049999, 0.0),
        (2.675, 2.7),
        (0.35, 0.3),  # 이진수로는 0.34999…이므로 내림
        (1_000_000.04, 1_000_000.0),
        (100_000_000, 100_000_000.0),
        (np.float32(44.1), 44.1),
        (230, 230.0),
    ],
)
def test_display_measure_rounds_half_up_to_one_decimal(value: float, expected: float) -> None:
    result = display_measure(value)

    assert result == expected
    assert type(result) is float


def test_display_measure_never_returns_negative_zero() -> None:
    assert str(display_measure(-0.04)) == "0.0"
    assert str(display_measure(-0.0)) == "0.0"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_display_measure_rejects_non_finite_values(value: float) -> None:
    with pytest.raises(ValueError, match="유한한 숫자"):
        display_measure(value)


def _tenths(values: list[float]) -> int:
    return round(sum(values) * 10)


def test_display_measure_parts_sum_to_the_rounded_total() -> None:
    parts = [33.333, 33.333, 33.334]
    total = sum(parts)  # 100.0

    shown = display_measure_parts(parts)

    assert _tenths(shown) == round(display_measure(total) * 10) == 1000
    # 각 값은 반올림 값에서 0.1 넘게 벗어나지 않는다
    assert all(abs(s - p) < 0.1 for s, p in zip(shown, parts, strict=True))
    assert shown == [33.3, 33.3, 33.4]


def test_display_measure_parts_independent_rounding_would_not_sum() -> None:
    parts = [0.04, 0.04, 0.04, 0.04, 0.04]  # 따로 반올림하면 모두 0.0, 합 0.2는 0.0이 아니다
    shown = display_measure_parts(parts)

    assert _tenths(shown) == 2
    assert sorted(shown) == [0.0, 0.0, 0.0, 0.1, 0.1]
    assert shown == [0.1, 0.1, 0.0, 0.0, 0.0]  # 같은 잔여는 앞쪽부터


def test_display_measure_parts_keep_zero_parts_at_zero() -> None:
    shown = display_measure_parts([0.0, 2500.04, 0.0, 2500.06, 0.0])

    assert shown[0] == shown[2] == shown[4] == 0.0
    assert _tenths(shown) == round(display_measure(5000.1) * 10)


def test_display_measure_parts_follow_an_explicit_total() -> None:
    # 합계를 따로 정하면 그 합계의 반올림에 맞춘다(여러 지표가 같은 합계를 쓰게 하려는 용도).
    shown = display_measure_parts([40.04, 60.05], total=100.12)

    assert _tenths(shown) == 1001
    assert display_measure(100.12) == 100.1


def test_display_measure_parts_of_nothing_are_zero() -> None:
    assert display_measure_parts([0.0, 0.0, 0.0]) == [0.0, 0.0, 0.0]
    assert display_measure_parts([]) == []


def test_display_measure_parts_reject_negative_or_non_finite_input() -> None:
    with pytest.raises(ValueError, match="음수"):
        display_measure_parts([1.0, -0.5])
    with pytest.raises(ValueError, match="유한한 숫자"):
        display_measure_parts([1.0, float("nan")])


def test_display_measure_parts_reject_a_total_far_from_the_parts() -> None:
    with pytest.raises(ValueError, match="합계"):
        display_measure_parts([10.0, 10.0], total=500.0)
