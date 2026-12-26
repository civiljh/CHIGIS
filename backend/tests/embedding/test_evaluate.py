"""분류기, 블록 평가, 결과 내용.

자료는 tests/risk의 인공 세계와 무작위 특징이며 실제 자료가 아니다.
"""

from datetime import date
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.compare.evaluate import METHODS, Context, Fold, current_tasks, estimate_for, run_tasks
from chigis.compare.sampling import heritage_cells
from chigis.embedding import evaluate
from chigis.embedding.errors import EmbeddingError
from chigis.embedding.evaluate import (
    OWN,
    RING,
    ClassifierSettings,
    Data,
    fit_classifier,
    run_fold,
    run_folds,
    standardize,
    train_rows,
    training_weights,
)
from chigis.embedding.features import FeatureStats
from chigis.embedding.markdown import render_document
from chigis.embedding.payload import adoption_of, build_document, findings_of, verdict_words
from chigis.embedding.result import EmbeddingDocument, Source
from chigis.risk.heritage_types import HeritageType
from chigis.risk.params import BLOCK_SIZE_M, TOP_AREA_PERCENTS, VALIDATION_BUFFERS_M
from tests.compare.support import make_context

SMALL = ClassifierSettings(background_samples=300)


@pytest.fixture(scope="module")
def context(tmp_path_factory: pytest.TempPathFactory) -> Context:
    return make_context(tmp_path_factory.mktemp("embedding"))[0]


def random_features(cells: int, seed: int) -> NDArray[np.float64]:
    values = np.random.default_rng(seed).normal(size=(cells, 64))
    return standardize(values / np.linalg.norm(values, axis=1, keepdims=True))


@pytest.fixture(scope="module")
def data(context: Context) -> Data:
    cells = context.land.cell_count
    return Data(context, {RING: random_features(cells, 1), OWN: random_features(cells, 2)})


@pytest.fixture(scope="module")
def folds(data: Data) -> list[Fold]:
    return run_folds(data, SMALL, jobs=2)


def test_the_classifier_minimises_the_weighted_loss_plus_half_the_penalty() -> None:
    generator = np.random.default_rng(5)
    inputs = generator.normal(size=(300, 8)) + 3.0  # 0에서 떨어져 있어 절편이 크다
    inputs[:40] += 0.8
    is_heritage = np.arange(300) < 40
    weight = training_weights(generator.uniform(0.1, 2.0, 40), 260)

    model = fit_classifier(inputs, is_heritage, weight, ClassifierSettings())

    coef, intercept = model.coef_[0], float(model.intercept_[0])
    residual = weight * (1.0 / (1.0 + np.exp(-(inputs @ coef + intercept))) - is_heritage)
    # Σ 가중치 × 손실 + ½‖w‖²의 기울기. 절편에는 벌점 항이 없다.
    assert np.abs(inputs.T @ residual + coef).max() < 1e-5
    assert abs(residual.sum()) < 1e-5
    assert abs(intercept) > 1  # 절편에 벌점이 있었다면 위 식이 0이 될 수 없다
    assert np.abs(coef).max() > 0.1


def test_the_classifier_stops_when_it_does_not_converge() -> None:
    generator = np.random.default_rng(5)
    inputs = generator.normal(size=(200, 8))
    is_heritage = inputs[:, 0] > 0
    settings = ClassifierSettings(max_iter=1)

    with pytest.raises(EmbeddingError, match="수렴"):
        fit_classifier(inputs, is_heritage, np.ones(200), settings)


def test_both_sides_weigh_as_much_as_the_remaining_heritage(data: Data) -> None:
    context = data.context
    heritage = heritage_cells(
        context.data, context.sites, np.ones(len(context.sites)), HeritageType.TOMB
    )
    assert heritage is not None
    eligible = np.arange(0, context.land.cell_count, 2, dtype=np.int64)

    rows, is_heritage, weight = train_rows(heritage, eligible, SMALL, np.random.default_rng(3))

    background = rows[~is_heritage]
    np.testing.assert_array_equal(rows[is_heritage], heritage.rows)
    assert background.size == 300 == np.unique(background).size  # 비복원
    assert np.isin(background, eligible).all()
    np.testing.assert_allclose(weight[is_heritage], heritage.weights)
    assert weight[~is_heritage].sum() == pytest.approx(heritage.weights.sum(), rel=1e-12)
    assert np.unique(weight[~is_heritage]).size == 1


def test_no_background_comes_from_the_held_block_or_its_buffer(
    context: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 특징 대신 격자의 행 번호를 넣어, 학습에 쓴 격자를 알아낸다.
    numbers = np.arange(context.land.cell_count, dtype=np.float64)[:, None]
    seen: list[tuple[NDArray[np.int64], NDArray[np.bool_], NDArray[np.float64]]] = []

    class Stub:
        def decision_function(self, inputs: NDArray[np.float64]) -> NDArray[np.float64]:
            return -inputs[:, 0]

    def record(inputs: Any, is_heritage: Any, weight: Any, settings: Any) -> Stub:
        seen.append((inputs[:, 0].astype(np.int64), is_heritage, weight))
        return Stub()

    monkeypatch.setattr(evaluate, "fit_classifier", record)

    run_fold(Data(context, {RING: numbers, OWN: numbers}), 1000, 0, SMALL)

    sites, land = context.sites, context.land
    held = context.blocks == 0
    assert seen
    assert len(seen) % 2 == 0  # 유형마다 둘레 값과 자기 값
    for rows, is_heritage, weight in seen:
        background = rows[~is_heritage]
        x, y = land.center_x[background], land.center_y[background]
        for site_x, site_y in zip(sites.rep_x[held], sites.rep_y[held], strict=True):
            assert np.hypot(x - site_x, y - site_y).min() > 1000
            same_block = (x // BLOCK_SIZE_M == site_x // BLOCK_SIZE_M) & (
                y // BLOCK_SIZE_M == site_y // BLOCK_SIZE_M
            )
            assert not same_block.any()
        assert weight[is_heritage].sum() == pytest.approx(weight[~is_heritage].sum())


def test_the_two_feature_sets_draw_different_background(data: Data) -> None:
    ring = evaluate.sample_generator(1000, 2, 0, RING).integers(1_000_000, size=5)
    own = evaluate.sample_generator(1000, 2, 0, OWN).integers(1_000_000, size=5)
    again = evaluate.sample_generator(1000, 2, 0, RING).integers(1_000_000, size=5)

    np.testing.assert_array_equal(ring, again)
    assert not np.array_equal(ring, own)


def test_the_result_does_not_depend_on_the_number_of_processes(
    data: Data, folds: list[Fold]
) -> None:
    one = run_folds(data, SMALL, jobs=1)

    assert [(f.buffer_m, f.block) for f in one] == [(f.buffer_m, f.block) for f in folds]
    for first, second in zip(one, folds, strict=True):
        np.testing.assert_array_equal(first.evaluated, second.evaluated)
        assert sorted(first.captured) == sorted(second.captured) == ["current", "own", "ring"]
        for key in first.captured:
            for method in METHODS:
                np.testing.assert_array_equal(
                    first.captured[key][method], second.captured[key][method]
                )


def test_the_current_method_is_the_one_the_comparison_checks(data: Data, folds: list[Fold]) -> None:
    context = data.context
    current = run_tasks(context, current_tasks(context.block_count), jobs=1)

    for buffer_m in VALIDATION_BUFFERS_M:
        for method in METHODS:
            mine = estimate_for(folds, context, buffer_m, "current", method)
            theirs = estimate_for(current, context, buffer_m, "current", method)
            assert mine.value is not None
            assert theirs.value is not None
            np.testing.assert_array_equal(mine.value, theirs.value)


def document_of(data: Data, folds: list[Fold]) -> EmbeddingDocument:
    return build_document(
        analysis_id="R1-test",
        created_at=date(2026, 12, 24),
        context=data.context,
        folds=folds,
        stats=FeatureStats(data.context.land.cell_count, 3, 120, 6000.5, 0.1234),
        source=Source(
            dataset_id="aef_embeddings_2021",
            title="시험 임베딩",
            year=2021,
            license="CC BY 4.0",
            attribution=["시험 출처"],
            source_url="https://example.invalid/",
            resolution_m=10,
            dimensions=64,
            file_sha256="0" * 64,
        ),
        settings=SMALL,
        versions={"numpy": np.__version__},
    )


def test_the_document_holds_every_method_area_and_buffer(data: Data, folds: list[Fold]) -> None:
    document = document_of(data, folds)

    assert EmbeddingDocument.model_validate_json(document.model_dump_json()) == document
    assert [row.buffer_m for row in document.by_buffer] == list(VALIDATION_BUFFERS_M)
    for row in document.by_buffer:
        for key in ("current", "ring", "own"):
            entries = getattr(row.full, key)
            assert [entry.area_percent for entry in entries] == list(TOP_AREA_PERCENTS)
    assert [model.key for model in document.models] == ["current", "ring", "own"]
    assert [model.judged for model in document.models] == [False, True, False]
    assert [result.key for result in document.adoption.models] == ["ring"]
    assert [item.key for item in document.adoption.not_applied] == ["own"]
    assert document.features.zone_pixel_percent == 12.3
    assert document.features.zone_share_limit_percent == 90
    assert document.site_count == len(data.context.sites)


def test_the_page_says_only_what_the_numbers_support(data: Data, folds: list[Fold]) -> None:
    document = document_of(data, folds)

    page = render_document(document)

    for heading in (
        "**결론.**",
        "## 1. 1km 완충의 결과(대표)",
        "## 2. 무엇을 비교했나",
        "## 3. 자료와 특징",
        "## 4. 거리별 결과",
        "## 5. 채택 기준과 판정",
        "## 6. 해석",
        "## 7. 한계",
        "## 8. 다시 만드는 방법",
    ):
        assert heading in page
    assert document.adoption.rule in page
    for caveat in document.caveats:
        assert caveat in page
    text = page + " ".join(document.findings)
    assert "확률" not in text
    assert "정확도" not in text
    for words in ("배경 격자는 유산이 없는 곳이 아니다", "2021년의 모습", "정비 흔적", "64개 값"):
        assert any(words in caveat for caveat in document.caveats)


def test_a_range_holding_zero_is_not_read_as_a_difference() -> None:
    assert verdict_words({"difference": 2.0, "low": 0.0, "high": 4.0}).endswith(
        "차이가 있다고 말할 수 없다"
    )
    assert verdict_words({"difference": 2.0, "low": 0.1, "high": 4.0}).endswith(
        "지금 방식보다 높다"
    )


def _differences(low: float, harm: float) -> dict[str, Any]:
    """채택 기준을 볼 수 있는 최소한의 결과 모양."""

    def entries(value: float, bottom: float) -> list[dict[str, float]]:
        return [
            {"area_percent": area, "difference": value, "low": bottom, "high": value + 1}
            for area in TOP_AREA_PERCENTS
        ]

    return {
        "by_buffer": [
            {"buffer_m": 1000, "differences": {"full": {"ring": entries(2.0, low)}}},
            *(
                {"buffer_m": far, "differences": {"full": {"ring": entries(harm, harm - 1)}}}
                for far in (3000, 5000)
            ),
        ]
    }


@pytest.mark.parametrize(
    ("low", "harm", "met"),
    [(0.1, 0.0, True), (0.0, 0.0, False), (0.1, -1.5, False)],
    ids=["gain", "range-touches-zero", "harm-far-away"],
)
def test_the_rule_is_the_one_of_the_model_comparison(low: float, harm: float, met: bool) -> None:
    adoption = adoption_of(_differences(low, harm))

    assert adoption["models"][0]["met"] is met
    assert adoption["rule"].startswith("1km 완충에서 상위 15%와 65%")


def test_every_difference_outside_zero_is_named_in_the_findings() -> None:
    def entries(change: tuple[float, float, float]) -> list[dict[str, float]]:
        difference, low, high = change
        return [
            {"area_percent": area, "difference": difference, "low": low, "high": high}
            for area in TOP_AREA_PERCENTS
        ]

    nothing = (0.5, -1.0, 2.0)
    by_buffer: list[dict[str, Any]] = [
        {
            "buffer_m": buffer_m,
            "differences": {
                method: {key: entries(nothing) for key in (RING, OWN)} for method in METHODS
            },
        }
        for buffer_m in VALIDATION_BUFFERS_M
    ]
    at_1km = next(row for row in by_buffer if row["buffer_m"] == 1000)
    at_1km["differences"]["full"][RING][0] = {
        "area_percent": 5,
        "difference": -3.0,
        "low": -4.0,
        "high": -2.0,
    }

    sentences = findings_of({"by_buffer": by_buffer}, {"models": [{"met": False}]})

    assert any("전체 지수(둘레 값 × 면적 넷)" in s and "상위 5%(−3.0%p)" in s for s in sentences)
