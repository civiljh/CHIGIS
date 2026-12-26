"""결과 파일의 내용: 모델, 완충별 비율·차이, 채택 기준, 해석 문장, 한계.

비율·차이를 구하는 방법과 채택 기준은 모델 비교(`chigis.compare.payload`)의 것을 그대로 쓴다.
해석 문장과 판정은 결과 파일에 적히는 반올림한 값으로 한다. 문서를 읽는 사람이 같은 수치로 확인할
수 있다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date
from typing import Any, Final

from chigis.compare.evaluate import METHODS, Context, Fold
from chigis.compare.params import ADOPTION_BUFFER_M, ADOPTION_RULE, ModelKey
from chigis.compare.payload import (
    METHOD_LABELS,
    NOT_DIFFERENT,
    Estimates,
    at_area,
    by_buffer_of,
    direction,
    gain_reasons,
    harm_reasons,
    includes_zero,
    ranged_difference,
    signed,
)
from chigis.embedding.evaluate import FEATURE_KEYS, MODEL_NUMBERS, OWN, RING, ClassifierSettings
from chigis.embedding.features import (
    RING_INNER_M,
    RING_OUTER_M,
    ZONE_SHARE_LIMIT,
    FeatureStats,
)
from chigis.embedding.result import EmbeddingDocument, FeatureSummary, Source
from chigis.risk.params import (
    BLOCK_SIZE_M,
    BOOTSTRAP_RUNS,
    INTERVAL_PERCENT,
    MODEL_VERSION,
    RANDOM_SEED,
    TOP_AREA_PERCENTS,
    VALIDATION_BUFFERS_M,
)
from chigis.risk.validation import FULL

Entry = Mapping[str, Any]

CURRENT: Final = ModelKey.CURRENT.value
MODEL_KEYS: Final = (CURRENT, *FEATURE_KEYS)
NAMES: Final = {CURRENT: "지금 방식(구간별 비율)", RING: "둘레 값", OWN: "자기 칸 값(참고)"}
AREAS_JUDGED: Final = (15, 65)
OWN_NOT_JUDGED: Final = (
    "자기 칸 값은 지정유산이 이미 정비된 모습(봉분의 잔디, 주차장, 담장)을 배웠을 수 있어 "
    "참고로만 싣고 채택 기준을 적용하지 않는다."
)


def models_of(settings: ClassifierSettings) -> list[dict[str, Any]]:
    classifier: dict[str, Any] = {
        "classifier": "logistic_regression",
        "penalty": "l2",
        **asdict(settings),
        "solver": "lbfgs",
        "class_weight_total": "남은 유산의 가중치 합(유산·배경 각각)",
    }
    return [
        {
            "key": CURRENT,
            "name": NAMES[CURRENT],
            "description": (
                f"지금 위험도({MODEL_VERSION})의 환경 유사도. 바꾸지 않고 기준으로 쓴다."
            ),
            "judged": False,
            "settings": {},
        },
        {
            "key": RING,
            "name": NAMES[RING],
            "description": (
                f"격자 중심에서 {RING_INNER_M}m 초과 {RING_OUTER_M}m 이하인 화소의 평균 임베딩"
                "(지정·보호구역 제외)으로 다시 학습한 로지스틱 회귀."
            ),
            "judged": True,
            "settings": {**classifier, "model_number": MODEL_NUMBERS[RING]},
        },
        {
            "key": OWN,
            "name": NAMES[OWN],
            "description": (
                "격자(100m) 안 화소의 평균 임베딩(구역을 빼지 않음)으로 다시 학습한 로지스틱 회귀."
            ),
            "judged": False,
            "settings": {**classifier, "model_number": MODEL_NUMBERS[OWN]},
        },
    ]


def by_buffer_rows(estimates: Estimates) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for buffer_m in VALIDATION_BUFFERS_M:
        entry: dict[str, Any] = {"buffer_m": buffer_m}
        for method in METHODS:
            entry[method] = {key: estimates.captured(buffer_m, key, method) for key in MODEL_KEYS}
        entry["differences"] = {
            method: {key: estimates.difference(buffer_m, key, method) for key in FEATURE_KEYS}
            for method in METHODS
        }
        rows.append(entry)
    return rows


def adoption_of(document: Entry) -> dict[str, Any]:
    """미리 정한 채택 기준(`ADOPTION_RULE`)을 둘레 값에만 적용한다.

    충족해도 지수는 바꾸지 않는다.
    """
    gained, gain = gain_reasons(document, RING)
    unharmed, harm = harm_reasons(document, RING)
    return {
        "rule": ADOPTION_RULE,
        "models": [{"key": RING, "met": gained and unharmed, "reasons": gain + harm}],
        "not_applied": [{"key": OWN, "reason": OWN_NOT_JUDGED}],
    }


def verdict_words(entry: Entry) -> str:
    """90% 범위로 본 판단을 문장 끝에 붙이는 말."""
    if includes_zero(entry):
        return f"범위가 0을 포함하므로 {NOT_DIFFERENT}"
    return f"범위가 0을 벗어나므로 {direction(entry)}"


def _km(buffer_m: int) -> str:
    return f"{buffer_m / 1000:g}km"


def _counted(document: Entry, method: str, buffers: Sequence[int], label: str) -> str:
    """둘레 값의 차이 가운데 범위가 0을 벗어난 것은 모두 적고 나머지는 개수로 적는다."""
    items = [
        (
            buffer_m,
            area,
            at_area(by_buffer_of(document, buffer_m)["differences"][method][RING], area),
        )
        for buffer_m in buffers
        for area in TOP_AREA_PERCENTS
    ]
    higher = [item for item in items if item[2]["low"] > 0]
    lower = [item for item in items if item[2]["high"] < 0]
    rest = len(items) - len(higher) - len(lower)
    text = (
        f"{label} {len(items)}개 가운데 {INTERVAL_PERCENT}% 범위가 0보다 큰 항목은 "
        f"{len(higher)}개, 0보다 작은 항목은 {len(lower)}개, 0을 포함하는 항목은 {rest}개다."
    )
    if rest:
        text += f" 0을 포함하는 항목은 {NOT_DIFFERENT}."
    for title, found in (("0보다 큰 항목", higher), ("0보다 작은 항목", lower)):
        if found:
            names = ", ".join(
                f"완충 {_km(buffer_m)} 상위 {area}%({signed(entry['difference'])}%p)"
                for buffer_m, area, entry in found
            )
            text += f" {title}: {names}."
    return text


def findings_of(document: Entry, adoption: Entry) -> list[str]:
    at_1km = by_buffer_of(document, ADOPTION_BUFFER_M)["differences"][FULL]
    sentences = [
        f"{_km(ADOPTION_BUFFER_M)} 완충, {METHOD_LABELS[FULL]}, 상위 {area}% 면적: 둘레 값에서 "
        f"지금 방식을 뺀 차이는 {ranged_difference(at_area(at_1km[RING], area))}다. "
        f"{verdict_words(at_area(at_1km[RING], area))}."
        for area in AREAS_JUDGED
    ]
    for method in METHODS:
        sentences.append(
            _counted(
                document,
                method,
                (ADOPTION_BUFFER_M,),
                f"{_km(ADOPTION_BUFFER_M)} 완충의 {METHOD_LABELS[method]}(둘레 값 × 면적 넷)",
            )
        )
    others = [buffer_m for buffer_m in VALIDATION_BUFFERS_M if buffer_m != ADOPTION_BUFFER_M]
    distances = "·".join(f"{buffer_m / 1000:g}" for buffer_m in others)
    for method in METHODS:
        sentences.append(
            _counted(
                document,
                method,
                others,
                f"완충 {distances}km의 {METHOD_LABELS[method]}(둘레 값 × 면적 넷 × 거리 넷)",
            )
        )
    own = ", ".join(
        f"상위 {area}% {ranged_difference(at_area(at_1km[OWN], area))}" for area in AREAS_JUDGED
    )
    sentences.append(
        f"{NAMES[OWN]}의 {_km(ADOPTION_BUFFER_M)} 완충 전체 지수 차이는 {own}다. "
        "판정에는 쓰지 않는다."
    )
    met = adoption["models"][0]["met"]
    sentences.append(
        "둘레 값은 채택 기준을 충족한다. 충족해도 이번 분석의 지수는 바꾸지 않았다."
        if met
        else "둘레 값은 채택 기준을 충족하지 않는다. 지수는 바꾸지 않았다."
    )
    return sentences


def caveats_of(site_count: int, block_count: int) -> list[str]:
    return [
        "배경 격자는 유산이 없는 곳이 아니다. 조사되지 않았거나 알려지지 않은 유산이 섞여 있을 수 "
        "있다.",
        "위성 임베딩은 2021년의 모습이며 유산이 만들어진 때의 환경이 아니다.",
        "지정·보호구역 밖에 있는 주차장·상가 같은 정비 흔적이 둘레 값에 남을 수 있다.",
        "임베딩의 64개 값은 하나씩 뜻을 설명할 수 없어 위험도의 근거로 보여 줄 수 없다.",
        f"구조를 고를 때 쓴 유산 {site_count}건으로 비교했다.",
        f"유산이 {block_count}개 블록에 몰려 있어 {INTERVAL_PERCENT}% 범위가 넓다.",
        "지정유산만으로 확인했다. 지정되지 않은 유적을 얼마나 잘 찾는지는 알 수 없다.",
        "여러 면적과 거리를 보았으므로 우연히 차이가 있는 것처럼 보이는 항목이 있을 수 있다.",
        "배경 격자는 블록마다 한 번 뽑았으며, 뽑기에 따른 흔들림은 "
        f"{INTERVAL_PERCENT}% 범위에 들어 있지 않다.",
    ]


def feature_summary(stats: FeatureStats) -> FeatureSummary:
    limit, whole = ZONE_SHARE_LIMIT
    return FeatureSummary(
        cells=stats.cells,
        ring_inner_m=RING_INNER_M,
        ring_outer_m=RING_OUTER_M,
        zone_share_limit_percent=limit * 100 // whole,
        zone_not_excluded_cells=stats.zone_not_excluded_cells,
        ring_valid_pixels_min=stats.ring_valid_min,
        ring_valid_pixels_median=stats.ring_valid_median,
        zone_pixel_percent=round(stats.zone_pixel_share * 100, 1),
    )


def build_document(
    *,
    analysis_id: str,
    created_at: date,
    context: Context,
    folds: Sequence[Fold],
    stats: FeatureStats,
    source: Source,
    settings: ClassifierSettings,
    versions: Mapping[str, str],
) -> EmbeddingDocument:
    """`folds`는 `run_folds`의 결과(블록마다 세 방법)다."""
    site_count, block_count = len(context.sites), context.block_count
    document: dict[str, Any] = {"by_buffer": by_buffer_rows(Estimates(folds, context))}
    adoption = adoption_of(document)
    return EmbeddingDocument.model_validate(
        {
            "schema_version": 1,
            "created_at": created_at,
            "analysis_id": analysis_id,
            "model_version": MODEL_VERSION,
            "site_count": site_count,
            "block_count": block_count,
            "block_size_m": BLOCK_SIZE_M,
            "interval_percent": INTERVAL_PERCENT,
            "bootstrap_runs": BOOTSTRAP_RUNS,
            "seed": RANDOM_SEED,
            "package_versions": dict(versions),
            "source": source,
            "features": feature_summary(stats),
            "models": models_of(settings),
            "by_buffer": document["by_buffer"],
            "adoption": adoption,
            "findings": findings_of(document, adoption),
            "caveats": caveats_of(site_count, block_count),
        }
    )
