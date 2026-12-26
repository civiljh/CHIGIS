"""영어로 옮기지 못한 자리를 자리마다 한 번만 남긴다.

내용은 남기지 않는다. 사용자가 붙인 이름이나 위치가 섞일 수 있다.
"""

import logging

logger = logging.getLogger(__name__)

_reported: set[str] = set()


def note_untranslated(location: str) -> None:
    """`location`(예: `datasets:datasets[].title`)에 옮기지 못한 글이 있음을 남긴다."""
    if location not in _reported:
        _reported.add(location)
        logger.warning("영어로 옮기지 못한 항목이 있어 한국어로 보냅니다: %s", location)
