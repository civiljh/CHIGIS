"""`/api/v1/alternatives/…`의 번역 규칙(성공 응답).

문장은 `alternatives.texts_en`이 만들므로 구역 분석처럼 자료에서 온 이름만 옮긴다. 대안과 구역의
이름은 사용자가 붙인 것이라 그대로 둔다.
"""

from typing import Final

from chigis.i18n.paths.base import PathRules, class_rules, heritage_rules

PATHS: Final[PathRules] = {
    "alternatives/analyze": {
        **class_rules(
            *(
                f"{part}.{metric}"
                for part in ("inside", "surroundings")
                for metric in ("risk", "environment", "confidence", "uncertainty", "types[]")
            )
        ),
        **heritage_rules("heritage.overlaps[]"),
        **heritage_rules("heritage.nearby[]"),
        **heritage_rules("heritage.nearest"),
        "limitations[]": "text",
    },
}
