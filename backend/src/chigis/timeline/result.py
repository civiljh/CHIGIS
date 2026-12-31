"""`data/timeline/timeline.json`의 형식(연도별 변화)과, 그것이 가리키는 타일의 이름. 지금은 판 번호,
만든 시각, 타일의 기록만 있다. 나머지 항목은 결과를 만들 때 늘린다.
"""

from typing import Final

from chigis.results_tiles import TiledDocument

DIRNAME: Final = "timeline"
DOCUMENT_NAME: Final = "timeline.json"
TILES_NAME: Final = "timeline.pmtiles"


class TimelineDocument(TiledDocument):
    """`timeline.json`."""
