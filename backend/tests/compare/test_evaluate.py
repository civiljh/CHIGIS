"""블록 평가: 배경 누수, 지금 방식과의 일치, 요소 값 바꿔 넣기, 프로세스 수와 무관한 결과."""

from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.compare import evaluate
from chigis.compare.command import check_current
from chigis.compare.errors import CompareError
from chigis.compare.evaluate import (
    Context,
    Task,
    current_tasks,
    model_tasks,
    run_task,
    run_tasks,
    with_environment,
)
from chigis.compare.params import ModelKey
from chigis.compare.payload import build_payload
from chigis.compare.sampling import Training, background_rows, heritage_cells
from chigis.risk.heritage_types import HeritageType
from chigis.risk.outputs import json_bytes
from chigis.risk.params import VALIDATION_BUFFERS_M, Component
from chigis.risk.score import combine, type_parts
from chigis.risk.validation import run_validation
from tests.compare.support import TINY
from tests.risk import synthetic as syn

FloatArray = NDArray[np.float64]


# --- 배경 누수 ----------------------------------------------------------------------------------


def excluded_cells(context: Context, task: Task) -> tuple[NDArray[np.bool_], int]:
    """빼야 하는 격자를 배경 코드와 따로 계산한다. 둘째 값은 정확히 완충 거리인 격자 수."""
    held = context.blocks == task.block
    center_x = context.land.center_x
    center_y = context.land.center_y
    excluded = np.zeros(context.land.cell_count, dtype=bool)
    exact = 0
    for x, y in zip(context.sites.rep_x[held], context.sites.rep_y[held], strict=True):
        same_block = (center_x // 5000 == x // 5000) & (center_y // 5000 == y // 5000)
        excluded |= same_block
        if task.buffer_m:
            distance_squared = (center_x - x) ** 2 + (center_y - y) ** 2
            excluded |= distance_squared <= task.buffer_m**2
            exact += int(((distance_squared == task.buffer_m**2) & ~same_block).sum())
    return excluded, exact


class Recorder:
    """학습 함수를 가로채 자료를 기록한다. 학습은 하지 않고 고정한 값을 돌려준다."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.eligible: list[NDArray[np.int64]] = []
        self.trainings: list[tuple[HeritageType, Training, int]] = []
        self._kind: HeritageType | None = None
        monkeypatch.setattr(evaluate, "background_rows", self._background)
        monkeypatch.setattr(evaluate, "heritage_cells", self._heritage)
        monkeypatch.setattr(evaluate, "forest_values", self._forest)
        monkeypatch.setattr(evaluate, "boost_values", self._boost)

    def _background(self, *args: Any) -> NDArray[np.int64]:
        rows = background_rows(*args)
        self.eligible.append(rows)
        return rows

    def _heritage(self, data: Any, sites: Any, multiplicity: Any, kind: HeritageType) -> Any:
        self._kind = kind
        return heritage_cells(data, sites, multiplicity, kind)

    def _forest(
        self, inputs: FloatArray, training: Training, settings: Any, site_count: int, state: int
    ) -> FloatArray:
        assert self._kind is not None
        self.trainings.append((self._kind, training, site_count))
        return inputs[:, 0].copy()

    def _boost(
        self, inputs: FloatArray, training: Training, settings: Any, state: int
    ) -> FloatArray:
        assert self._kind is not None
        self.trainings.append((self._kind, training, -1))
        return inputs[:, 1].copy()

    def clear(self) -> None:
        self.eligible.clear()
        self.trainings.clear()


def test_background_never_contains_the_held_block_or_its_buffer(
    context: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder = Recorder(monkeypatch)
    exact_cells: dict[int, int] = {}
    checked = 0
    for task in model_tasks(context.block_count, TINY):
        recorder.clear()
        run_task(context, task)
        excluded, exact = excluded_cells(context, task)
        exact_cells[task.buffer_m] = exact_cells.get(task.buffer_m, 0) + exact
        assert len(recorder.eligible) == 1
        assert recorder.eligible[0].tolist() == np.flatnonzero(~excluded).tolist()
        assert recorder.trainings
        for _, training, _ in recorder.trainings:
            assert not excluded[training.background].any()
            checked += 1

    assert checked > 0
    # 경계(정확히 완충 거리)에 놓인 격자가 있어야 "포함"을 확인한 것이다.
    assert all(exact_cells[buffer_m] > 0 for buffer_m in VALIDATION_BUFFERS_M if buffer_m)


def test_heritage_cells_come_only_from_remaining_sites(
    context: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder = Recorder(monkeypatch)
    sites = context.sites
    for task in model_tasks(context.block_count, TINY):
        recorder.clear()
        run_task(context, task)
        held = context.blocks == task.block
        near = np.zeros(len(sites), dtype=bool)
        for x, y in zip(sites.rep_x[held], sites.rep_y[held], strict=True):
            near |= np.hypot(sites.rep_x - x, sites.rep_y - y) <= task.buffer_m
        remaining = ~(held | (near & (task.buffer_m > 0)))
        for kind, training, site_count in recorder.trainings:
            span = context.data.type_slices[kind]
            kept = [site for site in range(span.start, span.stop) if remaining[site]]
            allowed = set(np.concatenate([sites.site_overlap(site)[0] for site in kept]).tolist())
            assert set(training.rows[training.is_heritage].tolist()) <= allowed
            assert site_count in (-1, len(kept))


def test_a_type_without_remaining_sites_has_no_heritage_cells(context: Context) -> None:
    nothing = np.zeros(len(context.sites), dtype=np.float64)

    for kind in context.data.type_slices:
        assert heritage_cells(context.data, context.sites, nothing, kind) is None


# --- 지금 방식과 요소 값 ------------------------------------------------------------------------


def test_current_is_the_published_validation_to_every_digit(
    context: Context, world: syn.World
) -> None:
    folds = run_tasks(context, current_tasks(context.block_count), jobs=1)
    published = run_validation(world.data, world.sites)

    check_current(context, folds, published)  # 다르면 오류

    changed = run_validation(world.data, world.sites)
    changed["by_distance"][1]["environment_only"][2]["low"] += 0.1
    with pytest.raises(CompareError, match="완충 1000m environment_only"):
        check_current(context, folds, changed)
    with pytest.raises(CompareError, match="유산·블록 수"):
        check_current(context, folds, {**published, "block_count": published["block_count"] + 1})


def test_replacing_environment_with_itself_changes_nothing(context: Context) -> None:
    parts = type_parts(context.data, np.ones(len(context.sites)))
    same = {
        kind: part.percentiles[Component.ENVIRONMENT]
        for kind, part in parts.items()
        if Component.ENVIRONMENT in part.percentiles
    }

    replaced = with_environment(parts, same)

    before, after = combine(parts).overall, combine(replaced).overall
    assert before is not None
    assert after is not None
    assert np.array_equal(after, before)
    assert set(replaced) == set(parts)


def test_replacing_environment_keeps_the_other_components(context: Context) -> None:
    parts = type_parts(context.data, np.ones(len(context.sites)))
    flat = np.full(context.land.cell_count, 50.0)
    kinds = [kind for kind, part in parts.items() if Component.ENVIRONMENT in part.percentiles]

    replaced = with_environment(parts, {kind: flat for kind in kinds})

    # 시험 자료의 성곽·관아는 표본이 적어 환경 유사도를 쓰지 않는다.
    assert Component.ENVIRONMENT not in parts[HeritageType.FORTRESS].percentiles
    assert replaced[HeritageType.FORTRESS] is parts[HeritageType.FORTRESS]
    for kind in kinds:
        assert replaced[kind].effective == parts[kind].effective
        for component, values in parts[kind].percentiles.items():
            expected = flat if component is Component.ENVIRONMENT else values
            assert replaced[kind].percentiles[component] is expected


# --- 전체 결과 ----------------------------------------------------------------------------------


def payload_bytes(context: Context, jobs: int) -> bytes:
    folds = run_tasks(context, current_tasks(context.block_count), jobs)
    folds += run_tasks(context, model_tasks(context.block_count, TINY), jobs)
    document = build_payload(
        analysis_id="R1-test000000",
        created_at="2026-12-23",
        context=context,
        folds=folds,
        plan=TINY,
        versions={"numpy": np.__version__},
    )
    return json_bytes(document)


def test_the_result_file_does_not_depend_on_the_number_of_processes(context: Context) -> None:
    one = payload_bytes(context, jobs=1)

    assert payload_bytes(context, jobs=4) == one
    # 모델이 실제로 학습돼 지금 방식과 다른 값을 낸다.
    text = one.decode("utf-8")
    assert f'"{ModelKey.XGBOOST.value}"' in text
