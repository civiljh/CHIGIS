"""채택 기준, 해석 문장, 결과 파일과 문서의 문구. 수치는 모두 시험용으로 지어낸 것이다."""

import copy
import json
from typing import Any

import pytest

from chigis.compare.evaluate import Context
from chigis.compare.markdown import render_document
from chigis.compare.params import ADOPTION_RULE, MODEL_NAMES, ModelKey
from chigis.compare.payload import (
    _finding_sentences,
    adoption_of,
    by_buffer_of,
    direction,
    includes_zero,
    seed_spread,
    signed,
)
from chigis.risk.params import TOP_AREA_PERCENTS, VALIDATION_BUFFERS_M
from tests.compare.support import stub_payload

# 쓰면 안 되는 말. 점수를 확률·정확도로 부르지 않고, 미조사 지역을 "없음"으로 부르지 않는다.
FORBIDDEN = ("확률", "정확", "성능 입증", "부재", "음성", "absence", "negative", "probability")


@pytest.fixture(scope="module")
def document(context: Context) -> dict[str, Any]:
    return stub_payload(context, "R1-test000000")


def flat_differences() -> dict[str, Any]:
    """모든 차이가 0을 포함하는 문서(채택 기준 계산에 필요한 부분만)."""
    models = ("random_forest", "xgboost", "ensemble")
    return {
        "by_buffer": [
            {
                "buffer_m": buffer_m,
                "differences": {
                    method: {
                        model: [
                            {"area_percent": area, "difference": 0.0, "low": -1.0, "high": 1.0}
                            for area in TOP_AREA_PERCENTS
                        ]
                        for model in models
                    }
                    for method in ("full", "environment_only")
                },
            }
            for buffer_m in VALIDATION_BUFFERS_M
        ]
    }


def put(
    document: dict[str, Any],
    buffer_m: int,
    area: int,
    values: tuple[float, float, float],
    method: str = "full",
    model: str = "xgboost",
) -> None:
    entry = next(item for item in document["by_buffer"] if item["buffer_m"] == buffer_m)
    difference = next(
        item for item in entry["differences"][method][model] if item["area_percent"] == area
    )
    difference.update(zip(("difference", "low", "high"), values, strict=True))


def met(document: dict[str, Any]) -> dict[str, bool]:
    return {item["key"]: item["met"] for item in adoption_of(document)["models"]}


def gained() -> dict[str, Any]:
    document = flat_differences()
    for area in (15, 65):
        put(document, 1000, area, (2.0, 0.1, 4.0))
    return document


def test_gains_above_zero_in_both_areas_without_harm_meet_the_rule() -> None:
    result = adoption_of(gained())

    assert result["rule"] == ADOPTION_RULE
    assert met(gained()) == {"random_forest": False, "xgboost": True, "ensemble": False}
    reasons = next(item for item in result["models"] if item["key"] == "xgboost")["reasons"]
    assert len(reasons) == 3
    assert "상위 15%" in reasons[0]
    assert "+2.0%p(90% 범위 +0.1~+4.0%p)" in reasons[0]
    assert "항목이 없다" in reasons[2]


@pytest.mark.parametrize(
    ("values", "words"),
    [
        ((2.0, 0.1, 4.0), "범위가 모두 0보다 크다"),
        ((0.5, -0.5, 1.5), "범위가 0을 포함한다"),
        ((1.0, 0.0, 2.0), "범위가 0을 포함한다"),
        ((-0.5, -1.2, 0.0), "범위가 0을 포함한다"),
        ((-0.5, -1.2, -0.1), "범위가 모두 0보다 작다"),
    ],
)
def test_the_reason_says_where_the_range_lies(
    values: tuple[float, float, float], words: str
) -> None:
    document = gained()
    put(document, 1000, 15, values)

    reason = adoption_of(document)["models"][1]["reasons"][0]

    assert words in reason
    assert met(document)["xgboost"] is (words == "범위가 모두 0보다 크다")


def shares(*values: float) -> list[dict[str, float]]:
    """면적 5·15·35·65%의 비율."""
    return [
        {"area_percent": area, "site_percent": value}
        for area, value in zip(TOP_AREA_PERCENTS, values, strict=True)
    ]


def test_the_seed_spread_is_the_widest_gap_between_runs_that_differ_only_in_the_seed() -> None:
    def run(model: str, key: str, *values: float) -> dict[str, Any]:
        return {"model": model, "key": key, "full": shares(*values)}

    document = {
        "by_buffer": [
            {
                "buffer_m": 1000,
                "full": {
                    "random_forest": shares(10.0, 20.0, 30.0, 40.0),
                    "xgboost": shares(50.0, 60.0, 70.0, 80.0),
                },
            }
        ],
        "sensitivity": [
            run("random_forest", "random_forest_seed_1", 11.0, 20.0, 30.0, 40.0),
            run("random_forest", "random_forest_seed_2", 10.0, 23.4, 30.0, 40.0),
            run("xgboost", "xgboost_seed_1", 50.0, 60.0, 70.0, 80.0),
            run("xgboost", "xgboost_seed_2", 50.0, 60.0, 72.0, 80.0),
            # 설정을 바꾼 벌은 넣지 않는다.
            run("xgboost", "xgboost_leaves_4_trees_100", 99.0, 60.0, 70.0, 80.0),
        ],
    }

    assert seed_spread(document) == 3.4


def test_the_seed_spread_is_said_right_after_the_representative_condition(
    document: dict[str, Any],
) -> None:
    spread = f"{seed_spread(document):.1f}%p"

    # 대표 조건 문장 여섯 개 바로 뒤.
    assert document["findings"][6].startswith("1km 완충에서 난수 시작값만 바꿔도")
    assert spread in document["findings"][6]
    conclusion = render_document(document).split("\n")[2]
    sentence = f"난수 시작값만 바꿔도 값이 최대 {spread} 달라지므로"
    assert conclusion.index("대표 조건") < conclusion.index(sentence)
    assert conclusion.index(sentence) < conclusion.index("채택 기준")


def with_spread(document: dict[str, Any], gap: float) -> dict[str, Any]:
    """난수 시작값에 따른 폭이 `gap`이 되도록, 난수 벌을 기본 벌과 같게 두고 한 값만 올린 사본."""
    copied = copy.deepcopy(document)
    base = by_buffer_of(copied, 1000)["full"]
    seeded = [entry for entry in copied["sensitivity"] if "_seed_" in entry["key"]]
    for entry in seeded:
        entry["full"] = copy.deepcopy(base[entry["model"]])
    seeded[0]["full"][0]["site_percent"] += gap
    assert seed_spread(copied) == gap
    return copied


def set_representative(
    document: dict[str, Any], model: str, area: int, values: tuple[float, float, float]
) -> None:
    items = by_buffer_of(document, 1000)["differences"]["full"][model]
    next(item for item in items if item["area_percent"] == area).update(
        zip(("difference", "low", "high"), values, strict=True)
    )


def conclusion_of(document: dict[str, Any]) -> str:
    return render_document(document).split("\n")[2]


SMALLER = "난수 시작값만 바꿔도 달라지는 폭(1.9%p)보다 작아, 모델의 차이로 읽지 않는다."
BEYOND = "범위가 0을 벗어난 것 가운데 이 폭 이상인 것은 "


def test_a_gap_below_the_seed_spread_is_not_read_as_a_model_difference(
    document: dict[str, Any],
) -> None:
    changed = with_spread(document, 1.9)
    for model in ("random_forest", "xgboost", "ensemble"):
        for area in (15, 65):
            set_representative(changed, model, area, (0.5, -0.5, 1.5))
    set_representative(changed, "random_forest", 65, (-1.8, -2.4, -0.1))  # 폭보다 작다
    set_representative(changed, "xgboost", 65, (-1.9, -6.5, -0.6))  # 폭과 같다
    set_representative(changed, "ensemble", 15, (2.5, 0.1, 4.0))  # 폭보다 크고 높다
    set_representative(changed, "ensemble", 65, (-3.0, -5.0, 0.0))  # 크지만 0을 포함한다

    rf15, rf65, _, xgb65, both15, both65 = _finding_sentences(changed)[:6]

    assert rf15.endswith("범위가 0을 포함하므로 차이가 있다고 말할 수 없다.")
    assert rf65.endswith("범위는 0을 벗어나지만 " + SMALLER)
    assert xgb65.endswith("범위가 0을 벗어나므로 지금 방식보다 낮다.")
    assert both15.endswith("범위가 0을 벗어나므로 지금 방식보다 높다.")
    assert both65.endswith("범위가 0을 포함하므로 차이가 있다고 말할 수 없다.")

    conclusion = conclusion_of(changed)
    # 0을 벗어난 것은 모두 차이만 적고, 방향은 폭 이상인 것만 적는다.
    assert (
        "0을 벗어난 것은 랜덤 포레스트 상위 65%(−1.8%p), XGBoost 상위 65%(−1.9%p), "
        "두 모델의 평균 상위 15%(+2.5%p)이다." in conclusion
    )
    assert (
        BEYOND + "XGBoost 상위 65%(−1.9%p, 지금 방식보다 낮다), "
        "두 모델의 평균 상위 15%(+2.5%p, 지금 방식보다 높다)다." in conclusion
    )


def test_when_no_gap_reaches_the_seed_spread_the_conclusion_says_so(
    document: dict[str, Any],
) -> None:
    changed = with_spread(document, 5.0)
    for model in ("random_forest", "xgboost", "ensemble"):
        for area in (15, 65):
            set_representative(changed, model, area, (-0.5, -1.2, -0.1))

    sentences = _finding_sentences(changed)[:6]

    assert all("보다 작아, 모델의 차이로 읽지 않는다." in sentence for sentence in sentences)
    conclusion = conclusion_of(changed)
    assert BEYOND + "없다." in conclusion
    assert "지금 방식보다" not in conclusion


@pytest.mark.parametrize("area", [15, 65])
def test_one_area_is_not_enough(area: int) -> None:
    document = gained()
    put(document, 1000, area, (2.0, -0.1, 4.0))

    assert met(document)["xgboost"] is False


def test_a_range_ending_at_zero_includes_zero() -> None:
    document = gained()
    put(document, 1000, 15, (2.0, 0.0, 4.0))

    assert met(document)["xgboost"] is False


@pytest.mark.parametrize("buffer_m", [3000, 5000])
@pytest.mark.parametrize("area", TOP_AREA_PERCENTS)
def test_a_loss_with_its_whole_range_below_zero_fails_the_rule(buffer_m: int, area: int) -> None:
    document = gained()
    put(document, buffer_m, area, (-2.0, -4.0, -0.1))

    assert met(document)["xgboost"] is False
    reasons = adoption_of(document)["models"][1]["reasons"]
    assert any(f"{buffer_m // 1000}km 완충 상위 {area}%" in reason for reason in reasons)


@pytest.mark.parametrize(
    ("buffer_m", "method"),
    [(2000, "full"), (0, "full"), (5000, "environment_only")],
)
def test_the_rule_looks_only_where_it_says(buffer_m: int, method: str) -> None:
    document = gained()
    put(document, buffer_m, 15, (-2.0, -4.0, -0.1), method=method)

    assert met(document)["xgboost"] is True


def test_a_range_ending_at_zero_is_not_a_loss() -> None:
    document = gained()
    put(document, 5000, 65, (-2.0, -4.0, 0.0))

    assert met(document)["xgboost"] is True


def test_ranges_and_signs() -> None:
    assert includes_zero({"low": 0.0, "high": 2.0})
    assert includes_zero({"low": -2.0, "high": 0.0})
    assert not includes_zero({"low": 0.1, "high": 2.0})
    assert direction({"low": 0.0, "high": 2.0}) == "차이가 있다고 말할 수 없다"
    assert direction({"low": 0.1, "high": 2.0}) == "지금 방식보다 높다"
    assert direction({"low": -2.0, "high": -0.1}) == "지금 방식보다 낮다"
    assert [signed(value) for value in (1.25, -1.0, 0.0, -0.04)] == ["+1.2", "−1.0", "0.0", "0.0"]


def test_the_result_file_has_the_fields_of_the_brief(document: dict[str, Any]) -> None:
    assert list(document) == [
        "analysis_id",
        "created_at",
        "site_count",
        "block_count",
        "interval_percent",
        "bootstrap_runs",
        "seed",
        "package_versions",
        "models",
        "by_buffer",
        "sensitivity",
        "adoption",
        "findings",
        "caveats",
    ]
    assert [model["key"] for model in document["models"]] == [key.value for key in ModelKey]
    assert [item["buffer_m"] for item in document["by_buffer"]] == list(VALIDATION_BUFFERS_M)
    assert len(document["sensitivity"]) == 8
    assert [item["key"] for item in document["adoption"]["models"]] == [
        "random_forest",
        "xgboost",
        "ensemble",
    ]


def test_the_caveats_say_what_the_brief_requires(document: dict[str, Any]) -> None:
    text = " ".join(document["caveats"])

    for words in (
        "유산이 없는 곳이 아니다",
        "완전히 새로운 검증이 아니다",
        f"유산 {document['site_count']}건으로 모델도 비교",
        f"{document['block_count']}개 블록",
        "지정유산만",
        "우연히",
    ):
        assert words in text


def test_differences_of_the_representative_condition_are_spelled_out(
    document: dict[str, Any],
) -> None:
    findings = document["findings"]
    entry = document["by_buffer"][1]["differences"]["full"]["ensemble"][3]

    sentence = next(
        line for line in findings if "두 모델의 평균에서" in line and "상위 65% 면적:" in line
    )
    assert "지금 방식을 뺀 차이는" in sentence
    assert signed(entry["difference"]) in sentence
    assert ("차이가 있다고 말할 수 없다" in sentence) == includes_zero(entry)
    # 이름에 맞지 않는 조사가 붙지 않는다.
    assert "평균와" not in json.dumps(document, ensure_ascii=False) + render_document(document)


def test_no_word_calls_a_score_a_probability_or_an_unsurveyed_place_empty(
    document: dict[str, Any],
) -> None:
    text = json.dumps(document, ensure_ascii=False) + render_document(document)

    assert [word for word in FORBIDDEN if word in text] == []


def test_the_document_states_the_conclusion_first_and_shows_every_table(
    document: dict[str, Any],
) -> None:
    text = render_document(document)

    assert text == render_document(copy.deepcopy(document))
    lines = text.split("\n")
    assert lines[0].startswith("# 모델 비교")
    assert lines[2].startswith("**결론.**")
    assert f"> {ADOPTION_RULE}" in lines
    for heading in (
        "## 3. 1km 완충의 결과(대표)",
        "## 4. 거리별 결과",
        "## 5. 민감도",
        "## 8. 한계",
    ):
        assert heading in text
    for name in MODEL_NAMES.values():
        assert f"| {name} |" in text
    assert "uv run chigis compare-models --check" in text
    assert text.endswith("\n")


def test_the_document_is_made_from_the_result_file_only(document: dict[str, Any]) -> None:
    changed = copy.deepcopy(document)
    changed["by_buffer"][1]["full"]["current"][0]["site_percent"] = 87.6

    assert "87.6" not in render_document(document)
    assert "87.6" in render_document(changed)
