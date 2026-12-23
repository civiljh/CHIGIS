"""`model_comparison.json`에서 `docs/MODEL_COMPARISON.md`를 만든다.

수치는 결과 파일에서만 읽는다. 코드에 적은 수치는 실행 시간·메모리 문장(`_RUN_COST`, 잰 날짜와
PC 사양을 함께 적는다)뿐이다. 그래서 `--check`는 다시 계산하지 않고 문서가 결과 파일과 같은지 볼 수
있다.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Final

from chigis.compare.params import (
    ADOPTION_AREA_PERCENTS,
    ADOPTION_BUFFER_M,
    COMPARED_MODELS,
    MODEL_ORDER,
    ModelKey,
)
from chigis.compare.payload import (
    HIGHER,
    METHOD_LABELS,
    Entry,
    at_area,
    by_buffer_of,
    direction,
    exceeds_spread,
    includes_zero,
    seed_spread,
    signed,
)
from chigis.risk.params import TOP_AREA_PERCENTS, VALIDATION_BUFFERS_M
from chigis.risk.validation import ENVIRONMENT_ONLY, FULL

Document = Mapping[str, Any]

# 실행 시간과 메모리는 결과 파일에 기록하지 않아 따로 잰 값을 적는다. 다시 재면 여기를 고친다.
_RUN_COST: Final = (
    "2026-12-23에 12코어·메모리 12GB PC(WSL2)에서 다른 작업이 함께 돌던 상태로 "
    "`chigis compare-models`(`--jobs 4`)를 한 번 실행해 잰 값이다. 걸린 시간은 492초(약 8분), "
    "최대 메모리는 모든 프로세스의 합이 2.31GiB, 한 프로세스가 0.53GiB였다. 합은 프로세스가 함께 "
    "쓰는 메모리를 겹쳐 센 값이다."
)
_NO_VALUE: Final = "—"
_AREA_HEADERS: Final = tuple(
    f"상위 {area}%" + (" 면적" if number == 0 else "")
    for number, area in enumerate(TOP_AREA_PERCENTS)
)


# --- 표기 ---------------------------------------------------------------------------------------


def _value(entry: Entry) -> str:
    """비율과 90% 범위."""
    if entry["site_percent"] is None:
        return _NO_VALUE
    return f"{entry['site_percent']:.1f} ({entry['low']:.1f}–{entry['high']:.1f})"


def _change(entry: Entry) -> str:
    return f"{signed(entry['difference'])} ({signed(entry['low'])}~{signed(entry['high'])})"


def _row(cells: Sequence[object]) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def _table(header: Sequence[object], rows: Sequence[Sequence[object]]) -> list[str]:
    return [_row(header), _row(["---"] * len(header)), *(_row(row) for row in rows), ""]


def _names(document: Document) -> dict[str, str]:
    return {item["key"]: item["name"] for item in document["models"]}


def _distance_label(buffer_m: int) -> str:
    return "완충 없음" if buffer_m == 0 else f"{buffer_m / 1000:g}km"


# --- 첫머리 -------------------------------------------------------------------------------------


def _outside_zero(document: Document) -> list[tuple[str, int, Mapping[str, Any]]]:
    """대표 조건 전체 지수의 상위 15%·65% 차이 가운데 90% 범위가 0을 벗어난 것."""
    differences = by_buffer_of(document, ADOPTION_BUFFER_M)["differences"][FULL]
    return [
        (key.value, area, at_area(differences[key.value], area))
        for key in COMPARED_MODELS
        for area in ADOPTION_AREA_PERCENTS
        if not includes_zero(at_area(differences[key.value], area))
    ]


def _representative_summary(document: Document) -> str:
    """대표 조건(1km 완충) 전체 지수의 상위 15%·65% 차이를 한 문장으로.

    방향(높다·낮다)은 난수 시작값에 따른 폭 이상인 것만 `_beyond_spread`가 적는다.
    """
    names = _names(document)
    outside = _outside_zero(document)
    areas = "·".join(f"상위 {area}%" for area in ADOPTION_AREA_PERCENTS)
    start = f"대표 조건({ADOPTION_BUFFER_M / 1000:g}km 완충) 전체 지수의 {areas} 면적에서 "
    if not outside:
        return (
            start + "지금 방식과 견주면 세 모델 모두 차이의 90% 범위가 0을 포함해, 차이가 "
            "있다고 말할 수 없다."
        )
    listing = ", ".join(
        f"{names[key]} 상위 {area}%({signed(entry['difference'])}%p)"
        for key, area, entry in outside
    )
    rest = len(COMPARED_MODELS) * len(ADOPTION_AREA_PERCENTS) - len(outside)
    tail = f" 나머지 {rest}개 항목은 차이가 있다고 말할 수 없다." if rest else ""
    return start + f"지금 방식과 견주면, 차이의 90% 범위가 0을 벗어난 것은 {listing}이다.{tail}"


def _beyond_spread(document: Document) -> str:
    """0을 벗어난 차이 가운데 난수 시작값에 따른 폭 이상인 것을 방향과 함께 적는다."""
    names = _names(document)
    spread = seed_spread(document)
    found = ", ".join(
        f"{names[key]} 상위 {area}%({signed(entry['difference'])}%p, {direction(entry)})"
        for key, area, entry in _outside_zero(document)
        if exceeds_spread(entry, spread)
    )
    if not found:
        return "범위가 0을 벗어난 것 가운데 이 폭 이상인 것은 없다."
    return f"범위가 0을 벗어난 것 가운데 이 폭 이상인 것은 {found}다."


def _conclusion(document: Document) -> str:
    names = _names(document)
    compared = [names[key.value] for key in COMPARED_MODELS]
    met = [names[item["key"]] for item in document["adoption"]["models"] if item["met"]]
    adoption = (
        f"채택 기준(미리 정함)을 충족한 모델은 {', '.join(met)}이지만 이번 분석에는 적용하지 "
        "않았다."
        if met
        else "채택 기준(미리 정함)을 충족한 모델은 없다."
    )
    return (
        f"**결론.** 환경 유사도를 {', '.join(compared)}으로 바꿔 지금 위험도와 같은 공간 블록 "
        f"검증으로 견주었다. {_representative_summary(document)} "
        f"난수 시작값만 바꿔도 값이 최대 {seed_spread(document):.1f}%p 달라지므로, 그보다 작은 "
        "차이는 모델의 차이로 읽지 않는다. "
        f"{_beyond_spread(document)} {adoption} 공식 지수(`risk-1.0`)는 바꾸지 않았다."
    )


def _title(document: Document) -> list[str]:
    return [
        "# 모델 비교 — 환경 유사도를 기계학습 모델로 바꿔 보기",
        "",
        _conclusion(document),
        "",
        f"> 분석 ID `{document['analysis_id']}` · 지정유산 {document['site_count']}건 · 블록 "
        f"{document['block_count']}개 · {document['created_at']}(UTC) 실행. 이 문서는 "
        "`chigis compare-models`가 `data/build/model_comparison.json`에서 만든다. 값은 조사 "
        "우선순위를 비교하는 순위이며 참고 자료다.  ",
        f"> 표의 값은 빠진 유산 가운데 해당 면적에 들어온 비율(%)이고, 괄호는 블록을 "
        f"{document['bootstrap_runs']:,}번 복원 추출해 구한 {document['interval_percent']}% "
        "범위다. 차이는 `모델 − 지금 방식`(%p)이며 같은 추출로 구했다.",
        "",
    ]


# --- 방법 ---------------------------------------------------------------------------------------


def _settings_text(key: str, settings: Mapping[str, Any]) -> str:
    if key == ModelKey.CURRENT:
        return f"바꾸지 않음(`{settings['model_version']}`)"
    if key == ModelKey.RANDOM_FOREST:
        return (
            f"유산 {settings['heritage_samples']:,}·"
            f"배경 {settings['background_samples']:,}개(복원), "
            f"나무 {settings['n_estimators']}, min_samples_leaf {settings['min_samples_leaf']}, "
            f"max_features {settings['max_features']}, max_samples "
            f"max({settings['max_samples_floor']}, {settings['max_samples_per_site']}×남은 유산 수)"
        )
    if key == ModelKey.XGBOOST:
        unsampled = settings["subsample"] == 1 and settings["colsample_bytree"] == 1
        sampling = (
            "행·열 표본 추출 없음"
            if unsampled
            else f"subsample {settings['subsample']:g}, "
            f"colsample_bytree {settings['colsample_bytree']:g}"
        )
        return (
            f"유산 격자 전부(가중치 합 = 배경 수), 배경 {settings['background_samples']:,}개"
            f"(복원 없음), n_estimators {settings['n_estimators']}, "
            f"learning_rate {settings['learning_rate']:g}, tree_method {settings['tree_method']}, "
            f"grow_policy {settings['grow_policy']}, max_leaves {settings['max_leaves']}, "
            f"max_depth {settings['max_depth']}, "
            f"min_child_weight {settings['min_child_weight']:g}, "
            f"reg_lambda {settings['reg_lambda']:g}, {sampling}"
        )
    return str(settings["combine"])


def _purpose() -> list[str]:
    return [
        "## 1. 무엇을 왜 비교했나",
        "",
        "지금 위험도의 환경 유사도는 표고, 경사, 주변 저지대와의 높이 차, "
        "하천 거리를 구간으로 나눠 유산이 많이 놓인 구간일수록 높게 준 값이다. 이 자리를 "
        "기계학습 모델로 바꾸면 나아지는지, 지금과 똑같은 공간 블록 검증으로 견주었다. 결과가 "
        "좋든 나쁘든 그대로 적는다. 이 비교는 공식 지수와 `chigis build`의 산출물을 바꾸지 "
        "않는다.",
        "",
    ]


def _method(document: Document) -> list[str]:
    buffers = "·".join(f"{buffer_m / 1000:g}" for buffer_m in VALIDATION_BUFFERS_M)
    rows = [
        [item["name"], _settings_text(item["key"], item["settings"])] for item in document["models"]
    ]
    return [
        "## 2. 방법",
        "",
        f"- 5km 블록을 하나씩 빼고 완충 {buffers}km로 다시 계산했다. 평가하는 유산, "
        "완충, 블록 복원 추출은 지금 위험도의 검증과 같고, 지금 방식의 값이 `validation.json`과 "
        "모든 자리에서 같은지 먼저 확인했다.",
        "- 환경 유사도 자리만 모델의 값(육지 격자 안의 백분위)으로 바꾸고 근접도, 입지 규칙, 유형 "
        "가중치는 그대로 뒀다. 환경을 쓰지 않는 유형(표본이 적은 성곽·관아)은 모델도 쓰지 않는다.",
        "- 유형마다 그 유형 유산이 겹친 격자(가중치 = 몰림 보정 × 겹친 비율)와 배경 격자를 "
        "구별하도록 학습했다. 배경은 육지에서 고르게 뽑되 빼 놓은 블록과, 빼 놓은 유산(대표점)에서 "
        "완충 거리 안의 격자는 뺐다. 배경은 유산이 없다는 뜻이 아니며, 넓은 유산의 일부 격자는 "
        "배경으로 뽑힐 수 있다.",
        "- 입력은 표고, 경사, 주변 저지대와의 높이 차, 하천 거리(log1p)의 원래 값이고 구간으로 "
        "나누지 않았다.",
        f'- "{METHOD_LABELS[ENVIRONMENT_ONLY]}"는 근접도와 입지 규칙을 뺀 값이라, 환경 유사도를 '
        "바꾼 효과가 섞이지 않고 보인다.",
        "",
        *_table(["모델", "설정"], rows),
    ]


# --- 결과 ---------------------------------------------------------------------------------------


def _values_rows(document: Document, entry: Entry, method: str) -> list[list[str]]:
    names = _names(document)
    return [
        [
            names[key.value],
            *(_value(at_area(entry[method][key.value], a)) for a in TOP_AREA_PERCENTS),
        ]
        for key in MODEL_ORDER
    ]


def _change_rows(document: Document, entry: Entry, method: str) -> list[list[str]]:
    names = _names(document)
    differences = entry["differences"][method]
    return [
        [
            names[key.value],
            *(_change(at_area(differences[key.value], a)) for a in TOP_AREA_PERCENTS),
        ]
        for key in COMPARED_MODELS
    ]


def _representative(document: Document) -> list[str]:
    entry = by_buffer_of(document, ADOPTION_BUFFER_M)
    lines = [f"## 3. {ADOPTION_BUFFER_M / 1000:g}km 완충의 결과(대표)", ""]
    for number, method in enumerate((FULL, ENVIRONMENT_ONLY), start=1):
        lines += [f"### 3.{number} {METHOD_LABELS[method]}", ""]
        lines += _table(["모델", *_AREA_HEADERS], _values_rows(document, entry, method))
        lines += _table(["차이(%p)", *_AREA_HEADERS], _change_rows(document, entry, method))
    return lines


def _by_distance(document: Document) -> list[str]:
    names = _names(document)
    lines = ["## 4. 거리별 결과(상위 15%·65% 면적)", ""]
    number = 0
    for method in (FULL, ENVIRONMENT_ONLY):
        for area in ADOPTION_AREA_PERCENTS:
            number += 1
            values, changes = [], []
            for buffer_m in VALIDATION_BUFFERS_M:
                entry = by_buffer_of(document, buffer_m)
                label = _distance_label(buffer_m)
                values.append(
                    [label]
                    + [_value(at_area(entry[method][key.value], area)) for key in MODEL_ORDER]
                )
                changes.append(
                    [label]
                    + [
                        _change(at_area(entry["differences"][method][key.value], area))
                        for key in COMPARED_MODELS
                    ]
                )
            lines += [f"### 4.{number} {METHOD_LABELS[method]}, 상위 {area}% 면적", ""]
            lines += _table(["완충", *(names[key.value] for key in MODEL_ORDER)], values)
            lines += _table(["차이(%p)", *(names[key.value] for key in COMPARED_MODELS)], changes)
    return lines


def _sensitivity_summary(document: Document) -> str:
    rows = document["sensitivity"]
    sentences = [
        f"설정이나 난수 시작값을 바꾼 {len(rows)}가지에서 "
        "전체 지수와 지금 방식의 차이는 다음과 같다."
    ]
    for area in ADOPTION_AREA_PERCENTS:
        entries = [at_area(row["differences"][FULL], area) for row in rows]
        low = min(entry["difference"] for entry in entries)
        high = max(entry["difference"] for entry in entries)
        verdicts = [direction(entry) for entry in entries if not includes_zero(entry)]
        above = verdicts.count(HIGHER)
        sentences.append(
            f"상위 {area}% 면적에서는 {signed(low)}%p에서 {signed(high)}%p 사이였고, 90% 범위가 "
            f"0보다 큰 것은 {above}가지, 작은 것은 {len(verdicts) - above}가지였다."
        )
    return " ".join(sentences)


def _sensitivity(document: Document) -> list[str]:
    names = _names(document)
    entry = by_buffer_of(document, ADOPTION_BUFFER_M)
    base = (ModelKey.RANDOM_FOREST, ModelKey.XGBOOST)
    lines = [
        f"## 5. 민감도({ADOPTION_BUFFER_M / 1000:g}km 완충)",
        "",
        _sensitivity_summary(document),
        "",
    ]
    for number, method in enumerate((FULL, ENVIRONMENT_ONLY), start=1):
        values = [
            [
                f"{names[key.value]}(기본)",
                *(_value(at_area(entry[method][key.value], a)) for a in TOP_AREA_PERCENTS),
            ]
            for key in base
        ]
        values += [
            [row["name"], *(_value(at_area(row[method], a)) for a in TOP_AREA_PERCENTS)]
            for row in document["sensitivity"]
        ]
        changes = [
            [
                f"{names[key.value]}(기본)",
                *(
                    _change(at_area(entry["differences"][method][key.value], a))
                    for a in TOP_AREA_PERCENTS
                ),
            ]
            for key in base
        ]
        changes += [
            [
                row["name"],
                *(_change(at_area(row["differences"][method], a)) for a in TOP_AREA_PERCENTS),
            ]
            for row in document["sensitivity"]
        ]
        lines += [f"### 5.{number} {METHOD_LABELS[method]}", ""]
        lines += _table(["설정", *_AREA_HEADERS], values)
        lines += _table(["차이(%p)", *_AREA_HEADERS], changes)
    return lines


def _adoption(document: Document) -> list[str]:
    names = _names(document)
    results = document["adoption"]["models"]
    lines = [
        "## 6. 채택 기준과 충족 여부",
        "",
        "비교를 실행하기 전에 정한 기준이다.",
        "",
        f"> {document['adoption']['rule']}",
        "",
        *_table(
            ["모델", "충족"], [[names[r["key"]], "예" if r["met"] else "아니오"] for r in results]
        ),
    ]
    for result in results:
        lines += [
            f"**{names[result['key']]}**",
            "",
            *(f"- {reason}" for reason in result["reasons"]),
        ]
        lines.append("")
    lines += ["충족한 모델이 있어도 이번에는 지수를 바꾸지 않는다.", ""]
    return lines


def _findings(document: Document) -> list[str]:
    return ["## 7. 해석", "", *(f"- {line}" for line in document["findings"]), ""]


def _caveats(document: Document) -> list[str]:
    return ["## 8. 한계", "", *(f"- {line}" for line in document["caveats"]), ""]


def _reproduction(document: Document) -> list[str]:
    versions = ", ".join(f"{name} {value}" for name, value in document["package_versions"].items())
    return [
        "## 9. 다시 만드는 방법",
        "",
        "```bash",
        "cd backend",
        "uv sync                               # 모델 비교에 쓰는 패키지까지 설치한다",
        "uv run chigis build                   # data/build에 분석 결과를 만든다",
        "uv run chigis compare-models          # model_comparison.json과 이 문서를 만든다",
        "uv run chigis compare-models --check  # 문서가 결과 파일과 같은지만 확인한다",
        "```",
        "",
        "`scikit-learn`과 `xgboost-cpu`는 `models` 의존성 묶음에 있고 서버와 "
        f"`chigis build`에는 필요 없다. 난수 시작값은 {document['seed']}이고 결과는 "
        f"작업 프로세스 수(`--jobs`)와 관계없다. 이번 실행의 패키지 버전은 {versions}이다. "
        f"{_RUN_COST}",
        "",
    ]


def render_document(document: Document) -> str:
    """결과 파일의 내용만으로 문서 전체를 만든다."""
    lines = [
        *_title(document),
        *_purpose(),
        *_method(document),
        *_representative(document),
        *_by_distance(document),
        *_sensitivity(document),
        *_adoption(document),
        *_findings(document),
        *_caveats(document),
        *_reproduction(document),
    ]
    return "\n".join(lines)
