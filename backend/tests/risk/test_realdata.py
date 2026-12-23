"""실제 자료로 계산한 위험도·신뢰도·블록 검증을 기준값과 비교한다. 자료가 없으면 건너뛴다.

기준값은 같은 입력을 Opus가 설계서(ADR-0004)만 보고 따로 계산한 값이다(작업 지시서 RISK-001,
표고 자료를 바로잡은 뒤의 값은 RISK-001B). 값이 어긋나면 식을 맞추지 말고 원인을 찾아 보고한다.
불확실성 1,000번은 오래 걸려 여기서는 확인하지 않는다.

자료 폴더는 저장소의 data/raw이며 `REALDATA_RAW_DIR`로 다른 사본을 줄 수 있다.
"""

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from chigis.geo.build import build_features
from chigis.risk.analysis import RiskOptions, RiskResult, compute_risk
from chigis.risk.document import parameters
from chigis.risk.inputs import RiskInputs, load_inputs, missing_files
from chigis.risk.levels import RISK, levels_of
from chigis.risk.validation import (
    BlockRun,
    block_index,
    block_run,
    captured_list,
    estimate,
)

pytestmark = pytest.mark.realdata

RAW_DIR = Path(
    os.environ.get("REALDATA_RAW_DIR") or Path(__file__).resolve().parents[3] / "data" / "raw"
)

# 종합, 고분, 불교, 성곽, 생활, 신뢰도, 환경 유사도
CELLS = {
    "100m_E1155200_N1761100": (98.4, 95.7, 98.7, 100.0, 96.0, 69.1, 87.9),  # 첨성대
    "100m_E1165500_N1756400": (90.2, 79.8, 97.4, 53.0, 83.7, 55.3, 79.1),  # 불국사
    "100m_E1155600_N1755700": (50.6, 54.1, 50.7, 96.6, 37.4, 50.0, 3.1),  # 남산
}


@dataclass(frozen=True, eq=False)
class Real:
    inputs: RiskInputs
    result: RiskResult
    blocks: np.ndarray
    run: BlockRun


@pytest.fixture(scope="module")
def real(tmp_path_factory: pytest.TempPathFactory) -> Real:
    missing = missing_files(RAW_DIR)
    if missing:
        pytest.skip(
            "실제 자료가 없어 건너뜁니다: " + ", ".join(str(m.path(RAW_DIR)) for m in missing)
        )
    build_dir = tmp_path_factory.mktemp("real-risk")
    build_features(RAW_DIR, build_dir)
    inputs = load_inputs(RAW_DIR, build_dir)
    options = RiskOptions(uncertainty_runs=1)
    result = compute_risk(inputs, parameters(options), options)
    sites = result.selection.sites
    blocks = block_index(sites.rep_x, sites.rep_y)
    return Real(inputs, result, blocks, block_run(result.scoring, sites, blocks, 1000))


def test_heritage_selection_matches_the_reference(real: Real) -> None:
    selection = real.result.selection
    reasons = [r.excluded_reason for r in selection.records if r.excluded_reason is not None]

    assert len(selection.records) == 242
    assert len(selection.sites) == 232
    assert {kind.value: n for kind, n in selection.sites.type_sizes().items()} == {
        "tomb": 43,
        "buddhist": 94,
        "fortress": 12,
        "living": 83,
    }
    assert sorted(reasons) == sorted(
        ["natural_heritage"] * 5 + ["no_category"] * 3 + ["relocated", "no_land_cell"]
    )
    effective = {kind.value: part.effective for kind, part in real.result.parts.items()}
    assert effective == pytest.approx(
        {"tomb": 29.52, "buddhist": 58.87, "fortress": 8.0, "living": 48.42}, abs=0.01
    )
    assert int(real.blocks.max()) + 1 == 36


def test_cell_scores_match_the_reference(real: Real) -> None:
    result = real.result
    ids = real.inputs.cell_ids
    for cell_id, expected in CELLS.items():
        row = ids.index(cell_id)
        types = {kind.value: scores for kind, scores in result.type_scores.items()}
        actual = (
            result.risk[row],
            types["tomb"][row],
            types["buddhist"][row],
            types["fortress"][row],
            types["living"][row],
            result.confidence.score[row],
            result.environment[row],
        )
        assert [float(v) for v in actual] == pytest.approx(list(expected), abs=0.1), cell_id


def test_confidence_and_known_site_levels_match_the_reference(real: Real) -> None:
    confidence = real.result.confidence.score.astype(np.float64)

    assert float(confidence.min()) == pytest.approx(30.0, abs=0.1)
    assert float(np.median(confidence)) == pytest.approx(48.1, abs=0.1)
    assert float(confidence.max()) == pytest.approx(70.0, abs=0.1)

    sites = real.result.selection.sites
    levels = levels_of(real.result.risk, RISK.bounds)
    share = np.zeros(5)
    for site in range(len(sites)):
        span = slice(sites.overlap_pointer[site], sites.overlap_pointer[site + 1])
        rows, fractions = sites.overlap_rows[span], sites.overlap_fractions[span]
        share += np.bincount(levels[rows] - 1, weights=fractions, minlength=5) / fractions.sum()
    assert (100 * share / len(sites)).tolist() == pytest.approx(
        [1.7, 10.8, 25.8, 20.9, 40.8], abs=0.1
    )


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        ("full", [25.2, 48.3, 74.4, 95.0]),
        ("proximity_only", [25.3, 54.1, 73.0, 85.4]),
        ("environment_only", [13.1, 34.1, 67.9, 90.2]),
        ("without_rule", [26.1, 48.3, 74.9, 95.0]),
    ],
)
def test_block_validation_matches_the_reference(
    real: Real, method: str, expected: list[float]
) -> None:
    captured = captured_list(estimate(real.run.methods[method], real.blocks))

    assert [entry["site_percent"] for entry in captured] == pytest.approx(expected, abs=0.1)


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (0, [35.4, 74.0, 97.7, 100.0]),  # 고분·묘
        (1, [15.3, 38.5, 70.0, 86.6]),  # 불교유산
        (2, [31.6, 73.5, 83.3, 86.1]),  # 성곽·관아
        (3, [16.8, 45.9, 91.5, 98.4]),  # 생활·생산·기타
    ],
)
def test_block_validation_by_type_matches_the_reference(
    real: Real, number: int, expected: list[float]
) -> None:
    mine = real.result.selection.sites.type_indices == number
    captured = captured_list(estimate(real.run.by_own_type[mine], real.blocks[mine]))

    assert [entry["site_percent"] for entry in captured] == pytest.approx(expected, abs=0.1)
