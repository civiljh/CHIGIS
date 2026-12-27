from pathlib import Path
from typing import Final

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/chigis/config.py 기준으로 저장소 루트를 찾는다. 편집 가능(editable) 설치,
# 즉 `uv sync`로 만든 개발 환경에서만 소스 폴더를 가리키므로 wheel로 배포할 때는 다시 정해야 한다.
REPO_ROOT: Final = Path(__file__).resolve().parents[3]

PORT_MIN: Final = 1
PORT_MAX: Final = 65535


class Settings(BaseSettings):
    """환경변수(CHIGIS_*)와 저장소 루트의 .env에서 읽는 실행 설정."""

    model_config = SettingsConfigDict(
        env_prefix="CHIGIS_",
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        # .env.example이 빈 값이므로, 복사해서 그대로 써도 기본값이 유지되어야 한다.
        env_ignore_empty=True,
        # .env는 프런트엔드 변수(NEXT_PUBLIC_*)와 함께 쓰이므로 모르는 키는 무시한다.
        extra="ignore",
    )

    data_dir: Path = REPO_ROOT / "data"
    frontend_dir: Path = REPO_ROOT / "frontend" / "out"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=PORT_MIN, le=PORT_MAX)
    max_body_kb: int = Field(default=512, ge=1)
    max_calculations: int = Field(default=2, ge=1)
    preload: bool = False
