"""분석 산출물에서 `docs/MODEL_CARD.md`를 만든다(`chigis model-card`).

수치는 `data/build`의 risk_model.json, validation.json, manifest.json, features.json에서,
자료 제목은 카탈로그에서 읽는다. 코드에 적은 수치는 실행 시간·메모리 문장(`_RUN_COST`, 잰
날짜와 PC 사양을 함께 적는다)과 표본이 적은 줄의 기준뿐이다. `render_model_card`는 읽은
자료만으로 문서를 만든다.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from typing import Any, Final

from chigis import region
from chigis.catalog.manifest import sha256_of
from chigis.catalog.store import CatalogError, catalog_path, load_catalog
from chigis.geo.build import METADATA_FILE
from chigis.risk.errors import RiskInputError
from chigis.risk.manifest import MANIFEST_FILE
from chigis.risk.outputs import MODEL_FILE, VALIDATION_FILE
from chigis.risk.params import (
    ANALYSIS_ID_HEX_LENGTH,
    ANALYSIS_ID_PREFIX,
    HEADLINE_AREA_PERCENT,
    WIDE_AREA_PERCENT,
)

CARD_NAME: Final = "MODEL_CARD.md"
# 지정 연도 시험에서 시험 유산이 이보다 적은 줄은 참고만 한다고 표시한다.
SMALL_SAMPLE_SITES: Final = 20
NO_VALUE: Final = "—"
MINUS: Final = "−"
# 실행 시간과 메모리는 산출물에 기록되지 않아 따로 잰 값을 적는다. 다시 재면 여기를 고친다.
_RUN_COST: Final = (
    "2026-12-22에 12코어·12GB PC(WSL2)에서 `chigis build` 전체(지도 자료 단계 포함)를 한 번 잰 "
    "실행 시간은 약 4분 30초, 모든 프로세스의 최대 메모리 합(PSS)은 약 2GB였다."
)
# `chigis compare-models`가 만드는 문서. 저장소에 함께 두므로 조건 없이 적는다.
_COMPARISON_LINK: Final = (
    "기계학습 모델과의 비교는 [MODEL_COMPARISON.md](MODEL_COMPARISON.md)에 있다."
)
# 데이터셋마다 (쓰는 곳, 이용 조건). 제목은 카탈로그에서 읽는다.
_DATASET_NOTES: Final = {
    "khs_designated_boundary": (
        "유산 위치와 면적, 지정·보호구역 표시",
        "공공데이터포털 '이용허락범위 제한 없음'(공공누리 유형 표시는 미확인)",
    ),
    "khs_heritage_attributes": (
        "유산 유형 분류, 지정 연도",
        "**이용 조건 미확인**(재배포하지 않음)",
    ),
    "osm_gyeongju": (
        "시 경계(분석 범위), 하천까지의 거리",
        "ODbL 1.0, © OpenStreetMap contributors",
    ),
    "cop_dem_glo30": (
        "표고, 경사, 주변 저지대와의 높이 차",
        "Copernicus WorldDEM-30 이용 조건(고지 필수)",
    ),
    "esa_worldcover_2021": ("수면 제외, 산림·시가지 비율(신뢰도)", "CC BY 4.0"),
}
_METHOD_NAMES: Final = {
    "full": "전체 지수",
    "proximity_only": "근접도만",
    "environment_only": "환경 유사도만",
}
_COMPONENT_WORDS: Final = {"environment": "환경", "proximity": "근접", "rule": "규칙"}
_EXCLUSION_WORDS: Final = {
    "natural_heritage": "자연유산",
    "no_attributes": "속성 자료 없음",
    "no_category": "중분류 없음",
    "relocated": "옮겨진 유산",
    "no_land_cell": "육지 격자와 겹치지 않음",
}
_DEDUCTION_WORDS: Final = {
    "survey_history": "지표·발굴조사 이력",
    "geology": "지질·토양",
    "history_map": "과거 지도·옛길",
}
_METRIC_WORDS: Final = {
    "risk": "위험도",
    "confidence": "데이터 신뢰도",
    "uncertainty": "예측 불확실성",
    "environment": "환경 유사도",
}
_COUNT_WORDS: Final = {2: "두", 3: "세", 4: "네", 5: "다섯", 6: "여섯"}
_SITE_AREA_NOTE: Final = (
    "지정유산의 구역은 조사가 끝난 범위가 아니다. 지정·보호구역은 점수를 올리지 않고 따로 표시한다."
)
_BUILD_HINT: Final = "backend 폴더에서 `uv run chigis build`로 다시 만드세요."


@dataclass(frozen=True)
class CardSources:
    """문서를 만드는 데 읽은 자료."""

    model: dict[str, Any]
    validation: dict[str, Any]
    manifest: dict[str, Any]
    features: dict[str, Any]
    titles: dict[str, str]  # dataset_id → 카탈로그의 제목


# --- 읽기 ---------------------------------------------------------------------------------------


def _read_document(build_dir: Path, name: str) -> dict[str, Any]:
    path = build_dir / name
    if not path.is_file():
        hint = (
            f"검증 수치가 있어야 하므로 `--skip-validation` 없이 만드세요. {_BUILD_HINT}"
            if name == VALIDATION_FILE
            else _BUILD_HINT
        )
        raise RiskInputError(f"{name}이 없습니다: {path}. {hint}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RiskInputError(f"{name}을 읽을 수 없습니다: {error}") from error
    if not isinstance(document, dict):
        raise RiskInputError(f"{name}의 형식이 올바르지 않습니다. {_BUILD_HINT}")
    return document


def _check_same_run(build_dir: Path, documents: Mapping[str, Mapping[str, Any]]) -> None:
    """네 파일이 한 번의 분석에서 나왔는지 확인한다."""
    ids = {
        name: documents[name].get("analysis_id")
        for name in (MANIFEST_FILE, MODEL_FILE, VALIDATION_FILE)
    }
    if len(set(ids.values())) != 1:
        listing = ", ".join(f"{name} {value}" for name, value in ids.items())
        raise RiskInputError(f"분석 ID가 서로 다릅니다({listing}). {_BUILD_HINT}")
    # features.json에는 분석 ID가 없으므로 manifest에 적힌 SHA-256으로 같은 실행의 파일인지 본다.
    recorded = documents[MANIFEST_FILE].get("outputs", {})
    changed = [
        name
        for name in (MODEL_FILE, VALIDATION_FILE, METADATA_FILE)
        if recorded.get(name, {}).get("sha256") != sha256_of(build_dir / name)
    ]
    if changed:
        raise RiskInputError(
            f"{MANIFEST_FILE}의 기록과 다른 파일이 있습니다: {', '.join(changed)}. {_BUILD_HINT}"
        )


def _read_titles(data_dir: Path, dataset_ids: Sequence[str]) -> dict[str, str]:
    try:
        records = load_catalog(catalog_path(data_dir))
    except CatalogError as error:
        raise RiskInputError(str(error)) from error
    titles = {record.dataset_id: record.title for record in records}
    unknown = [i for i in dataset_ids if i not in titles or i not in _DATASET_NOTES]
    if unknown:
        raise RiskInputError(
            f"카탈로그에 제목이 없거나 설명을 모르는 데이터셋입니다: {', '.join(unknown)}"
        )
    return titles


def load_card_sources(data_dir: Path) -> CardSources:
    """`data_dir`의 분석 산출물과 카탈로그를 읽는다. 빠졌거나 서로 맞지 않으면 RiskInputError."""
    build_dir = data_dir / "build"
    documents = {
        name: _read_document(build_dir, name)
        for name in (MANIFEST_FILE, MODEL_FILE, VALIDATION_FILE, METADATA_FILE)
    }
    _check_same_run(build_dir, documents)
    manifest = documents[MANIFEST_FILE]
    return CardSources(
        model=documents[MODEL_FILE],
        validation=documents[VALIDATION_FILE],
        manifest=manifest,
        features=documents[METADATA_FILE],
        titles=_read_titles(data_dir, list(manifest["inputs"])),
    )


# --- 표기 ---------------------------------------------------------------------------------------


def _number(value: float | None, digits: int = 1) -> str:
    if value is None:
        return NO_VALUE
    text = f"{abs(value):.{digits}f}"
    return MINUS + text if value < 0 and float(text) != 0 else text


def _signed(value: float | None) -> str:
    if value is None:
        return NO_VALUE
    text = f"{abs(value):.1f}"
    if float(text) == 0:
        return "0.0"
    return ("+" if value > 0 else MINUS) + text


def _ranged(entry: Mapping[str, Any]) -> str:
    """비율과 90% 범위."""
    if entry["site_percent"] is None:
        return NO_VALUE
    if entry["low"] is None:
        return _number(entry["site_percent"])
    return f"{_number(entry['site_percent'])} ({_number(entry['low'])}–{_number(entry['high'])})"


def _very_low(entry: Mapping[str, Any]) -> str:
    """상위 65% 면적 밖('매우 낮음')에 있던 비율. 범위의 아래위가 뒤바뀐다."""
    if entry["site_percent"] is None:
        return NO_VALUE
    share = _number(100 - entry["site_percent"])
    if entry["low"] is None:
        return share
    return f"{share} ({_number(100 - entry['high'])}–{_number(100 - entry['low'])})"


def _difference(entry: Mapping[str, Any]) -> str:
    if entry["difference"] is None:
        return NO_VALUE
    return f"{_signed(entry['difference'])} ({_signed(entry['low'])}~{_signed(entry['high'])})"


def _at(captured: Sequence[Mapping[str, Any]], area: int) -> Mapping[str, Any]:
    return next(entry for entry in captured if entry["area_percent"] == area)


def _km(metres: float) -> str:
    return f"{metres / 1000:g}"


def _count_word(count: int) -> str:
    return _COUNT_WORDS.get(count, str(count))


def _row(cells: Sequence[object]) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def _table(header: Sequence[object], rows: Sequence[Sequence[object]]) -> list[str]:
    return [_row(header), _row(["---"] * len(header)), *(_row(row) for row in rows)]


def _areas(sources: CardSources) -> tuple[list[int], list[str]]:
    """검증 표의 면적 비율과 머리글."""
    areas: list[int] = sources.model["parameters"]["validation"]["top_area_percents"]
    headers = [f"상위 {area}%" + (" 면적" if i == 0 else "") for i, area in enumerate(areas)]
    return areas, headers


# --- 절 -----------------------------------------------------------------------------------------


def _title(sources: CardSources) -> list[str]:
    manifest = sources.manifest
    return [
        f"# 모델 카드 — CHIGIS 위험도 지수 `{manifest['model_version']}`",
        "",
        "> 이 문서의 수치는 `chigis build`가 만든 `risk_model.json`, `validation.json`, "
        "`manifest.json`, `features.json`에서 옮겼다(실행 시간과 메모리만 실행 기록에서 적었다). "
        f"분석 ID `{manifest['analysis_id']}`, 피처 버전 `{manifest['feature_set_version']}`, "
        f"{manifest['created_at'][:10]}(UTC) 실행.  ",
        f"> 데이터 상태는 `{manifest['data_status']}`이다. 위험도는 **조사 우선순위를 돕는 참고 "
        "지수**이며 유적 발견 확률이 아니다.",
        "",
    ]


def _purpose(sources: CardSources) -> list[str]:
    grid = sources.model["grid"]
    city = region.current().names.ko
    return [
        "## 1. 목적과 쓰지 말아야 할 용도",
        "",
        f"{city} 육지 {grid['cell_count']:,}개 격자({grid['cell_size_m']}m, {grid['crs']})마다 "
        "**알려진 지정유산의 입지와 거리**를 근거로 조사 우선순위를 서로 비교하는 지수다. 위험도, "
        "데이터 신뢰도, 예측 불확실성을 따로 계산해 함께 보여 준다. 방법 결정은 "
        "[ADR-0004](DECISIONS/0004-risk-index.md)에 있다.",
        "",
        "다음 용도로는 쓰지 않는다.",
        "",
        "- 특정 지점에 유적이 있다거나 없다고 판단하는 것",
        "- 점수를 유적을 발견할 확률이나 예측 성능으로 읽는 것",
        "- 점수가 낮다는 이유로 조사를 생략하는 것",
        "- 인허가·보존·법적 결정의 근거로 삼는 것. 최종 판단은 관계 기관과 전문가가 한다",
        "- 개발 뒤의 영향이나 매장 유산의 훼손 가능성을 예측하는 것",
        f"- {city} 밖이나 다른 시대·유형의 유적에 그대로 적용하는 것",
        "",
    ]


def _data_sources(sources: CardSources) -> list[str]:
    rows = [
        [f"`{key}`", sources.titles[key], *_DATASET_NOTES[key]]
        for key in sources.manifest["inputs"]
    ]
    return [
        "## 2. 입력 자료",
        "",
        *_table(["데이터셋", "내용", "쓰는 곳", "이용 조건"], rows),
        "",
        "출처 주소와 고지 문구는 [DATA_CATALOG.md](DATA_CATALOG.md)에 있고, 이번 실행에 쓴 "
        "파일의 SHA-256과 수집일은 `manifest.json`에 기록한다. 모든 자료는 실제 자료(`real`)이며 "
        "가상 자료를 섞지 않았다.",
        "",
    ]


def _method(sources: CardSources) -> list[str]:
    model, parameters = sources.model, sources.model["parameters"]
    types = model["heritage_types"]
    names = ", ".join(t["name"] for t in types)
    ruled = ", ".join(t["name"] for t in types if t["key"] in model["rule"]["types"])
    small = ", ".join(t["name"] for t in types if t["small_sample"])
    radius = sources.features["processing"]["neighborhood_radius_m"]
    rows = [
        [
            t["name"],
            t["site_count"],
            f"{t['effective_site_count']:.2f}",
            f"{t['weight'] * 100:.1f}%",
            ", ".join(_COMPONENT_WORDS[c] for c in t["components"]),
        ]
        for t in types
    ]
    return [
        "## 3. 계산 방법 요약",
        "",
        f"- **유형**: {names}의 {_count_word(len(types))} 가지(국가유산청 분류 기준).",
        f"- **요소**: 환경 유사도(표고·경사·반경 {radius:g}m 최저점과의 높이 차·하천 거리의 구간별 "
        f"`ln(유산 비율 ÷ 면적 비율)` 평균, 가상 표본 {parameters['alpha']:g}건), 근접도(같은 유형 "
        f"유산까지의 거리 d에 대한 `exp(−d ÷ {_km(parameters['decay_m'])}km)`의 합), 입지 규칙"
        f"(울산 선사 생활유적 연구의 등급표, {ruled}에만).",
        "- **점수**: 요소 값을 육지 격자 안의 백분위로 바꿔 같은 비중으로 평균하고 다시 백분위로 "
        "바꾼 것이 유형 점수다. 종합 점수는 유형 점수를 유효 유산 수로 가중 평균해 다시 백분위로 "
        "바꾼 값이다.",
        f"- **몰림 보정**: 같은 유형이 {parameters['cluster_radius_m']:g}m 안에 몰려 있으면 "
        "그 수로 나눠 센다. 넓은 유산은 겹치는 격자에 면적 비율로 나눈다.",
        f"- **표본이 적은 유형**: {parameters['min_sample_for_environment']}건 미만이면 환경 "
        f"유사도를 쓰지 않는다{f'({small})' if small else ''}.",
        "",
        *_table(["유형", "유산 수", "유효 유산 수", "종합 가중치", "쓰는 요소"], rows),
        "",
        _used_sites(sources),
        "",
    ]


def _used_sites(sources: CardSources) -> str:
    model = sources.model
    used = sum(1 for site in model["sites"] if site["used"])
    total = len(model["sites"])
    counted = sum(t["site_count"] for t in model["heritage_types"])
    if not used == counted == sources.validation["site_count"]:
        raise RiskInputError(f"산출물의 유산 수가 서로 다릅니다. {_BUILD_HINT}")
    dropped = ", ".join(
        f"{_EXCLUSION_WORDS[item['reason']]} {item['count']}"
        for item in model["exclusions"]
        if item["count"]
    )
    excluded = f"뺀 {total - used}건: {dropped}." if dropped else "뺀 유산은 없다."
    cells = model["grid"]["cell_count"]
    return (
        f"대상 유산은 {total}건 가운데 {used}건을 썼다. {excluded} 육지 분석 격자는 "
        f"{cells:,}개({sources.features['land_area_km2']:,}km², 수면이라 뺀 격자 "
        f"{sources.features['water_excluded_count']:,}개)다."
    )


def _block_validation(sources: CardSources) -> list[str]:
    validation = sources.validation
    areas, headers = _areas(sources)
    interval = validation["interval_percent"]
    buffer = _km(validation["representative_buffer_m"])
    captured = validation["captured"]
    unbuffered = next(b for b in validation["other_buffers"] if b["buffer_m"] == 0)["captured"]
    comparisons = {c["key"]: c for c in validation["comparisons"]}
    random = comparisons["random"]["captured"]
    others = [c for c in validation["comparisons"] if c["key"] != "random"]
    conditions = [
        ["무작위일 때(면적 비율)", *(_number(_at(random, a)["site_percent"]) for a in areas)],
        [f"**완충 {buffer}km (대표)**", *(f"**{_ranged(_at(captured, a))}**" for a in areas)],
        ["완충 없음", *(_ranged(_at(unbuffered, a)) for a in areas)],
    ]
    components = [
        ["전체", *(_ranged(_at(captured, a)) for a in areas)],
        *([c["name"], *(_ranged(_at(c["captured"], a)) for a in areas)] for c in others),
    ]
    differences = [
        [comparisons[d["key"]]["name"], *(_difference(_at(d["captured"], a)) for a in areas)]
        for d in validation["differences"]
    ]
    types = [
        [t["name"], t["site_count"], *(_ranged(_at(t["captured"], a)) for a in areas)]
        for t in validation["types"]
    ]
    return [
        f"## 4. 검증 ({_km(validation['block_size_m'])}km 블록을 하나씩 빼기)",
        "",
        f"시를 {_km(validation['block_size_m'])}km 블록으로 나눠 한 블록의 유산을 모두 뺀 채 다시 "
        f"계산하고, 빠진 유산이 점수 상위 면적에 들어온 비율을 본다(유산 {validation['site_count']}"
        f"건, 블록 {validation['block_count']}개). 근접도 때문에 부풀려지지 않도록 **빠진 유산에서 "
        f"{buffer}km 안의 유산도 함께 뺀 결과**를 대표로 한다. 괄호는 블록을 "
        f"{validation['bootstrap_runs']:,}번 복원 추출해 구한 {interval}% 범위다.",
        "",
        *_table(["조건 (빠진 유산 가운데 들어온 비율, %)", *headers], conditions),
        "",
        f"### 4.1 요소별 기여 (완충 {buffer}km)",
        "",
        *_table(["쓴 요소", *headers], components),
        "",
        f"전체 지수에서 비교 기준을 뺀 차이(%p)와 {interval}% 범위:",
        "",
        *_table(["비교 기준", *headers], differences),
        "",
        f"### 4.2 유형별 (완충 {buffer}km)",
        "",
        *_table(["유형", "유산 수", *headers], types),
        "",
        "### 4.3 해석",
        "",
        *(f"- {sentence}" for sentence in validation["findings"]),
        "",
        "**이 검증의 한계**: " + " ".join(validation["caveats"]),
        "",
        _COMPARISON_LINK,
        "",
    ]


def _far_places(sources: CardSources) -> list[str]:
    validation, model = sources.validation, sources.model
    lines = [
        "## 5. 알려진 유산에서 먼 곳",
        "",
        f"위의 대표 수치는 {_km(validation['representative_buffer_m'])}km 밖 어딘가에 알려진 "
        "유산이 있는 상황에서 잰 것이다. 빼는 거리를 넓혀 가까운 곳에 알려진 유산이 전혀 없는 "
        "상황을 만들면 결과가 달라진다. 값은 빠진 유산이 해당 면적에 들어온 비율(%)이며 괄호는 "
        f"{validation['interval_percent']}% 범위다.",
    ]
    for area in (HEADLINE_AREA_PERCENT, WIDE_AREA_PERCENT):
        rows = [
            [
                "뺀 거리 없음" if d["buffer_m"] == 0 else f"{_km(d['buffer_m'])}km",
                *(_ranged(_at(d[key], area)) for key in _METHOD_NAMES),
                d["sites_left_min"],
            ]
            for d in validation["by_distance"]
        ]
        header = [
            "이 거리 안의 유산을 모두 뺌",
            *_METHOD_NAMES.values(),
            "블록마다 남은 유산(최소)",
        ]
        lines += ["", f"상위 {area}% 면적 (무작위 {area}%):", "", *_table(header, rows)]
    first, *rest = model["summary"]["far_from_sites"]
    shares = (
        f"{first['cell_percent']:.1f}%가 가장 가까운 분석 유산에서 {_km(first['distance_m'])}km"
    )
    shares += " 넘게" + "".join(
        f", {item['cell_percent']:.1f}%가 {_km(item['distance_m'])}km 넘게" for item in rest
    )
    deduction = model["parameters"]["confidence"]
    return [
        *lines,
        "",
        f"- **{_km(first['distance_m'])}km 안에 알려진 유산이 없는 곳의 낮은 위험도는 유산이 "
        "없다는 근거가 아니다. 환경 유사도를 함께 확인해야 한다.** 위험도의 높은 등급은 대부분 "
        "알려진 유산과의 거리에서 나오기 때문이다.",
        f"- 육지 격자의 {shares} 떨어져 있다.",
        f"- 멀수록 데이터 신뢰도를 낮추는 감점({_km(deduction['distance_free_m'])}–"
        f"{_km(deduction['distance_full_m'])}km, "
        f"최대 {deduction['distance_points_at_full']:g}점)은 이 결과와 방향이 같다.",
        "",
    ]


def _sample_note(site_count: int) -> str:
    return "표본이 적어 참고만" if site_count < SMALL_SAMPLE_SITES else ""


def _year_tests(sources: CardSources) -> list[str]:
    validation = sources.validation
    years = validation["by_year"]
    areas, headers = _areas(sources)
    interval = validation["interval_percent"]
    apart = _km(years[0]["later_apart"]["min_distance_m"])

    def totals(group: str) -> list[str]:
        rows = [
            [
                f"{item['known_until']}년까지 {item['known_count']}건",
                f"{item[group]['site_count']}건 ({item[group]['block_count']}블록)",
                *(_ranged(_at(item[group]["full"], a)) for a in areas),
                _sample_note(item[group]["site_count"]),
            ]
            for item in years
        ]
        return _table(["계산에 쓴 유산", "시험 유산", *headers, "비고"], rows)

    lines = [
        "## 6. 지정 연도 기준 시험",
        "",
        "어느 해까지 지정된 유산만으로 계산하고(같은 해 포함), 그 뒤에 지정된 유산이 어디에 "
        f"놓이는지 본다. 유리한 시점만 고르지 않도록 {_count_word(len(years))} 시점을 모두 적는다. "
        f"괄호의 {interval}% 범위는 시험 유산이 속한 블록을 복원 추출해 구했다. **시험 유산이 "
        f"{SMALL_SAMPLE_SITES}건보다 적은 줄은 표본이 적어 참고만 한다.**",
        "",
        "### 6.1 그 뒤에 지정된 유산 전체 (전체 지수)",
        "",
        *totals("later"),
        "",
        f"### 6.2 그 가운데 계산에 쓴 유산에서 {apart}km 넘게 떨어진 것 (전체 지수)",
        "",
        *totals("later_apart"),
        "",
        "### 6.3 요소별 비교",
        "",
        f"'상위 {HEADLINE_AREA_PERCENT}%'는 상위 {HEADLINE_AREA_PERCENT}% 면적에 들어온 비율, "
        f"'매우 낮음'은 100 − (상위 {WIDE_AREA_PERCENT}% 면적 비율)이다. 단위는 %, 괄호는 "
        f"{interval}% 범위다.",
    ]
    comparisons = (
        (f"상위 {HEADLINE_AREA_PERCENT}% 면적", _ranged, HEADLINE_AREA_PERCENT),
        ("매우 낮음", _very_low, WIDE_AREA_PERCENT),
    )
    for title, formatted, area in comparisons:
        rows = [
            [
                f"{item['known_until']}년 · {label} {item[group]['site_count']}건",
                *(formatted(_at(item[group][key], area)) for key in _METHOD_NAMES),
                _sample_note(item[group]["site_count"]),
            ]
            for group, label in (("later", "전체"), ("later_apart", f"{apart}km 밖"))
            for item in years
        ]
        header = ["기준 · 시험 유산", *_METHOD_NAMES.values(), "비고"]
        lines += ["", f"{title}:", "", *_table(header, rows)]
    return [
        *lines,
        "",
        "지정된 해는 발견된 해가 아니다. 이미 알려져 있던 유산이 나중에 지정된 경우가 많으므로 "
        "새로운 유적을 찾는 능력을 잰 것은 아니다. 지정 연도를 알 수 없어 이 시험에서만 뺀 "
        f"유산은 {validation['sites_without_designation_year']}건이다.",
        "",
    ]


def _three_metrics(sources: CardSources) -> list[str]:
    model = sources.model
    metrics = {m["key"]: m for m in model["metrics"]}
    summary, parameters = model["summary"], model["parameters"]
    levels = len(metrics["risk"]["classes"])
    rows = [
        [
            metrics[key]["name"],
            metrics[key]["description"],
            f"{_number(summary[key]['quantiles']['p50'])} "
            f"({_number(summary[key]['quantiles']['p5'])}–"
            f"{_number(summary[key]['quantiles']['p95'])})",
            *(
                f"{c['label']} {share:.1f}%"
                for c, share in zip(
                    metrics[key]["classes"], summary[key]["level_percent"], strict=True
                )
            ),
        ]
        for key in ("risk", "confidence", "uncertainty")
    ]
    header = ["지표", "뜻", "중앙값 (5–95% 분위)", *(f"등급 {i}" for i in range(1, levels + 1))]
    deduction = parameters["confidence"]
    city = ", ".join(
        f"{_DEDUCTION_WORDS[d['key']]} {d['points']:g}점"
        for d in model["confidence"]["city_deductions"]
    )
    uncertainty = parameters["uncertainty"]
    low, high = uncertainty["spread_percentiles"]
    correlations = [
        [
            f"{_METRIC_WORDS[c['a']]} – {_METRIC_WORDS[c['b']]}",
            _number(c["spearman"], 2),
        ]
        for c in sources.validation["rank_correlations"]
    ]
    return [
        "## 7. 세 지표의 뜻과 서로의 관계",
        "",
        *_table(header, rows),
        "",
        f"등급 1–{levels}의 비율은 육지 격자 가운데 해당 등급의 비율이다.",
        "",
        f"- **데이터 신뢰도**는 {model['confidence']['start']:g}점에서 시 전체 "
        f"감점({city})과 격자별 감점(산림 비율 × {deduction['tree_points_at_full']:g}, "
        f"시가지 비율 × {deduction['built_points_at_full']:g}, 가까운 유산까지의 거리 "
        f"0–{deduction['distance_points_at_full']:g})을 뺀 값이다. 감점 폭은 측정값이 아니라 "
        "공개한 판단 규칙이다. 격자마다 감점 이유를 함께 저장한다.",
        f"- **예측 불확실성**은 요소 비중·감쇠 거리·가상 표본 크기·유산 표본을 바꿔 "
        f"{uncertainty['runs']:,}번 다시 계산한 종합 점수의 상위 {100 - high:g}%와 하위 {low:g}%의 "
        "차이다(시작값 고정). 모형 가정에 따른 흔들림만 나타내며, 자료에 없는 유산 때문에 생기는 "
        "불확실성은 담지 못한다.",
        f"- **종합 환경 유사도**(`{model['environment']['column']}`)는 지표가 아니라 위험도의 환경 "
        f"요소만 떼어 본 보조 값이다. "
        f"중앙값 {_number(summary['environment']['quantiles']['p50'])}, 등급 경계는 위험도와 같다.",
        "",
        "순위 상관(Spearman, 격자별 점수):",
        "",
        *_table(["두 값", "순위 상관"], correlations),
        "",
        "신뢰도는 위험도와 따로 계산하지만 둘 다 알려진 유산까지의 거리를 쓰고, 유산이 평지와 "
        "시가지 주변에 몰려 있어 함께 높아지는 경향이 있다. 위험도와 신뢰도가 함께 낮은 곳은 "
        "'유산이 없다'가 아니라 '비교할 근거가 적다'로 읽어야 한다.",
        "",
    ]


def _limits(sources: CardSources) -> list[str]:
    return [
        "## 8. 한계",
        "",
        *(f"- {line}" for line in sources.model["limitations"]),
        f"- {_SITE_AREA_NOTE}",
        "",
    ]


def _reproduction(sources: CardSources) -> list[str]:
    seed = sources.model["parameters"]["uncertainty"]["seed"]
    return [
        "## 9. 재현 방법",
        "",
        "```bash",
        "cd backend",
        f"uv run chigis fetch --only {' '.join(sources.manifest['inputs'])}",
        "uv run chigis build                      # data/build에 결과를 만든다",
        "uv run chigis model-card                 # 결과에서 이 문서를 다시 만든다",
        "```",
        "",
        f"분석에 쓰는 내용과 매개변수가 같으면 분석 ID(`{ANALYSIS_ID_PREFIX}` + 분석에 쓰는 "
        f"내용·매개변수·모델 버전의 SHA-256 앞 {ANALYSIS_ID_HEX_LENGTH}자리), `risk.parquet`, "
        "`validation.json`이 같다. `risk_model.json`과 `manifest.json`에는 원본 파일의 SHA-256과 "
        f"수집일이 들어 있어 다를 수 있다. 난수 시작값은 {seed}이고 결과는 작업 프로세스 수와 "
        f"관계없다. {_RUN_COST} 원본 자료를 다시 받으면 내용이 바뀌어 결과와 분석 ID가 달라질 수 "
        "있다.",
        "",
        "모델의 구성이나 수치를 바꿀 때는 `risk/params.py`의 `MODEL_VERSION`, ADR-0004, 이 문서를 "
        "함께 고친다. 검증 결과를 좋게 만들려고 값을 바꾸지 않는다.",
        "",
    ]


def render_model_card(sources: CardSources) -> str:
    """읽은 자료로 문서 전체를 만든다."""
    sections = (
        _title,
        _purpose,
        _data_sources,
        _method,
        _block_validation,
        _far_places,
        _year_tests,
        _three_metrics,
        _limits,
        _reproduction,
    )
    return "\n".join(line for section in sections for line in section(sources))


def first_difference(current: str, expected: str) -> str | None:
    """처음 다른 줄을 알리는 문장. 같으면 None(줄 끝 문자의 차이는 다른 것으로 보지 않는다)."""
    lines = zip_longest(current.splitlines(), expected.splitlines())
    for number, (have, want) in enumerate(lines, start=1):
        if have != want:
            shown = ["(줄 없음)" if line is None else line for line in (have, want)]
            return f"{number}번째 줄이 다릅니다.\n  문서: {shown[0]}\n  결과: {shown[1]}"
    return None
