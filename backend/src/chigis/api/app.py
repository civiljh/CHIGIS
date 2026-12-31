from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from chigis import __version__, region
from chigis.api import (
    addresses,
    alternatives,
    cells,
    datasets,
    embedding,
    features,
    georef,
    graph,
    health,
    heritage_names,
    history,
    laws,
    literature,
    meta,
    oldmap,
    runs,
    terrain,
    tiles,
    timeline,
    workflow,
    zones,
)
from chigis.api.frontend import FrontendFallback
from chigis.api.limits import LimitsMiddleware
from chigis.api.paths import API_V1_PREFIX, DOCS_URL, OPENAPI_URL
from chigis.api.preload import preload
from chigis.api.privacy import install_access_log_privacy
from chigis.config import Settings
from chigis.errors import ERROR_RESPONSES, install_error_handlers
from chigis.histmap.result import HistoryStore
from chigis.i18n.middleware import LanguageMiddleware
from chigis.store import AnalysisStore

DESCRIPTION = (
    "경주시 문화유산 잠재 위험도와 조사 우선순위를 참고 자료로 제공한다. "
    "유적의 위치를 확정하거나 인허가·보존을 판단하지 않는다."
)


def create_app(settings: Settings | None = None) -> FastAPI:
    # 도시 이름(`CHIGIS_REGION`)이 틀리면 첫 요청 때가 아니라 시작에서 멈춘다.
    region.current()
    resolved = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 아직 요청을 받기 전이라 이벤트 루프에서 바로 읽는다.
        if resolved.preload:
            preload(app.state.analysis_store, app.state.address_store)
        yield

    app = FastAPI(
        lifespan=lifespan,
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
    # 후속 기능의 결과도 따로 만든다. 없으면 available=false라고 답할 뿐 서버는 그대로 동작한다.
    app.state.georef_store = georef.create_store(resolved.data_dir)
    app.state.graph_store = graph.create_store(resolved.data_dir)
    app.state.oldmap_store = oldmap.create_store(resolved.data_dir)
    app.state.embedding_store = embedding.create_store(resolved.data_dir)
    app.state.timeline_store = timeline.create_store(resolved.data_dir)
    app.state.terrain_store = terrain.create_store(resolved.data_dir)
    app.state.literature_store = literature.create_store(resolved.data_dir)
    app.state.laws_store = laws.create_store(resolved.data_dir)
    app.state.runs_store = runs.create_store(resolved.data_dir)
    # 주소 찾기 자료(python -m chigis.address)도 따로 만들며 처음 찾을 때 읽는다.
    app.state.address_store = addresses.create_store(resolved.data_dir)
    install_error_handlers(app)
    install_access_log_privacy()
    # 나중에 더한 것이 바깥이다. 제한의 오류 문장도 언어 미들웨어가 옮기도록 먼저 더한다.
    app.add_middleware(
        LimitsMiddleware,
        max_body_kb=resolved.max_body_kb,
        max_calculations=resolved.max_calculations,
    )
    # `/api/v1/`의 JSON 응답은 Accept-Language에 따라 영어로도 낸다(ADR-0014).
    app.add_middleware(LanguageMiddleware)
    app.include_router(health.router, prefix=API_V1_PREFIX)
    app.include_router(datasets.router, prefix=API_V1_PREFIX)
    app.include_router(meta.router, prefix=API_V1_PREFIX)
    app.include_router(cells.router, prefix=API_V1_PREFIX)
    app.include_router(zones.router, prefix=API_V1_PREFIX)
    app.include_router(history.router, prefix=API_V1_PREFIX)
    app.include_router(georef.router, prefix=API_V1_PREFIX)
    app.include_router(graph.router, prefix=API_V1_PREFIX)
    app.include_router(oldmap.router, prefix=API_V1_PREFIX)
    app.include_router(embedding.router, prefix=API_V1_PREFIX)
    app.include_router(timeline.router, prefix=API_V1_PREFIX)
    app.include_router(terrain.router, prefix=API_V1_PREFIX)
    app.include_router(literature.router, prefix=API_V1_PREFIX)
    app.include_router(laws.router, prefix=API_V1_PREFIX)
    app.include_router(runs.router, prefix=API_V1_PREFIX)
    app.include_router(alternatives.router, prefix=API_V1_PREFIX)
    app.include_router(workflow.router, prefix=API_V1_PREFIX)
    app.include_router(features.router, prefix=API_V1_PREFIX)
    app.include_router(addresses.router, prefix=API_V1_PREFIX)
    app.include_router(heritage_names.router, prefix=API_V1_PREFIX)
    # 모든 이름을 받는 tiles.router보다 먼저 등록해야 한다.
    app.include_router(history.tiles_router)
    app.include_router(georef.tiles_router)
    app.include_router(oldmap.tiles_router)
    app.include_router(timeline.tiles_router)
    app.include_router(terrain.tiles_router)
    app.include_router(tiles.router)
    app.router.default = FrontendFallback(resolved.frontend_dir, fallback=app.router.default)
    return app
