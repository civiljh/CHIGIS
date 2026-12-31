"""이름 뒤에 붙는 조사를 받침에 맞춰 고른다(예: 경주시는, 시험군은)."""

from typing import Final

_FIRST_SYLLABLE: Final = ord("가")
_SYLLABLES: Final = 11172
_FINALS: Final = 28
_RIEUL: Final = 8  # 받침 ㄹ의 번호


def ends_in_hangul(word: str) -> bool:
    """마지막 글자가 한글 음절인지."""
    return bool(word) and 0 <= ord(word[-1]) - _FIRST_SYLLABLE < _SYLLABLES


def particle(word: str, pair: str) -> str:
    """`word` 뒤에 올 조사만 돌려준다. `pair`는 "받침이 있을 때/없을 때"다(예: "은/는").

    "으로/로"는 ㄹ 받침 뒤에도 "로"를 쓴다. 이름과 조사 사이에 괄호나 따옴표가 있으면 이 함수를
    쓰고, 바로 붙으면 `with_josa`를 쓴다.
    """
    with_final, without_final = pair.split("/")
    if not ends_in_hangul(word):
        raise ValueError(f"한글로 끝나지 않는 말에는 조사를 고를 수 없습니다: {word!r}")
    final = (ord(word[-1]) - _FIRST_SYLLABLE) % _FINALS
    if final == 0 or (final == _RIEUL and pair == "으로/로"):
        return without_final
    return with_final


def with_josa(word: str, pair: str) -> str:
    """`word`에 조사를 붙인 말. `with_josa("경주시", "은/는")`은 "경주시는"이다."""
    return word + particle(word, pair)
