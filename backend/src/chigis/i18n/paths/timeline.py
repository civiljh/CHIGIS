"""`/api/v1/timeline`, `/api/v1/terrain`(ADR-0020)의 번역 규칙(성공 응답).

응답은 `{available, result}`이고 `result`가 만든 결과 문서다. 수와 식별자는 그대로 둔다.
"""

from typing import Final

from chigis.i18n.paths.base import PathRules

PATHS: Final[PathRules] = {
    "timeline": {
        "result.limitations[]": "text",
        "result.sources[].title": "text",
        "result.sources[].attribution[]": "text",
        "result.levels[].name": "text",
        "result.change_classes[].name": "text",
        "result.years[].known.by_type[].name": "text",
        "result.years[].added.by_type[].name": "text",
        "result.years[].settled.by_level[].name": "text",
        "result.sites[].name": "heritage",
    },
    "terrain": {
        "result.notes[]": "text",
        "result.source.title": "text",
        "result.source.attribution[]": "text",
    },
}
