import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from chigis import APP_NAME, __version__
from chigis.api.dependencies import get_settings
from chigis.config import Settings

logger = logging.getLogger(__name__)

MANIFEST_RELATIVE_PATH: Final = Path("build") / "manifest.json"


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(description="서버가 요청을 처리할 수 있으면 ok")
    app: str = Field(description="앱 이름")
    version: str = Field(description="백엔드 버전")
    data_ready: bool = Field(
        description=(
            "분석 결과(data/build/manifest.json)가 준비되었는지 여부. "
            "false는 서버 오류가 아니라 분석 데이터를 아직 만들지 않았거나 읽을 수 없다는 뜻이다."
        )
    )
    time: datetime = Field(description="서버 시각(UTC, ISO 8601)")


def _not_ready(manifest: Path, reason: str) -> bool:
    logger.warning(
        "분석 manifest를 사용할 수 없어 data_ready=false로 응답합니다: %s: %s", manifest, reason
    )
    return False


def is_data_ready(data_dir: Path) -> bool:
    """manifest.json이 있고, JSON 객체이며, 비어 있지 않은 문자열 analysis_id가 있을 때만 True.

    파일이 아직 없는 것은 정상 상태라 조용히 False를 돌려준다. 파일이 있는데 쓸 수 없으면
    원인을 경고 로그로 남긴다(manifest 내용은 로그에 쓰지 않는다).
    """
    manifest = data_dir / MANIFEST_RELATIVE_PATH
    try:
        text = manifest.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    except (OSError, UnicodeDecodeError) as exc:
        return _not_ready(manifest, f"파일을 읽을 수 없습니다 ({type(exc).__name__})")

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return _not_ready(
            manifest, f"JSON 형식이 올바르지 않습니다 ({exc.msg}, {exc.lineno}행 {exc.colno}열)"
        )
    except RecursionError:
        return _not_ready(manifest, "JSON 중첩이 너무 깊습니다")

    if not isinstance(payload, dict):
        return _not_ready(manifest, "최상위 값이 JSON 객체가 아닙니다")
    analysis_id = payload.get("analysis_id")
    if not isinstance(analysis_id, str) or not analysis_id.strip():
        return _not_ready(manifest, "analysis_id가 없거나 비어 있습니다")
    return True


router = APIRouter(tags=["system"])


@router.get("/health", summary="서버 상태 확인")
def get_health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    # 파일을 읽으므로 async가 아닌 일반 함수로 두어 이벤트 루프를 막지 않게 한다.
    return HealthResponse(
        status="ok",
        app=APP_NAME,
        version=__version__,
        data_ready=is_data_ready(settings.data_dir),
        time=datetime.now(UTC).replace(microsecond=0),
    )
