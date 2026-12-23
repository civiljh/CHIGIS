"""비교 결과 JSON(`model_comparison.json`)의 내용: 비율·차이, 채택 기준, 해석 문장, 한계.

비율과 차이의 모양은 `validation.json`과 같고 값은 0.1 단위다. 판단(채택 기준, 해석 문장)도 결과
파일에 적히는 값으로 한다. 그래야 문서를 읽는 사람이 같은 수치로 확인할 수 있다. 차이는
`모델 − 지금 방식`(%p)이고, 같은 블록 추출로 구한 짝지은 90% 범위를 함께 적는다. 범위의 끝이
정확히 0.0이면 0을 포함한 것으로 본다.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict
from typing import Any, Final

from chigis.compare.evaluate import METHODS, Context, Fold, estimate_for
from chigis.compare.params import (
    ADOPTION_AREA_PERCENTS,
    ADOPTION_BUFFER_M,
    ADOPTION_RULE,
    COMPARED_MODELS,
    HARM_BUFFERS_M,
    MODEL_NAMES,
    MODEL_ORDER,
    SENSITIVITY_BUFFER_M,
    ModelKey,
    Plan,
)
from chigis.risk.params import (
    ALPHA,
    BOOTSTRAP_RUNS,
    INTERVAL_PERCENT,
    MODEL_VERSION,
    RANDOM_SEED,
    TOP_AREA_PERCENTS,
    VALIDATION_BUFFERS_M,
)
from chigis.risk.validation import ENVIRONMENT_ONLY, FULL, Estimate, captured_list, difference_list

Payload = dict[str, Any]
Entry = Mapping[str, Any]  # captured 또는 차이 항목 하나
Item = tuple[int, int, ModelKey, Entry]  # (완충, 면적, 모델, 차이 항목)

METHOD_LABELS: Final = {FULL: "전체 지수", ENVIRONMENT_ONLY: "환경 요소만 쓴 점수"}
NOT_DIFFERENT: Final = "차이가 있다고 말할 수 없다"
HIGHER: Final = "지금 방식보다 높다"
LOWER: Final = "지금 방식보다 낮다"


# --- 표기와 판단 --------------------------------------------------------------------------------


def signed(value: float) -> str:
    """부호를 붙인 소수 한 자리(빼기는 U+2212). 0은 부호 없이 `0.0`."""
    text = f"{abs(value):.1f}"
    if float(text) == 0:
        return "0.0"
    return ("+" if value > 0 else "−") + text


def ranged_difference(entry: Entry) -> str:
    """`+1.3%p(90% 범위 −0.5~+3.0%p)`."""
    low, high = signed(entry["low"]), signed(entry["high"])
    return f"{signed(entry['difference'])}%p(90% 범위 {low}~{high}%p)"


def includes_zero(entry: Entry) -> bool:
    return bool(entry["low"] <= 0 <= entry["high"])


def direction(entry: Entry) -> str:
    """90% 범위로 본 판단."""
    if includes_zero(entry):
        return NOT_DIFFERENT
    return HIGHER if entry["low"] > 0 else LOWER


def at_area(items: Sequence[Entry], area: int) -> Entry:
    return next(item for item in items if item["area_percent"] == area)


def by_buffer_of(document: Entry, buffer_m: int) -> Entry:
    return next(item for item in document["by_buffer"] if item["buffer_m"] == buffer_m)


# --- 수치 ---------------------------------------------------------------------------------------


class _Estimates:
    """(완충, 결과 이름, 방법)마다 한 번만 구한다."""

    def __init__(self, folds: Sequence[Fold], context: Context) -> None:
        self._folds = folds
        self._context = context
        self._cache: dict[tuple[int, str, str], Estimate] = {}

    def get(self, buffer_m: int, key: str, method: str) -> Estimate:
        found = self._cache.get((buffer_m, key, method))
        if found is None:
            found = estimate_for(self._folds, self._context, buffer_m, key, method)
            self._cache[(buffer_m, key, method)] = found
        return found

    def captured(self, buffer_m: int, key: str, method: str) -> list[dict[str, Any]]:
        return captured_list(self.get(buffer_m, key, method))

    def difference(self, buffer_m: int, key: str, method: str) -> list[dict[str, Any]]:
        """`key` − 지금 방식. 두 추정은 같은 블록 추출을 쓴다."""
        return difference_list(
            self.get(buffer_m, key, method), self.get(buffer_m, ModelKey.CURRENT, method)
        )


def _by_buffer(estimates: _Estimates) -> list[Payload]:
    result: list[Payload] = []
    for buffer_m in VALIDATION_BUFFERS_M:
        entry: Payload = {"buffer_m": buffer_m}
        for method in METHODS:
            entry[method] = {
                key.value: estimates.captured(buffer_m, key, method) for key in MODEL_ORDER
            }
        entry["differences"] = {
            method: {
                key.value: estimates.difference(buffer_m, key, method) for key in COMPARED_MODELS
            }
            for method in METHODS
        }
        result.append(entry)
    return result


def _sensitivity(estimates: _Estimates, plan: Plan) -> list[Payload]:
    result: list[Payload] = []
    for candidate in plan.sensitivity:
        buffer_m = SENSITIVITY_BUFFER_M
        entry: Payload = {
            "key": candidate.key,
            "model": candidate.model.value,
            "name": candidate.name,
            "buffer_m": buffer_m,
            "seed": candidate.seed,
            "settings": asdict(candidate.settings),
        }
        for method in METHODS:
            entry[method] = estimates.captured(buffer_m, candidate.key, method)
        entry["differences"] = {
            method: estimates.difference(buffer_m, candidate.key, method) for method in METHODS
        }
        result.append(entry)
    return result


def _models(plan: Plan) -> list[Payload]:
    settings: dict[ModelKey, Payload] = {
        ModelKey.CURRENT: {"model_version": MODEL_VERSION, "alpha": ALPHA},
        ModelKey.RANDOM_FOREST: asdict(plan.forest),
        ModelKey.XGBOOST: asdict(plan.boost),
        ModelKey.ENSEMBLE: {
            "members": [ModelKey.RANDOM_FOREST.value, ModelKey.XGBOOST.value],
            "combine": "유형마다 두 모델 백분위의 평균을 다시 백분위로",
        },
    }
    return [
        {"key": key.value, "name": MODEL_NAMES[key], "settings": settings[key]}
        for key in MODEL_ORDER
    ]


# --- 채택 기준 ----------------------------------------------------------------------------------


def _km(buffer_m: int) -> str:
    return f"{buffer_m / 1000:g}km"


def _buffer_label(buffer_m: int) -> str:
    return "완충 없음" if buffer_m == 0 else f"완충 {_km(buffer_m)}"


def _range_words(entry: Entry) -> str:
    """90% 범위가 0의 어느 쪽에 있는지."""
    if includes_zero(entry):
        return "범위가 0을 포함한다"
    return "범위가 모두 0보다 크다" if entry["low"] > 0 else "범위가 모두 0보다 작다"


def _gain_reasons(document: Entry, key: str) -> tuple[bool, list[str]]:
    """1km 완충의 상위 15%·65% 차이가 90% 범위까지 모두 0보다 큰지와 그 근거."""
    differences = by_buffer_of(document, ADOPTION_BUFFER_M)["differences"][FULL][key]
    met, reasons = True, []
    for area in ADOPTION_AREA_PERCENTS:
        entry = at_area(differences, area)
        met = met and bool(entry["difference"] > 0 and entry["low"] > 0)
        reasons.append(
            f"{_km(ADOPTION_BUFFER_M)} 완충 상위 {area}% 면적: 차이 {ranged_difference(entry)}로 "
            f"{_range_words(entry)}."
        )
    return met, reasons


def _harm_reasons(document: Entry, key: str) -> tuple[bool, list[str]]:
    """3km·5km 완충의 네 면적에 90% 범위가 모두 0보다 작은 항목이 없는지와 그 근거."""
    harms = [
        f"{_km(buffer_m)} 완충 상위 {entry['area_percent']}% 면적: "
        f"차이 {ranged_difference(entry)}로 범위가 모두 0보다 작다."
        for buffer_m in HARM_BUFFERS_M
        for entry in by_buffer_of(document, buffer_m)["differences"][FULL][key]
        if entry["high"] < 0
    ]
    if harms:
        return False, harms
    distances = "·".join(_km(buffer_m) for buffer_m in HARM_BUFFERS_M)
    return True, [f"{distances} 완충의 네 면적에 90% 범위가 모두 0보다 작은 항목이 없다."]


def adoption_of(document: Entry) -> Payload:
    """미리 정한 채택 기준을 충족하는지만 계산한다. 충족해도 지수는 바꾸지 않는다."""
    models = []
    for key in COMPARED_MODELS:
        gained, gain = _gain_reasons(document, key.value)
        unharmed, harm = _harm_reasons(document, key.value)
        models.append({"key": key.value, "met": gained and unharmed, "reasons": gain + harm})
    return {"rule": ADOPTION_RULE, "models": models}


# --- 해석 문장 ----------------------------------------------------------------------------------


def _items(
    document: Entry, method: str, buffers: Sequence[int], areas: Sequence[int]
) -> Iterator[Item]:
    for buffer_m in buffers:
        differences = by_buffer_of(document, buffer_m)["differences"][method]
        for key in COMPARED_MODELS:
            for area in areas:
                yield buffer_m, area, key, at_area(differences[key.value], area)


def seed_spread(document: Entry) -> float:
    """난수 시작값만 바꿨을 때 전체 지수의 비율이 가장 크게 달라진 폭(%p, 1km 완충).

    랜덤 포레스트와 XGBoost마다 기본 1벌과 난수 시작값을 바꾼 벌(키에 `_seed_`)을 놓고 면적마다
    (최댓값 − 최솟값)을 구해, 그 가운데 가장 큰 값을 쓴다. 설정을 바꾼 벌은 넣지 않는다.
    """
    base = by_buffer_of(document, SENSITIVITY_BUFFER_M)[FULL]
    spreads = []
    for model in (ModelKey.RANDOM_FOREST.value, ModelKey.XGBOOST.value):
        runs = [base[model]] + [
            entry[FULL]
            for entry in document["sensitivity"]
            if entry["model"] == model and "_seed_" in entry["key"]
        ]
        for area in TOP_AREA_PERCENTS:
            shares = [at_area(run, area)["site_percent"] for run in runs]
            spreads.append(max(shares) - min(shares))
    return float(round(max(spreads), 1))


def exceeds_spread(entry: Entry, spread: float) -> bool:
    """차이의 크기가 난수 시작값에 따른 폭 이상인지(같으면 이상으로 본다)."""
    return bool(abs(entry["difference"]) >= spread)


def _representative_sentences(document: Entry) -> list[str]:
    """대표 조건(1km 완충) 전체 지수의 상위 15%·65% 차이를 모델마다 적는다.

    90% 범위가 0을 벗어나도 차이가 난수 시작값에 따른 폭보다 작으면 모델의 차이로 읽지 않는다.
    """
    spread = seed_spread(document)
    sentences = []
    for _, area, key, entry in _items(document, FULL, (ADOPTION_BUFFER_M,), ADOPTION_AREA_PERCENTS):
        if includes_zero(entry):
            verdict = f"범위가 0을 포함하므로 {NOT_DIFFERENT}."
        elif exceeds_spread(entry, spread):
            verdict = f"범위가 0을 벗어나므로 {direction(entry)}."
        else:
            verdict = (
                f"범위는 0을 벗어나지만 난수 시작값만 바꿔도 달라지는 폭({spread:.1f}%p)보다 "
                "작아, 모델의 차이로 읽지 않는다."
            )
        sentences.append(
            f"{_km(ADOPTION_BUFFER_M)} 완충, {METHOD_LABELS[FULL]}, 상위 {area}% 면적: "
            f"{MODEL_NAMES[key]}에서 지금 방식을 뺀 차이는 {ranged_difference(entry)}다. {verdict}"
        )
    return sentences


def _seed_sentence(document: Entry) -> str:
    return (
        f"{_km(SENSITIVITY_BUFFER_M)} 완충에서 난수 시작값만 바꿔도 전체 지수의 비율이 최대 "
        f"{seed_spread(document):.1f}%p 달라졌다. 90% 범위에는 이 흔들림이 들어 있지 않으므로, "
        "이보다 작은 차이는 모델의 차이로 읽지 않는다."
    )


def _counted_sentence(label: str, items: Sequence[Item]) -> str:
    """항목이 많은 비교는 개수로 적고, 범위가 0을 벗어난 것은 모두 이름을 적는다."""
    outside = [item for item in items if not includes_zero(item[3])]
    higher = [item for item in outside if item[3]["low"] > 0]
    lower = [item for item in outside if item[3]["high"] < 0]
    text = (
        f"{label} {len(items)}개 가운데 90% 범위가 0보다 큰 항목은 {len(higher)}개, 0보다 작은 "
        f"항목은 {len(lower)}개, 0을 포함하는 항목은 {len(items) - len(outside)}개다. 0을 포함하는 "
        f"항목은 {NOT_DIFFERENT}."
    )
    for title, found in (("0보다 큰 항목", higher), ("0보다 작은 항목", lower)):
        if found:
            names = ", ".join(
                f"{MODEL_NAMES[key]} {_buffer_label(buffer_m)} 상위 {area}%"
                f"({signed(entry['difference'])}%p)"
                for buffer_m, area, key, entry in found
            )
            text += f" {title}: {names}."
    return text


def _finding_sentences(document: Entry) -> list[str]:
    """수치로 만든 해석 문장."""
    other_buffers = [buffer_m for buffer_m in VALIDATION_BUFFERS_M if buffer_m != ADOPTION_BUFFER_M]
    distances = "·".join(f"{buffer_m / 1000:g}" for buffer_m in other_buffers)
    sentences = _representative_sentences(document)
    sentences.append(_seed_sentence(document))
    sentences.append(
        _counted_sentence(
            f"{_km(ADOPTION_BUFFER_M)} 완충의 {METHOD_LABELS[ENVIRONMENT_ONLY]}(모델 셋 × 면적 넷)",
            list(_items(document, ENVIRONMENT_ONLY, (ADOPTION_BUFFER_M,), TOP_AREA_PERCENTS)),
        )
    )
    for method in METHODS:
        sentences.append(
            _counted_sentence(
                f"완충 {distances}km의 {METHOD_LABELS[method]}(모델 셋 × 면적 넷 × 거리 넷)",
                list(_items(document, method, other_buffers, TOP_AREA_PERCENTS)),
            )
        )
    met = [
        MODEL_NAMES[ModelKey(item["key"])] for item in document["adoption"]["models"] if item["met"]
    ]
    if met:
        sentences.append(
            f"채택 기준을 충족한 모델: {', '.join(met)}. 충족해도 이번 분석의 지수는 바꾸지 않았다."
        )
    else:
        sentences.append("채택 기준을 충족한 모델은 없다. 지수는 바꾸지 않았다.")
    return sentences


def caveats_of(site_count: int, block_count: int) -> list[str]:
    return [
        "배경 격자는 유산이 없는 곳이 아니다. 조사되지 않았거나 알려지지 않은 유산이 "
        "섞여 있을 수 있다.",
        "모델 설정은 2026-12-20 시험에서 쓴 값이고, 그 시험의 결과를 본 뒤에 이 비교를 "
        "계획했으므로 완전히 새로운 검증이 아니다.",
        f"구조를 고를 때 쓴 유산 {site_count}건으로 모델도 비교했다.",
        f"유산이 {block_count}개 블록에 몰려 있어 90% 범위가 넓다.",
        "지정유산만으로 확인했다. 지정되지 않은 유적을 얼마나 잘 찾는지는 알 수 없다.",
        "세 모델을 여러 면적과 거리에서 견주었으므로 우연히 차이가 있는 것처럼 보이는 "
        "항목이 있을 수 있다.",
    ]


# --- 전체 ---------------------------------------------------------------------------------------


def build_payload(
    *,
    analysis_id: str,
    created_at: str,
    context: Context,
    folds: Sequence[Fold],
    plan: Plan,
    versions: Mapping[str, str],
) -> Payload:
    """`folds`는 지금 방식과 모델의 모든 블록 결과다."""
    estimates = _Estimates(folds, context)
    site_count, block_count = len(context.sites), context.block_count
    document: Payload = {
        "analysis_id": analysis_id,
        "created_at": created_at,
        "site_count": site_count,
        "block_count": block_count,
        "interval_percent": INTERVAL_PERCENT,
        "bootstrap_runs": BOOTSTRAP_RUNS,
        "seed": RANDOM_SEED,
        "package_versions": dict(versions),
        "models": _models(plan),
        "by_buffer": _by_buffer(estimates),
        "sensitivity": _sensitivity(estimates, plan),
    }
    document["adoption"] = adoption_of(document)
    document["findings"] = _finding_sentences(document)
    document["caveats"] = caveats_of(site_count, block_count)
    return document
