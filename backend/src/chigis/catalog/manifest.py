"""수집 기록(manifest). 수집할 때마다 달라지는 값을 `data/raw/<dataset_id>/manifest.json`에 둔다.

manifest는 수집이 끝났을 때 마지막에 한 번 쓴다. 있으면 결과 파일이 이 해시로 저장되었다는 뜻이다.
수집이 중간에 끊긴 데이터셋에는 manifest가 없으며, 받아 둔 원본 파일은 이어받기에 쓴다.
"""

import hashlib
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError, field_validator

from chigis.catalog.quality import QualityCheck

MANIFEST_VERSION: Final = 1
MANIFEST_FILENAME: Final = "manifest.json"

FileRole = Literal["source", "derived"]
# downloaded: 이 도구가 요청해서 받음. inherited: 도구가 요청 기록을 남기기 전에 받아 둔 파일로,
# retrieved_at은 로컬 파일의 수정 시각이며 실제로 받은 시각보다 늦을 수 있다.
FileOrigin = Literal["downloaded", "inherited"]


class ManifestError(Exception):
    """manifest를 읽을 수 없다. 메시지는 사용자에게 보여 줄 수 있는 한국어다."""


class ManifestFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(description="데이터셋 폴더 기준 상대 경로(/ 구분)")
    role: FileRole = Field(description="source: 받은 원본, derived: 원본에서 만든 결과")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)
    url: str | None = Field(description="요청한 주소. 결과 파일이면 null")
    retrieved_at: datetime | None = Field(description="받은 시각(UTC). 모르면 null")
    origin: FileOrigin | None = Field(description="원본 파일의 출처. 결과 파일이면 null")

    @field_validator("path")
    @classmethod
    def _path_stays_inside(cls, value: str) -> str:
        parts = PurePosixPath(value).parts
        if not parts or PurePosixPath(value).is_absolute() or ".." in parts or "\\" in value:
            raise ValueError("상대 경로여야 하며 폴더 밖을 가리킬 수 없습니다")
        return value


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_version: Literal[1]
    dataset_id: str
    retrieved_at: datetime = Field(description="가장 최근에 받은 원본 파일의 시각(UTC)")
    record_count: int = Field(ge=0)
    counts: dict[str, int] = Field(description="이전 수집과 비교하는 건수(예: 구역 종류별)")
    files: list[ManifestFile]
    inputs: dict[str, str] = Field(
        description="이 데이터셋이 의존한 다른 자료의 식별값(해시). 바뀌면 다시 만들어야 한다"
    )
    quality: list[QualityCheck]
    notes: list[str]
    details: dict[str, JsonValue] = Field(description="데이터셋별 부가 정보")
    tool_version: str


def sha256_of(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_manifest(path: Path) -> Manifest | None:
    """manifest를 읽는다. 파일이 없으면 None, 읽을 수 없거나 형식이 틀리면 ManifestError."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise ManifestError(f"파일을 읽을 수 없습니다({type(exc).__name__})") from exc
    try:
        return Manifest.model_validate_json(text)
    except ValidationError as exc:
        # 입력 내용은 되돌리지 않고 어느 항목이 틀렸는지만 알린다.
        fields = sorted(
            {".".join(str(part) for part in e["loc"]) or "(전체)" for e in exc.errors()}
        )
        raise ManifestError(f"형식이 올바르지 않습니다(항목: {', '.join(fields[:5])})") from exc
    except RecursionError as exc:
        raise ManifestError("JSON 중첩이 너무 깊습니다") from exc


def resolve_inside(raw_dir: Path, relative: str) -> Path:
    return raw_dir.joinpath(*PurePosixPath(relative).parts)


def missing_outputs(manifest: Manifest, raw_dir: Path) -> list[str]:
    """manifest에 적힌 결과 파일(derived) 가운데 디스크에 없는 것. 내용은 확인하지 않는다."""
    return [
        entry.path
        for entry in manifest.files
        if entry.role == "derived" and not resolve_inside(raw_dir, entry.path).is_file()
    ]


def changed_files(manifest: Manifest, raw_dir: Path) -> list[str]:
    """manifest의 모든 파일을 다시 해시해 없거나 달라진 것을 찾는다. 비어 있으면 그대로다."""
    problems: list[str] = []
    for entry in manifest.files:
        target = resolve_inside(raw_dir, entry.path)
        try:
            if target.stat().st_size != entry.size_bytes or sha256_of(target) != entry.sha256:
                problems.append(entry.path)
        except OSError:
            problems.append(entry.path)
    return problems
