"""이름 뒤의 조사."""

import pytest

from chigis import region


@pytest.mark.parametrize(
    ("word", "pair", "expected"),
    [
        ("경주시", "은/는", "경주시는"),
        ("경주시", "이/가", "경주시가"),
        ("경주시", "을/를", "경주시를"),
        ("경주시", "으로/로", "경주시로"),
        ("시험군", "은/는", "시험군은"),
        ("시험군", "이/가", "시험군이"),
        ("시험군", "을/를", "시험군을"),
        ("시험군", "으로/로", "시험군으로"),
        ("시험길", "은/는", "시험길은"),
        ("시험길", "으로/로", "시험길로"),  # ㄹ 받침 뒤에는 "로"
    ],
)
def test_the_particle_follows_the_final_consonant(word: str, pair: str, expected: str) -> None:
    assert region.with_josa(word, pair) == expected
    assert word + region.particle(word, pair) == expected


@pytest.mark.parametrize("word", ["Gyeongju", "A1", ""])
def test_a_word_that_does_not_end_in_hangul_is_refused(word: str) -> None:
    with pytest.raises(ValueError, match="한글"):
        region.particle(word, "은/는")
