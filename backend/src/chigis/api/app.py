from fastapi import FastAPI

from chigis import __version__
from chigis.api import cells, datasets, health, history, meta, tiles, zones
from chigis.api.frontend import FrontendFallback
from chigis.api.paths import API_V1_PREFIX, DOCS_URL, OPENAPI_URL
from chigis.api.privacy import install_access_log_privacy
from chigis.config import Settings
from chigis.errors import ERROR_RESPONSES, install_error_handlers
from chigis.histmap.result import HistoryStore
from chigis.store import AnalysisStore

DESCRIPTION = (
    "경주시 문화유산 잠재 위험도와 조사 우선순위를 참고 자료로 제공한다. "
    "유적의 위치를 확정하거나 인허가·보존을 판단하지 않는다."
)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings if settings is not None else Settings()
    app = FastAPI(
        title="CHIGIS API",
        description=DESCRIPTION,
        version=__version__,
        docs_url=DOCS_URL,
        openapi_url=OPENAPI_URL,
        # 아래 둘은 FastAPI 기본값이 /api 밖(/redoc, /docs/oauth2-redirect)에 경로를 만든다.
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        responses=ERROR_RESPONSES,
    )
    app.state.settings = resolved
    # 분석 결과는 처음 필요할 때 읽는다. 결과가 없어도 서버와 health는 동작한다.
    app.state.analysis_store = AnalysisStore(resolved.data_dir)
    # 과거 지도는 분석 결과와 따로 만든다. 없으면 레이어만 나오지 않는다.
    app.state.history_store = HistoryStore(resolved.data_dir)
    install_error_handlers(app)
    install_access_log_privacy()
    app.include_router(health.router, prefix=API_V1_PREFIX)
    app.include_router(datasets.router, prefix=API_V1_PREFIX)
    app.include_router(meta.router, prefix=API_V1_PREFIX)
    app.include_router(cells.router, prefix=API_V1_PREFIX)
    app.include_router(zones.router, prefix=API_V1_PREFIX)
    app.include_router(history.router, prefix=API_V1_PREFIX)
    # 모든 이름을 받는 tiles.router보다 먼저 등록해야 한다.
    app.include_router(history.tiles_router)
    app.include_router(tiles.router)
    app.router.default = FrontendFallback(resolved.frontend_dir, fallback=app.router.default)
    return app
