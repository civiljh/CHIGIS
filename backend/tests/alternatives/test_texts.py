"""대안 분석의 문장: 두 언어의 수가 같고, 영어판에 한글이 없으며, 단정하지 않는다 (ADR-0014)."""

from collections.abc import Callable
from typing import Any, Final

import pytest

from chigis.alternatives import texts, texts_en
from tests.i18n.support import assert_english
from tests.zone.support import assert_no_assertions

CASES: Final[list[tuple[str, tuple[Any, ...], dict[str, Any]]]] = [
    (
        "merged_area_threshold_detail",
        (40_000.4,),
        {"zone_count": 2, "may_apply": True, "each_below": True},
    ),
    (
        "merged_area_threshold_detail",
        (123_456.0,),
        {"zone_count": 10, "may_apply": True, "each_below": False},
    ),
    (
        "merged_area_threshold_detail",
        (29_999.9,),
        {"zone_count": 3, "may_apply": False, "each_below": True},
    ),
    ("warning_smaller_than_cell", (), {}),
    ("warning_partly_water", (1234.5,), {}),
    ("warning_partly_outside", (5000.0,), {"percent": 37.5}),
    ("warning_partly_outside", (5000.0,), {"percent": 100.0}),
    ("warning_zones_overlap", (2659.5,), {}),
    ("warning_depth_missing", (1,), {}),
    ("warning_depth_missing", (3,), {}),
]


def _say(module: object, name: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    function: Callable[..., str] = getattr(module, name)
    return function(*args, **kwargs)


@pytest.mark.parametrize(("name", "args", "kwargs"), CASES)
def test_both_languages_say_the_same_numbers(
    name: str, args: tuple[Any, ...], kwargs: dict[str, Any]
) -> None:
    korean, english = _say(texts, name, args, kwargs), _say(texts_en, name, args, kwargs)
    assert_english(korean, english)
    assert_no_assertions(korean)


def test_the_message_about_far_heritage_is_translated() -> None:
    assert_english(texts.FAR_FROM_KNOWN_SITES_MESSAGE, texts_en.FAR_FROM_KNOWN_SITES_MESSAGE)
    assert_no_assertions(texts.FAR_FROM_KNOWN_SITES_MESSAGE)


def test_the_overlap_warning_names_the_area_and_the_volume() -> None:
    assert texts.warning_zones_overlap(2659.5) == (
        "구역끼리 2,659㎡ 겹칩니다. 합친 면적에는 한 번만 넣었지만, "
        "굴착 예상 면적과 부피에는 두 번 들어갈 수 있습니다."
    )
    assert texts_en.warning_zones_overlap(2659.5) == (
        "The zones overlap each other by 2,659 m². The combined area counts it only once, "
        "but the expected excavation area and volume may count it twice."
    )


def test_one_zone_left_out_is_said_in_the_singular() -> None:
    assert texts_en.warning_depth_missing(1).startswith("1 zone without an excavation depth is")
    assert texts_en.warning_depth_missing(2).startswith("2 zones without an excavation depth are")
