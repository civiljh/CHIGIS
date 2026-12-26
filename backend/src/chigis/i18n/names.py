"""유산·인물·절·문헌·시대·낱말의 영어 이름과 그 밖의 낱말.

`tables/*.tsv`(`한국어|English`)는 검토를 거친 번역 표를 그대로 옮긴 것이다. 표에 없는 낱말만
아래에 더한다. 영어 유산 이름과 법 이름은 참고용이며 공식 이름이 아니다.

이 모듈은 구역 분석 문장(`chigis.zone.texts_en`)도 쓰므로 다른 번역 모듈을 불러오지 않는다.
"""

from functools import cache
from importlib import resources
from typing import Final

# 표에 없는 종목(`chigis.zone.designation`이 아는 종목 가운데)
_EXTRA_TERMS: Final = {
    "명승": "Scenic Site",
    "자연유산자료": "Natural Heritage Material",
    "시도등록문화유산": "Provincial Registered Cultural Heritage",
}
# 누구인지 가를 수 없어 잇지 않은 이름(관계 결과의 `summary.ambiguous_names`)
_EXTRA_ENTITIES: Final = {
    "고종": "Gojong",
    "성종": "Seongjong",
}
# 지표의 다섯 등급 이름(`chigis.risk.params`)
CLASS_LABELS: Final = {
    "매우 낮음": "Very low",
    "낮음": "Low",
    "보통": "Moderate",
    "높음": "High",
    "매우 높음": "Very high",
}


def _table(name: str) -> dict[str, str]:
    path = resources.files("chigis.i18n").joinpath("tables", f"{name}.tsv")
    rows = (line.split("|", 1) for line in path.read_text(encoding="utf-8").splitlines() if line)
    return {korean: english for korean, english in rows}


@cache
def heritage_names() -> dict[str, str]:
    return _table("heritage")


@cache
def entity_names() -> dict[str, str]:
    return _table("entities") | _EXTRA_ENTITIES


@cache
def era_names() -> dict[str, str]:
    return _table("eras")


@cache
def term_names() -> dict[str, str]:
    """종목, 왕조, 역할, 지역, 문헌 갈래."""
    return _table("terms") | _EXTRA_TERMS
