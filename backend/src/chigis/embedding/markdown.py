"""`docs/EMBEDDING_COMPARISON.md`. 모든 수치는 결과 파일(`embedding.json`)의 것만 적는다."""

from collections.abc import Sequence
from typing import Final

from chigis.compare.params import ADOPTION_BUFFER_M
from chigis.compare.payload import METHOD_LABELS, direction, includes_zero, signed
from chigis.embedding.evaluate import OWN, RING
from chigis.embedding.payload import AREAS_JUDGED, CURRENT, NAMES
from chigis.embedding.result import ByBuffer, Captured, Difference, EmbeddingDocument
from chigis.risk.params import TOP_AREA_PERCENTS
from chigis.risk.validation import ENVIRONMENT_ONLY, FULL

DOCUMENT_NAME: Final = "EMBEDDING_COMPARISON.md"
_TITLE: Final = "# 위성 임베딩 비교 — 환경 유사도를 사전학습 임베딩 분류기로 바꿔 보기"
_MODELS: Final = (CURRENT, RING, OWN)
_COMPARED: Final = (RING, OWN)


def _km(buffer_m: int) -> str:
    return f"{buffer_m / 1000:g}km"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + " --- |" * len(header),
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def _share(entry: Captured) -> str:
    return f"{entry.site_percent:.1f} ({entry.low:.1f}–{entry.high:.1f})"


def _change(entry: Difference) -> str:
    return f"{signed(entry.difference)} ({signed(entry.low)}~{signed(entry.high)})"


def _area_headers(first: Sequence[str]) -> list[str]:
    return [*first, *(f"상위 {area}% 면적" for area in TOP_AREA_PERCENTS)]


def _by_area[T: (Captured, Difference)](items: Sequence[T]) -> list[T]:
    by_percent = {item.area_percent: item for item in items}
    return [by_percent[area] for area in TOP_AREA_PERCENTS]


def _captured(row: ByBuffer, method: str, key: str) -> list[Captured]:
    by_model = row.full if method == FULL else row.environment_only
    values: list[Captured] = getattr(by_model, key)
    return _by_area(values)


def _differences(row: ByBuffer, method: str, key: str) -> list[Difference]:
    by_model = row.differences.full if method == FULL else row.differences.environment_only
    values: list[Difference] = getattr(by_model, key)
    return _by_area(values)


def _at(row: ByBuffer, key: str, area: int) -> tuple[Captured, Captured, Difference]:
    """전체 지수에서 (지금 방식, 모델, 차이)의 `area`% 항목."""
    place = TOP_AREA_PERCENTS.index(area)
    return (
        _captured(row, FULL, CURRENT)[place],
        _captured(row, FULL, key)[place],
        _differences(row, FULL, key)[place],
    )


def _representative(document: EmbeddingDocument) -> ByBuffer:
    return next(row for row in document.by_buffer if row.buffer_m == ADOPTION_BUFFER_M)


def _conclusion(document: EmbeddingDocument) -> str:
    row = _representative(document)
    met = "충족했지만" if document.adoption.models[0].met else "충족하지 않았고"
    sentences = [
        "환경 유사도를 위성 임베딩의 둘레 값으로 다시 학습한 분류기로 바꾸는 방법은 미리 정한 "
        f"채택 기준을 {met}, 공식 지수(`{document.model_version}`)는 바꾸지 않았다."
    ]
    lead = f"대표 조건({_km(ADOPTION_BUFFER_M)} 완충, {METHOD_LABELS[FULL]})에서 "
    for area in AREAS_JUDGED:
        current, ring, difference = _at(row, RING, area)
        entry = difference.model_dump()
        spread = (
            f"{signed(difference.difference)}%p, {document.interval_percent}% 범위 "
            f"{signed(difference.low)}~{signed(difference.high)}%p"
        )
        shares = (
            f"{lead}상위 {area}% 면적에 들어온 지정유산은 지금 방식 {current.site_percent:.1f}%, "
            f"둘레 값 {ring.site_percent:.1f}%"
        )
        if includes_zero(entry):
            sentences.append(f"{shares}이며 차이({spread})가 있다고 말할 수 없다.")
        else:
            sentences.append(f"{shares}로 둘레 값이 {direction(entry)}(차이 {spread}).")
        lead = ""
    return " ".join(sentences)


def _method_tables(row: ByBuffer, method: str) -> list[str]:
    shares = _table(
        _area_headers(["방법"]),
        [[NAMES[key], *map(_share, _captured(row, method, key))] for key in _MODELS],
    )
    changes = _table(
        _area_headers(["차이(%p)"]),
        [[NAMES[key], *map(_change, _differences(row, method, key))] for key in _COMPARED],
    )
    return [*shares, "", *changes]


def _distance_tables(document: EmbeddingDocument, method: str) -> list[str]:
    shares = _table(
        _area_headers(["완충", "방법"]),
        [
            [_km(row.buffer_m), NAMES[key], *map(_share, _captured(row, method, key))]
            for row in document.by_buffer
            for key in _MODELS
        ],
    )
    changes = _table(
        _area_headers(["완충", "차이(%p)"]),
        [
            [_km(row.buffer_m), NAMES[key], *map(_change, _differences(row, method, key))]
            for row in document.by_buffer
            for key in _COMPARED
        ],
    )
    return [*shares, "", *changes]


def render_document(document: EmbeddingDocument) -> str:
    source, stats = document.source, document.features
    judged = document.adoption.models[0]
    skipped = document.adoption.not_applied[0]
    representative = _representative(document)
    buffers = "·".join(f"{row.buffer_m / 1000:g}" for row in document.by_buffer)
    ring = next(model for model in document.models if model.key == RING)
    background = ring.settings["background_samples"]
    alpha = ring.settings["alpha"]
    lines = [
        _TITLE,
        "",
        f"**결론.** {_conclusion(document)}",
        "",
        f"> 분석 ID `{document.analysis_id}` · 지정유산 {document.site_count}건 · 블록 "
        f"{document.block_count}개 · {document.created_at.isoformat()}(UTC) 실행. 이 문서는 "
        "`python -m chigis.embedding`이 `data/embedding/embedding.json`에서 만든다. 값은 조사 "
        "우선순위를 비교하는 순위이며 참고 자료다.  ",
        "> 표의 값은 빠진 유산 가운데 해당 면적에 들어온 비율(%)이고, 괄호는 블록을 "
        f"{document.bootstrap_runs:,}번 복원 추출해 구한 {document.interval_percent}% 범위다. "
        "차이는 `모델 − 지금 방식`(%p)이며 같은 추출로 구했다.",
        "",
        f"## 1. {_km(ADOPTION_BUFFER_M)} 완충의 결과(대표)",
        "",
        f"### 1.1 {METHOD_LABELS[FULL]}",
        "",
        *_method_tables(representative, FULL),
        "",
        f"### 1.2 {METHOD_LABELS[ENVIRONMENT_ONLY]}",
        "",
        *_method_tables(representative, ENVIRONMENT_ONLY),
        "",
        "## 2. 무엇을 비교했나",
        "",
        "지금 위험도의 환경 유사도(표고, 경사, 주변 저지대와의 높이 차, 하천 거리를 구간으로 "
        "나눈 값)를, 공개된 사전학습 위성 임베딩 위에 지정유산 위치로 다시 학습한 분류기"
        "(전이학습)의 값으로 바꾸면 나아지는지 모델 비교(MODEL-001)와 같은 공간 블록 검증으로 "
        "견주었다. 공식 지수와 `chigis build`의 산출물은 바꾸지 않는다.",
        "",
        f"- {document.block_size_m / 1000:g}km 블록을 하나씩 빼고 완충 {buffers}km로 다시 "
        "계산했다. 지금 방식의 값이 `validation.json`과 모든 자리에서 같은지 먼저 확인했다.",
        "- 환경 유사도 자리만 분류기의 값(육지 격자 안의 백분위)으로 바꾸고 근접도, 입지 규칙, "
        "유형 가중치는 그대로 뒀다. 환경을 쓰지 않는 유형은 분류기도 쓰지 않는다.",
        f"- 분류기는 유형마다 따로 학습한 로지스틱 회귀(L2, alpha {alpha:g})다. 남은 유산의 "
        f"격자 전부와 배경 격자 {background:,}칸을 구별하며, 유산 쪽과 배경 쪽의 가중치 합을 같게 "
        "맞췄다. 배경에서 빼 놓은 블록과, 빼 놓은 유산에서 완충 거리 안의 격자는 뺐다.",
        "- 채택 기준은 결과를 보기 전에 둘레 값에만 적용하기로 정했다. 설정은 한 가지만 썼고 "
        "결과를 본 뒤에 바꾸지 않았다.",
        "",
        *_table(["방법", "설명"], [[model.name, model.description] for model in document.models]),
        "",
        "## 3. 자료와 특징",
        "",
        f"- 자료: {source.title} {source.year}년, {source.resolution_m}m 화소마다 "
        f"{source.dimensions}개 값. 이용 조건 {source.license}. {' '.join(source.attribution)} "
        f"(배포: {source.source_url})",
        f"- 받은 파일의 SHA-256: `{source.file_sha256}`",
        f"- **둘레 값**: 격자 중심에서 {stats.ring_inner_m}m 초과 {stats.ring_outer_m}m 이하인 "
        "화소의 평균. 지정·보호구역에 닿은 화소는 뺀다(정비된 모습을 배우지 않게 한다). 유효한 "
        f"둘레 화소의 {stats.zone_share_limit_percent}%를 넘게 구역이 차지하는 격자는 빼지 않고 "
        "평균한다.",
        "- **자기 칸 값**: 격자 100m 안 화소의 평균. 구역을 빼지 않으며 참고로만 싣는다.",
        "",
        *_table(
            ["통계", "값"],
            [
                ["격자 수", f"{stats.cells:,}"],
                ["구역을 빼지 않고 평균한 격자", f"{stats.zone_not_excluded_cells:,}"],
                [
                    "격자마다 유효한 둘레 화소 수(최솟값 · 중앙값)",
                    f"{stats.ring_valid_pixels_min:,} · {stats.ring_valid_pixels_median:,.1f}",
                ],
                ["둘레 화소 가운데 구역 화소", f"{stats.zone_pixel_percent:.1f}%"],
            ],
        ),
        "",
        "## 4. 거리별 결과",
        "",
        f"### 4.1 {METHOD_LABELS[FULL]}",
        "",
        *_distance_tables(document, FULL),
        "",
        f"### 4.2 {METHOD_LABELS[ENVIRONMENT_ONLY]}",
        "",
        *_distance_tables(document, ENVIRONMENT_ONLY),
        "",
        "## 5. 채택 기준과 판정",
        "",
        f"> {document.adoption.rule}",
        "",
        f"**{NAMES[RING]}: {'충족' if judged.met else '충족하지 않음'}.**",
        "",
        *[f"- {reason}" for reason in judged.reasons],
        "",
        f"{NAMES[skipped.key]}: 기준을 적용하지 않는다. {skipped.reason}",
        "",
        "## 6. 해석",
        "",
        *[f"- {finding}" for finding in document.findings],
        "",
        "## 7. 한계",
        "",
        *[f"- {caveat}" for caveat in document.caveats],
        "",
        "## 8. 다시 만드는 방법",
        "",
        "`chigis build`의 산출물이 있는 상태에서 backend 폴더에서 실행한다.",
        "",
        "```bash",
        "uv run chigis fetch --only aef_embeddings_2021",
        "uv run python -m chigis.embedding --jobs 4",
        "uv run python -m chigis.embedding --check",
        "```",
        "",
        "난수 시작값 "
        f"{document.seed}, 패키지: "
        + ", ".join(f"{name} {version}" for name, version in document.package_versions.items())
        + ".",
        "",
    ]
    return "\n".join(lines)
