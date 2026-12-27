"""요청을 받기 전에 분석 결과와 주소 색인을 읽는다(`CHIGIS_PRELOAD`).

읽지 못해도 서버는 켜진다. 그 자료를 쓰는 요청은 미리 읽지 않았을 때와 같이 답한다.
"""

import logging

from chigis.address.result import AddressStore
from chigis.results import ResultUnavailableError
from chigis.store import AnalysisStore, DataNotReadyError

logger = logging.getLogger(__name__)


def _analysis(store: AnalysisStore) -> None:
    try:
        store.current()
    except DataNotReadyError as error:
        logger.warning("분석 결과를 미리 읽지 못했습니다: %s", error)
    except Exception:
        logger.exception("분석 결과를 미리 읽다가 오류가 났습니다.")


def _addresses(store: AddressStore) -> None:
    try:
        if store.index() is None:
            logger.warning("주소 자료가 없어 미리 읽지 않았습니다.")
    except ResultUnavailableError as error:
        logger.warning("주소 자료를 미리 읽지 못했습니다: %s", error)
    except Exception:
        logger.exception("주소 자료를 미리 읽다가 오류가 났습니다.")


def preload(analysis_store: AnalysisStore, address_store: AddressStore) -> None:
    # 읽는 동안의 메모리가 큰 분석 결과를 먼저 읽는다.
    _analysis(analysis_store)
    _addresses(address_store)
