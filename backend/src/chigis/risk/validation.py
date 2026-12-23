"""공간 블록 검증, 거리별·지정 연도별 시험, 해석 문장 (ADR-0004 "검증").

- 블록 검증: 유산 대표점이 속한 5km 블록(EPSG:5179 좌표를 5,000으로 나눈 몫)의 유산을 모두 빼고
  처음부터 다시 계산한다. 완충이 있으면 빠진 유산의 대표점에서 그 거리 안(포함)에 대표점이 있는
  유산도 함께 뺀다.
- 평가: 뺀 블록의 유산만, 한 건을 1로 센다. 유산이 겹친 격자의 비율 가운데 상위 X% 면적
  (점수 ≥ 100 − X)에 있는 몫을 더한다.
- 90% 범위: 블록 단위 합과 건수를 블록째로 복원 추출해 비율의 5·95번째 백분위를 구한다. 전체와
  비교 기준의 차이는 같은 추출로 구한다(짝지은 비교).

계산은 위험도와 같은 함수(`score`)를 다시 호출한다. 표본 부족 판정은 유산 전체의 건수를 그대로
쓰고, 남은 유산이 없는 유형은 가중 평균에서 뺀다. 유산 하나를 평가할 점수가 없으면(유형이 통째로
빠짐) 상위 면적에 들어오지 않은 것으로 센다.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from chigis.risk.errors import RiskComputationError
from chigis.risk.heritage_types import TYPE_NAMES, TYPE_ORDER
from chigis.risk.params import (
    APART_DISTANCE_M,
    BLOCK_SIZE_M,
    BOOTSTRAP_RUNS,
    DETAILED_BUFFERS_M,
    FINDING_BUFFERS_M,
    HEADLINE_AREA_PERCENT,
    INTERVAL_PERCENT,
    RANDOM_SEED,
    REPRESENTATIVE_BUFFER_M,
    REPRESENTATIVE_YEAR,
    TOP_AREA_PERCENTS,
    VALIDATION_BUFFERS_M,
    WIDE_AREA_PERCENT,
    YEAR_CUTOFFS,
    Component,
)
from chigis.risk.score import ScoringData, combine, type_parts
from chigis.risk.sites import SiteSet

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]

FULL: Final = "full"
RANDOM: Final = "random"
PROXIMITY_ONLY: Final = "proximity_only"
ENVIRONMENT_ONLY: Final = "environment_only"
WITHOUT_RULE: Final = "without_rule"
# 방법마다 쓰는 요소. None은 전부.
METHOD_COMPONENTS: Final[Mapping[str, frozenset[Component] | None]] = {
    FULL: None,
    PROXIMITY_ONLY: frozenset({Component.PROXIMITY}),
    ENVIRONMENT_ONLY: frozenset({Component.ENVIRONMENT}),
    WITHOUT_RULE: frozenset({Component.ENVIRONMENT, Component.PROXIMITY}),
}
COMPARISON_NAMES: Final = {
    RANDOM: "무작위(면적 비율)",
    PROXIMITY_ONLY: "근접도만 쓴 경우",
    ENVIRONMENT_ONLY: "환경 유사도만 쓴 경우",
    WITHOUT_RULE: "입지 규칙을 뺀 경우",
}
BASIC_METHODS: Final = (FULL, PROXIMITY_ONLY, ENVIRONMENT_ONLY)
DETAILED_METHODS: Final = (FULL, PROXIMITY_ONLY, ENVIRONMENT_ONLY, WITHOUT_RULE)

CAVEATS: Final = (
    "구조를 고를 때 같은 유산을 사용했으므로 독립된 검증이 아니다.",
    "지정유산만으로 확인했다. 지정되지 않은 유적을 얼마나 잘 찾는지는 알 수 없다.",
)
YEAR_CAVEAT: Final = (
    "지정된 해는 발견된 해가 아니다. 이미 알려져 있던 유산이 나중에 지정된 경우가 많다."
)

Progress = Callable[[str], None]


# --- 유산 단위의 평가 ---------------------------------------------------------------------------


def block_index(rep_x: FloatArray, rep_y: FloatArray) -> IntArray:
    """대표점이 속한 5km 블록의 번호(0부터). 블록은 (x 몫, y 몫) 순으로 정렬한다."""
    keys = np.stack(
        [np.floor(rep_x / BLOCK_SIZE_M), np.floor(rep_y / BLOCK_SIZE_M)], axis=1
    ).astype(np.int64)
    _, inverse = np.unique(keys, axis=0, return_inverse=True)
    return np.asarray(inverse, dtype=np.int64).ravel()


def removed_sites(
    held: BoolArray, rep_x: FloatArray, rep_y: FloatArray, buffer_m: int
) -> BoolArray:
    """블록의 유산(`held`)과, 그 대표점에서 `buffer_m` 안(포함)에 대표점이 있는 유산."""
    removed = held.copy()
    if buffer_m > 0 and held.any():
        distance = np.hypot(
            rep_x[:, None] - rep_x[held][None, :], rep_y[:, None] - rep_y[held][None, :]
        )
        removed |= (distance <= buffer_m).any(axis=1)
    return removed


def captured_by_site(score: FloatArray, sites: SiteSet, evaluated: IntArray) -> FloatArray:
    """평가하는 유산마다, 겹친 격자 비율 가운데 상위 5·15·35·65% 면적에 있는 몫."""
    captured = np.zeros((evaluated.size, len(TOP_AREA_PERCENTS)), dtype=np.float64)
    for row, site in enumerate(evaluated):
        cells, fractions = sites.site_overlap(int(site))
        values = score[cells]
        for column, percent in enumerate(TOP_AREA_PERCENTS):
            captured[row, column] = fractions[values >= 100 - percent].sum()
    return captured


@dataclass(frozen=True, eq=False)
class Evaluation:
    """한 번의 다시 계산에서 평가한 유산들의 몫. 모양은 (평가한 유산 수, 면적 비율 수)다."""

    methods: Mapping[str, FloatArray]
    by_own_type: FloatArray  # 유산 자신의 유형 점수로 본 몫(전체 요소)


def evaluate_fold(
    data: ScoringData,
    sites: SiteSet,
    multiplicity: FloatArray,
    evaluated: IntArray,
    methods: Sequence[str],
) -> Evaluation:
    """`multiplicity`가 0인 유산을 뺀 채 다시 계산해 `evaluated` 유산을 평가한다."""
    parts = type_parts(data, multiplicity)
    shape = (evaluated.size, len(TOP_AREA_PERCENTS))
    results: dict[str, FloatArray] = {}
    by_own_type = np.zeros(shape, dtype=np.float64)
    for method in methods:
        scores = combine(parts, use=METHOD_COMPONENTS[method])
        if scores.overall is None:
            results[method] = np.zeros(shape, dtype=np.float64)
        else:
            results[method] = captured_by_site(scores.overall, sites, evaluated)
        if method == FULL:
            kinds = sites.type_indices[evaluated]
            for number, kind in enumerate(TYPE_ORDER):
                mine = kinds == number
                if mine.any() and kind in scores.types:
                    by_own_type[mine] = captured_by_site(scores.types[kind], sites, evaluated[mine])
    return Evaluation(results, by_own_type)


# --- 블록 복원 추출 -----------------------------------------------------------------------------


def block_totals(
    values: FloatArray, blocks: IntArray, block_count: int
) -> tuple[FloatArray, FloatArray]:
    """블록마다 몫의 합(블록 수, 면적 비율 수)과 유산 수."""
    totals = np.zeros((block_count, values.shape[1]), dtype=np.float64)
    np.add.at(totals, blocks, values)
    counts = np.bincount(blocks, minlength=block_count).astype(np.float64)
    return totals, counts


def bootstrap_draws(block_count: int) -> IntArray:
    """블록을 복원 추출한 번호. (2,000, 블록 수). 블록 수가 같으면 언제나 같은 추출이다."""
    generator = np.random.default_rng(RANDOM_SEED)
    return generator.integers(0, block_count, size=(BOOTSTRAP_RUNS, block_count))


def bootstrap_percentages(totals: FloatArray, counts: FloatArray, draws: IntArray) -> FloatArray:
    """추출마다 `100 × 몫의 합 ÷ 유산 수`. 유산이 하나도 뽑히지 않은 추출은 NaN."""
    sampled = totals[draws].sum(axis=1)
    number = counts[draws].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.asarray(100.0 * sampled / number[:, None], dtype=np.float64)


def interval(samples: FloatArray) -> tuple[FloatArray, FloatArray]:
    """90% 범위: 추출 결과의 5번째와 95번째 백분위(NaN은 뺀다)."""
    tail = (100 - INTERVAL_PERCENT) / 2
    low, high = np.nanpercentile(samples, [tail, 100 - tail], axis=0)
    return np.asarray(low), np.asarray(high)


@dataclass(frozen=True, eq=False)
class Estimate:
    """평가한 유산 묶음의 비율(%)과, 블록 복원 추출 결과."""

    value: FloatArray | None  # (면적 비율 수,). 유산이 없으면 None
    samples: FloatArray | None  # (추출 수, 면적 비율 수)


def estimate(values: FloatArray, blocks: IntArray) -> Estimate:
    """`values`는 (유산 수, 면적 비율 수), `blocks`는 유산마다 블록 번호."""
    if values.shape[0] == 0:
        return Estimate(None, None)
    _, inverse = np.unique(blocks, return_inverse=True)
    block_count = int(inverse.max()) + 1
    totals, counts = block_totals(values, inverse.ravel(), block_count)
    samples = bootstrap_percentages(totals, counts, bootstrap_draws(block_count))
    return Estimate(100.0 * totals.sum(axis=0) / counts.sum(), samples)


def _number(value: float) -> float:
    return round(float(value), 1) + 0.0


def captured_list(result: Estimate) -> list[dict[str, Any]]:
    """API.md의 `captured` 형식(면적 비율 네 개)."""
    entries: list[dict[str, Any]] = []
    if result.value is None or result.samples is None:
        return [
            {"area_percent": percent, "site_percent": None, "low": None, "high": None}
            for percent in TOP_AREA_PERCENTS
        ]
    low, high = interval(result.samples)
    for column, percent in enumerate(TOP_AREA_PERCENTS):
        entries.append(
            {
                "area_percent": percent,
                "site_percent": _number(result.value[column]),
                "low": _number(low[column]),
                "high": _number(high[column]),
            }
        )
    return entries


def random_list() -> list[dict[str, Any]]:
    return [
        {"area_percent": percent, "site_percent": float(percent), "low": None, "high": None}
        for percent in TOP_AREA_PERCENTS
    ]


def _filled(result: Estimate) -> tuple[FloatArray, FloatArray]:
    if result.value is None or result.samples is None:
        raise RiskComputationError("평가한 유산이 없어 차이를 구할 수 없습니다.")
    return result.value, result.samples


def difference_list(full: Estimate, other: Estimate | None) -> list[dict[str, Any]]:
    """전체 − 비교 기준(%p)과 같은 추출로 구한 90% 범위. `other`가 None이면 무작위(면적 비율)."""
    full_value, full_samples = _filled(full)
    if other is None:
        other_value = np.array(TOP_AREA_PERCENTS, dtype=np.float64)
        other_samples: FloatArray = np.broadcast_to(other_value, full_samples.shape)
    else:
        other_value, other_samples = _filled(other)
    low, high = interval(full_samples - other_samples)
    return [
        {
            "area_percent": percent,
            "difference": _number(full_value[column] - other_value[column]),
            "low": _number(low[column]),
            "high": _number(high[column]),
        }
        for column, percent in enumerate(TOP_AREA_PERCENTS)
    ]


# --- 블록 검증 ----------------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class BlockRun:
    """한 완충 거리의 블록 검증. 유산마다 블록을 뺐을 때의 몫(행은 유산 번호)."""

    buffer_m: int
    methods: Mapping[str, FloatArray]
    by_own_type: FloatArray
    sites_left_min: int


def block_run(data: ScoringData, sites: SiteSet, blocks: IntArray, buffer_m: int) -> BlockRun:
    """블록을 하나씩 빼고 다시 계산한다. 모든 유산이 자기 블록이 빠졌을 때 한 번 평가된다."""
    methods = DETAILED_METHODS if buffer_m in DETAILED_BUFFERS_M else BASIC_METHODS
    shape = (len(sites), len(TOP_AREA_PERCENTS))
    results = {method: np.zeros(shape, dtype=np.float64) for method in methods}
    by_own_type = np.zeros(shape, dtype=np.float64)
    left = len(sites)
    for block in range(int(blocks.max()) + 1):
        held = blocks == block
        removed = removed_sites(held, sites.rep_x, sites.rep_y, buffer_m)
        left = min(left, int((~removed).sum()))
        evaluated = np.flatnonzero(held)
        fold = evaluate_fold(data, sites, (~removed).astype(np.float64), evaluated, methods)
        for method in methods:
            results[method][evaluated] = fold.methods[method]
        by_own_type[evaluated] = fold.by_own_type
    return BlockRun(buffer_m, results, by_own_type, left)


def _detail(run: BlockRun, sites: SiteSet, blocks: IntArray) -> dict[str, Any]:
    """비교 기준, 차이, 유형별 결과까지 담은 완충 하나의 결과."""
    estimates = {method: estimate(values, blocks) for method, values in run.methods.items()}
    comparisons = [{"key": RANDOM, "name": COMPARISON_NAMES[RANDOM], "captured": random_list()}]
    differences = [{"key": RANDOM, "captured": difference_list(estimates[FULL], None)}]
    for method in (PROXIMITY_ONLY, ENVIRONMENT_ONLY, WITHOUT_RULE):
        comparisons.append(
            {
                "key": method,
                "name": COMPARISON_NAMES[method],
                "captured": captured_list(estimates[method]),
            }
        )
        differences.append(
            {"key": method, "captured": difference_list(estimates[FULL], estimates[method])}
        )
    types: list[dict[str, Any]] = []
    for number, kind in enumerate(TYPE_ORDER):
        mine = sites.type_indices == number
        types.append(
            {
                "key": kind.value,
                "name": TYPE_NAMES[kind],
                "site_count": int(mine.sum()),
                "captured": captured_list(estimate(run.by_own_type[mine], blocks[mine])),
            }
        )
    return {
        "buffer_m": run.buffer_m,
        "captured": captured_list(estimates[FULL]),
        "comparisons": comparisons,
        "differences": differences,
        "types": types,
    }


def _distance_entry(run: BlockRun, blocks: IntArray) -> dict[str, Any]:
    entry: dict[str, Any] = {"buffer_m": run.buffer_m}
    for method in BASIC_METHODS:
        entry[method] = captured_list(estimate(run.methods[method], blocks))
    entry["sites_left_min"] = run.sites_left_min
    return entry


# --- 지정 연도 기준 시험 ------------------------------------------------------------------------


def year_test(
    data: ScoringData, sites: SiteSet, blocks: IntArray, years: IntArray, known_until: int
) -> dict[str, Any]:
    """`known_until`년까지 지정된 유산만으로 계산해 그 뒤에 지정된 유산을 평가한다.

    `years`는 유산마다 지정 연도이고, 연도를 모르면 -1이다(양쪽 모두에서 뺀다).
    """
    known = (years >= 0) & (years <= known_until)
    later = (years >= 0) & (years > known_until)
    apart = later.copy()
    if known.any() and later.any():
        distance = np.hypot(
            sites.rep_x[:, None] - sites.rep_x[known][None, :],
            sites.rep_y[:, None] - sites.rep_y[known][None, :],
        )
        apart &= distance.min(axis=1) > APART_DISTANCE_M
    fold = (
        evaluate_fold(data, sites, known.astype(np.float64), np.flatnonzero(later), BASIC_METHODS)
        if known.any() and later.any()
        else None
    )
    tested = np.flatnonzero(later)  # fold의 행 순서
    groups: dict[str, Any] = {}
    for name, chosen in (("later", later), ("later_apart", apart)):
        picked = chosen[tested]
        picked_blocks = blocks[tested][picked]
        group: dict[str, Any] = {
            "site_count": int(picked.sum()),
            "block_count": int(np.unique(picked_blocks).size),
        }
        for method in BASIC_METHODS:
            values = (
                np.zeros((0, len(TOP_AREA_PERCENTS)))
                if fold is None
                else fold.methods[method][picked]
            )
            group[method] = captured_list(estimate(values, picked_blocks))
        groups[name] = group
    groups["later_apart"] = {"min_distance_m": APART_DISTANCE_M, **groups["later_apart"]}
    return {"known_until": known_until, "known_count": int(known.sum()), **groups}


# --- 해석 문장 ----------------------------------------------------------------------------------


def _entry(captured: Sequence[Mapping[str, Any]], area: int) -> Mapping[str, Any]:
    return next(item for item in captured if item["area_percent"] == area)


def _signed(value: float) -> str:
    return f"+{value:.1f}" if value > 0 else f"−{abs(value):.1f}" if value < 0 else "0.0"


def _range_text(entry: Mapping[str, Any]) -> str:
    return f"90% 범위 {entry['low']:.0f}–{entry['high']:.0f}%"


def _difference_sentence(entry: Mapping[str, Any]) -> str:
    area = entry["area_percent"]
    low, high = entry["low"], entry["high"]
    if low <= 0 <= high:
        verdict = "범위가 0을 포함하므로 차이가 있다고 말할 수 없다."
    elif low > 0:
        verdict = "범위가 0보다 크므로 전체 지수가 근접도만 쓴 것보다 높다."
    else:
        verdict = "범위가 0보다 작으므로 전체 지수가 근접도만 쓴 것보다 낮다."
    return (
        f"상위 {area}% 면적에서 전체 지수와 근접도만 쓴 결과의 차이는 "
        f"{_signed(entry['difference'])}%p(90% 범위 {_signed(low)}~{_signed(high)}%p)다. {verdict}"
    )


def _distance_sentences(by_distance: Sequence[Mapping[str, Any]]) -> list[str]:
    random = HEADLINE_AREA_PERCENT
    sentences: list[str] = []
    for item in by_distance:
        buffer_m = item["buffer_m"]
        if buffer_m not in FINDING_BUFFERS_M:
            continue
        entry = _entry(item[FULL], random)
        if entry["site_percent"] is None:
            continue
        if entry["low"] > random:
            verdict = f"범위 전체가 무작위({random}%)보다 높다."
        elif entry["high"] < random:
            verdict = f"범위 전체가 무작위({random}%)보다 낮다."
        else:
            verdict = f"범위가 무작위({random}%)를 포함하므로 무작위보다 낫다고 말할 수 없다."
        sentences.append(
            f"빠진 유산에서 {buffer_m / 1000:g}km 안에 알려진 유산이 하나도 없게 하면 전체 지수의 "
            f"상위 {random}% 면적에 들어온 비율은 {entry['site_percent']:.1f}%"
            f"({_range_text(entry)})다. {verdict}"
        )
    values = [
        entry["site_percent"]
        for item in by_distance
        if (entry := _entry(item[ENVIRONMENT_ONLY], random))["site_percent"] is not None
    ]
    if values:
        buffers = [item["buffer_m"] for item in by_distance]
        sentences.append(
            f"환경 유사도만 쓰면 완충 거리 {min(buffers) / 1000:g}–{max(buffers) / 1000:g}km에서 "
            f"상위 {random}% 면적에 들어온 비율이 {min(values):.1f}%에서 {max(values):.1f}% 사이다."
        )
    return sentences


def _very_low_percent(captured: Sequence[Mapping[str, Any]]) -> float:
    """'매우 낮음'(상위 65% 밖)에 있던 비율."""
    return _number(100 - _entry(captured, WIDE_AREA_PERCENT)["site_percent"])


def _year_sentences(by_year: Sequence[Mapping[str, Any]]) -> list[str]:
    item = next((row for row in by_year if row["known_until"] == REPRESENTATIVE_YEAR), None)
    if item is None:
        return [YEAR_CAVEAT]
    sentences: list[str] = []
    later = item["later"]
    head = _entry(later[FULL], HEADLINE_AREA_PERCENT)
    if head["site_percent"] is not None:
        sentences.append(
            f"{item['known_until']}년까지 지정된 {item['known_count']}건만으로 계산하면 "
            f"그 뒤에 지정된 {later['site_count']}건 가운데 {head['site_percent']:.1f}%"
            f"({_range_text(head)})가 상위 {HEADLINE_AREA_PERCENT}% 면적에 있었고, "
            f"'매우 낮음'에는 {_very_low_percent(later[FULL]):.1f}%가 있었다."
        )
    apart = item["later_apart"]
    head = _entry(apart[FULL], HEADLINE_AREA_PERCENT)
    if head["site_percent"] is not None:
        sentences.append(
            f"이 가운데 계산에 쓴 유산에서 {apart['min_distance_m'] / 1000:g}km 넘게 떨어진 "
            f"{apart['site_count']}건은 {head['site_percent']:.1f}%({_range_text(head)})가 상위 "
            f"{HEADLINE_AREA_PERCENT}% 면적에 있었고, '매우 낮음'에는 "
            f"{_very_low_percent(apart[FULL]):.1f}%가 있었다."
        )
    sentences.append(YEAR_CAVEAT)
    return sentences


def findings_of(
    differences: Sequence[Mapping[str, Any]],
    by_distance: Sequence[Mapping[str, Any]],
    by_year: Sequence[Mapping[str, Any]],
) -> list[str]:
    """수치로 만든 해석 문장. 화면과 보고서에 그대로 보여 준다."""
    proximity = next(item for item in differences if item["key"] == PROXIMITY_ONLY)
    sentences = [
        _difference_sentence(_entry(proximity["captured"], area))
        for area in (HEADLINE_AREA_PERCENT, WIDE_AREA_PERCENT)
    ]
    return sentences + _distance_sentences(by_distance) + _year_sentences(by_year)


# --- 전체 ---------------------------------------------------------------------------------------


def designation_years(sites: SiteSet) -> IntArray:
    """유산마다 지정 연도. 모르면 -1."""
    return np.array(
        [-1 if r.designated_year is None else r.designated_year for r in sites.records],
        dtype=np.int64,
    )


def run_validation(
    data: ScoringData, sites: SiteSet, progress: Progress | None = None
) -> dict[str, Any]:
    """블록 검증(완충 다섯 가지)과 지정 연도 시험을 하고 `validation.json`의 내용을 만든다."""

    def tell(message: str) -> None:
        if progress is not None:
            progress(message)

    blocks = block_index(sites.rep_x, sites.rep_y)
    block_count = int(blocks.max()) + 1
    runs: dict[int, BlockRun] = {}
    for buffer_m in VALIDATION_BUFFERS_M:
        runs[buffer_m] = block_run(data, sites, blocks, buffer_m)
        tell(f"블록 검증: 완충 {buffer_m:,}m 끝 (블록 {block_count}개)")
    representative = _detail(runs[REPRESENTATIVE_BUFFER_M], sites, blocks)
    others = {
        buffer_m: _detail(runs[buffer_m], sites, blocks)
        for buffer_m in DETAILED_BUFFERS_M
        if buffer_m != REPRESENTATIVE_BUFFER_M
    }
    by_distance = [_distance_entry(runs[buffer_m], blocks) for buffer_m in VALIDATION_BUFFERS_M]
    years = designation_years(sites)
    by_year = [year_test(data, sites, blocks, years, year) for year in YEAR_CUTOFFS]
    tell("지정 연도 기준 시험 끝")
    result: dict[str, Any] = {
        "method": f"{BLOCK_SIZE_M // 1000}km 블록을 하나씩 빼고 다시 계산",
        "block_size_m": BLOCK_SIZE_M,
        "site_count": len(sites),
        "block_count": block_count,
        "buffer_m": REPRESENTATIVE_BUFFER_M,
        "representative_buffer_m": REPRESENTATIVE_BUFFER_M,
        "interval_percent": INTERVAL_PERCENT,
        "bootstrap_runs": BOOTSTRAP_RUNS,
        "seed": RANDOM_SEED,
        "captured": representative["captured"],
        "comparisons": representative["comparisons"],
        "differences": representative["differences"],
        "types": representative["types"],
        "other_buffers": [others[buffer_m] for buffer_m in sorted(others)],
        "by_distance": by_distance,
        "by_year": by_year,
        "sites_without_designation_year": int((years < 0).sum()),
    }
    result["findings"] = findings_of(result["differences"], by_distance, by_year)
    result["caveats"] = list(CAVEATS)
    return result
