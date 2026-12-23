from fastapi import Request

from chigis.config import Settings
from chigis.store import AnalysisStore


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_analysis_store(request: Request) -> AnalysisStore:
    store: AnalysisStore = request.app.state.analysis_store
    return store
