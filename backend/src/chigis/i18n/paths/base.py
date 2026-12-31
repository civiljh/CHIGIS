"""번역 규칙의 형식과 여러 주소가 함께 쓰는 자리 묶음.

`i18n.rules`와 `i18n.paths`의 모듈이 모두 가져오므로, 다른 번역 모듈을 가져오지 않는다.
"""

from collections.abc import Mapping
from typing import Final, Literal

Kind = Literal["text", "heritage", "entity", "era", "term", "checks"]
Rules = Mapping[str, Kind]
# 주소 이름 → 규칙. `/`로 끝나는 이름은 그 앞부분으로 시작하는 주소 모두에 쓴다.
PathRules = Mapping[str, Rules]

_HERITAGE_FIELDS: Final[Rules] = {"name": "heritage", "designation": "term", "era": "era"}


def heritage_rules(prefix: str) -> Rules:
    """`prefix` 자리의 유산 하나: 이름, 지정 종목, 시대."""
    return {f"{prefix}.{field}": kind for field, kind in _HERITAGE_FIELDS.items()}


def class_rules(*prefixes: str) -> Rules:
    """`prefixes` 자리의 등급표마다의 등급 이름."""
    return {f"{prefix}.classes[].label": "text" for prefix in prefixes}
