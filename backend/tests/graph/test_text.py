"""설명문을 글과 문장으로 바꾸기. 문장은 모두 지어낸 것이다."""

import pytest

from chigis.graph.text import plain_text, sentences


def test_tags_become_nothing_or_a_line_break() -> None:
    markup = "<b>굵은 글</b>이다<br/>다음 줄<BR />끝"

    assert sentences(markup) == ["굵은 글이다", "다음 줄", "끝"]


def test_tags_written_as_character_references_are_dropped_too() -> None:
    markup = "앞 문장.\n&lt;br/&gt;&lt;b&gt;※(옛 이름 → 새 이름)&lt;/b&gt;"

    assert sentences(markup) == ["앞 문장.", "※(옛 이름 → 새 이름)"]


@pytest.mark.parametrize("text", ["<고려사>에 나온다", "<崔應賢>이 지었다", "< 비교 >"])
def test_angle_brackets_that_are_part_of_the_text_stay(text: str) -> None:
    assert sentences(text) == [text]
    assert sentences(text.replace("<", "&lt;").replace(">", "&gt;")) == [text]


def test_character_references_are_resolved() -> None:
    assert plain_text("&#39;가&#39; &quot;나&quot; &amp;") == "'가' \"나\" &"


def test_compatibility_ideographs_are_normalized() -> None:
    assert plain_text("\ufa19") == "\u795e"


def test_a_period_ends_a_sentence_only_before_space_or_the_end() -> None:
    text = "높이는 10.29m이다. 다음 문장이다.『붙은 글』은 나누지 않는다.\n끝."

    assert sentences(text) == [
        "높이는 10.29m이다.",
        "다음 문장이다.『붙은 글』은 나누지 않는다.",
        "끝.",
    ]


def test_spaces_are_collapsed_and_empty_sentences_dropped() -> None:
    text = "\t가  나\u3000다 \n\n \n라\r\n"

    assert sentences(text) == ["가 나 다", "라"]
