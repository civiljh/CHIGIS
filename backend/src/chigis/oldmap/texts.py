"""결과 파일에 담아 화면에 그대로 보여 주는 문구.

서버의 번역표가 이 문장을 열쇠로 쓴다. 문장을 바꾸면 영어 문장도 함께 바꾼다.
"""

from typing import Final

from chigis.oldmap.codes import ClassId, CoverId, SymbolId

TITLE: Final = "옛 지도에서 읽은 땅 쓰임"

CLASS_NAMES: Final[dict[ClassId, str]] = {
    "paddy": "논",
    "dry": "밭·뜰",
    "village": "마을",
    "forest": "숲",
    "waste": "황무지",
    "sand": "모래·물가",
}
CLASS_LEGENDS: Final[dict[ClassId, str]] = {
    "paddy": "畓 (논)",
    "dry": "畑又ハ庭地 (밭 또는 뜰, 범례에서 빈칸)",
    "village": "범례에 없음 (집을 그린 자리)",
    "forest": "鍼葉樹林·濶葉樹林·矮松地 (침엽수·활엽수·작은 소나무 땅)",
    "waste": "荒地 (황무지)",
    "sand": "沙地·礫地 (모래땅·자갈땅)와 물가",
}
SYMBOL_NAMES: Final[dict[SymbolId, str]] = {
    "paddy": "논",
    "waste": "황무지",
    "pine": "작은 소나무",
    "conifer": "침엽수",
    "broadleaf": "활엽수",
    "trig": "삼각점",
}
COVER_NAMES: Final[dict[CoverId, str]] = {
    "forest": "숲",
    "cropland": "농경지",
    "built": "시가지",
    "water": "물",
    "other": "그 밖",
}
CHANGE_NAMES: Final = ("그대로", "숲이 됨", "시가지가 됨", "농경지가 됨", "그 밖으로 바뀜")
LEVEL_NAMES: Final = ("낮음", "보통", "높음")

_AI_NOTE: Final = (
    "땅 쓰임은 AI가 지도의 기호를 읽어 나눈 것입니다. 견준 라벨도 AI가 읽었고 전문가의 검수를 "
    "받지 않았습니다."
)
_BLANK_NOTE: Final = (
    "지도의 빈칸은 범례에 따라 밭·뜰로 읽었습니다. 표시가 없어 빈칸인 곳도 섞여 있을 수 있습니다."
)
_POSITION_NOTE: Final = (
    "옛 지도의 위치는 수십 m 어긋날 수 있습니다. 100m 칸 하나하나보다 넓은 모습을 보세요."
)
_NOW_NOTE: Final = (
    "지금의 모습은 위성으로 만든 토지피복 자료(ESA WorldCover 2021)이며, 그 자료의 틀림은 범위에 "
    "들어 있지 않습니다."
)
_SAMPLE_NOTE: Final = (
    "시 전체의 비율은 이 지도에서 세지 않고 무작위로 고른 칸 {cells}곳을 읽어 쟀습니다."
)
_HERITAGE_NOTE: Final = (
    "절, 왕릉, 성터 같은 유산 기호는 찾지 않았습니다. 위험도 계산에도 쓰지 않습니다."
)
_HISTORY_NOTE: Final = "일제강점기에 군사 목적으로 만든 지도입니다."
OFTEN_WRONG_NOTE: Final = (
    "시험에서 {names}(으)로 보인 칸은 절반 넘게 라벨과 달랐습니다. 자주 틀립니다."
)

LICENSE: Final = (
    "옛 지도: Public Domain Mark 1.0. 지금의 땅: ESA WorldCover 2021(CC BY 4.0). "
    "표고: Copernicus WorldDEM-30 이용 조건. 하천·시 경계: OpenStreetMap(ODbL 1.0)."
)


def notes(random_cells: int) -> tuple[str, ...]:
    """언제나 보이는 한계 문구."""
    return (
        _AI_NOTE,
        _BLANK_NOTE,
        _POSITION_NOTE,
        _NOW_NOTE,
        _SAMPLE_NOTE.format(cells=random_cells),
        _HERITAGE_NOTE,
        _HISTORY_NOTE,
    )
