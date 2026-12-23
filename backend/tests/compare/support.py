"""모델 비교 시험의 인공 자료와 작은 설정. 모든 값은 시험을 위해 지어낸 것이다."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from chigis.compare import evaluate
from chigis.compare.evaluate import Context, current_tasks, model_tasks, run_tasks
from chigis.compare.params import BoostSettings, ForestSettings, Plan
from chigis.compare.payload import build_payload
from chigis.compare.sampling import land_of
from chigis.risk.validation import block_index
from tests.risk import synthetic as syn

COUNTS = {"tomb": 24, "buddhist": 21, "fortress": 4, "living": 22}
WIDTH, HEIGHT = 150, 100  # 15km × 10km = 5km 블록 6개

# 학습이 금방 끝나는 작은 설정. 지시서의 설정은 `params.Plan()`이다.
TINY = Plan(
    forest=ForestSettings(
        heritage_samples=200, background_samples=200, n_estimators=8, min_samples_leaf=5
    ),
    boost=BoostSettings(background_samples=300, n_estimators=5, max_leaves=4, min_child_weight=1.0),
)


def make_context(folder: Path) -> tuple[Context, syn.World]:
    """블록이 여러 개인 인공 세계의 계산 자료."""
    world = syn.make_world(folder, COUNTS, WIDTH, HEIGHT)
    context = Context(
        data=world.data,
        sites=world.sites,
        land=land_of(world.index.easting, world.index.northing, world.features),
        blocks=block_index(world.sites.rep_x, world.sites.rep_y),
    )
    return context, world


def stub_payload(context: Context, analysis_id: str) -> dict[str, Any]:
    """결과 파일의 내용. 모델은 학습하지 않고 입력 피처를 점수로 대신해 금방 끝난다."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(evaluate, "forest_values", lambda inputs, *rest: inputs[:, 0].copy())
        patch.setattr(evaluate, "boost_values", lambda inputs, *rest: -inputs[:, 1])
        folds = run_tasks(context, current_tasks(context.block_count), jobs=1)
        folds += run_tasks(context, model_tasks(context.block_count, TINY), jobs=1)
    return build_payload(
        analysis_id=analysis_id,
        created_at="2026-12-23",
        context=context,
        folds=folds,
        plan=TINY,
        versions={"numpy": np.__version__},
    )
