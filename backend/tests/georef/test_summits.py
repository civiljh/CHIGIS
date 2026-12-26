"""새 확인 지점 99곳(ADR-0009). 값은 고치지 않는다."""

import numpy as np

from chigis.georef import corners
from chigis.georef.summits import SUMMITS
from chigis.histmap.sheets import CHECKPOINTS, SHEETS

SHEET_OF = {sheet.sheet_id: sheet for sheet in SHEETS}


def now_errors() -> np.ndarray:
    """지금 방식의 자리에서 봉우리까지의 거리(m)."""
    errors = []
    for summit in SUMMITS:
        sheet = SHEET_OF[summit.sheet_id]
        ground = corners.to_ground(sheet, np.array([summit.pixel]))[0]
        errors.append(np.hypot(*(ground - summit.target)))
    return np.array(errors)


def test_the_list_has_99_summits_of_which_55_are_clear() -> None:
    assert len(SUMMITS) == 99
    assert sum(summit.clear for summit in SUMMITS) == 55


def test_every_summit_is_on_a_sheet_and_inside_its_neatline() -> None:
    assert {summit.sheet_id for summit in SUMMITS} <= set(SHEET_OF)
    for summit in SUMMITS:
        sheet = SHEET_OF[summit.sheet_id]
        fraction = corners.frame_fraction_of_pixels(sheet, np.array([summit.pixel]))
        assert np.all((fraction >= 0) & (fraction <= 1)), summit


def test_the_current_method_puts_each_summit_within_200m_of_its_peak() -> None:
    assert now_errors().max() <= 200


def test_no_summit_is_near_a_checkpoint_used_before() -> None:
    before = np.array([point.target for point in CHECKPOINTS])

    for summit in SUMMITS:
        assert np.linalg.norm(before - summit.target, axis=1).min() > 500, summit
