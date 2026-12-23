"""실제 자료: 비교 틀의 지금 방식(`current`)이 공개한 `validation.json`과 모든 자리에서 같다.

모델은 학습하지 않는다. `data/build`나 `data/raw`가 없으면 건너뛴다.
"""

import json
import os
from pathlib import Path
from typing import Final

import pytest

from chigis.compare.command import check_current, prepare_context
from chigis.compare.evaluate import current_tasks, run_tasks
from chigis.risk.inputs import load_inputs, missing_files

REPO_ROOT: Final = Path(__file__).resolve().parents[3]
DATA_DIR: Final = Path(os.environ.get("CHIGIS_DATA_DIR") or REPO_ROOT / "data")
RAW: Final = DATA_DIR / "raw"
BUILD: Final = DATA_DIR / "build"

pytestmark = pytest.mark.realdata


def test_current_matches_the_published_validation() -> None:
    if not (BUILD / "validation.json").is_file() or missing_files(RAW):
        pytest.skip(f"실제 자료의 분석 결과가 없습니다: {DATA_DIR}")
    validation = json.loads((BUILD / "validation.json").read_text(encoding="utf-8"))
    context = prepare_context(load_inputs(RAW, BUILD), jobs=4)

    folds = run_tasks(context, current_tasks(context.block_count), jobs=4)

    check_current(context, folds, validation)  # 다르면 오류
