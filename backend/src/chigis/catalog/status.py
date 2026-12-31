"""카탈로그 항목에 수집 결과(manifest)를 붙인 현재 상태. `GET /api/v1/datasets`가 쓴다.

원본(`data/raw`)을 올리지 않은 서버는 미리 내보낸 상태 파일(`chigis.catalog.export`)을 읽는다.
"""

import logging
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chigis.catalog.manifest import ManifestError, missing_outputs, read_manifest
from chigis.catalog.models import DATASET_ID_PATTERN, DatasetRecord
from chigis.catalog.quality import QualityCheck, summarize
from chigis.catalog.store import (
    RAW_DIRNAME,
    catalog_path,
    load_catalog,
    manifest_path,
    raw_dir,
    status_path,
)

logger = logging.getLogger(__name__)

STATUS_SCHEMA_VERSION: Final = 1
STATUS_FILE_PROBLEM: Final = (
    "데이터셋 상태 파일(status.json)을 읽을 수 없거나 형식을 알 수 없습니다."
)


class QualityReport(BaseModel):
    checks: list[QualityCheck]
    summary: dict[str, int] = Field(description="상태별 검사 수(pass, warn, fail). 점수가 아니다")


class DatasetStatus(DatasetRecord):
    fetched: bool = Field(description="수집을 마치고 결과 파일이 있으면 true")
    retrieved_at: datetime | None = Field(
        description="가장 최근에 받은 시각(UTC). 받지 않았으면 null"
    )
    record_count: int | None = Field(
        description="결과의 수량(단위는 record_unit). 받지 않았으면 null"
    )
    quality: QualityReport | None = Field(description="품질 검사 결과. 받지 않았으면 null")
    problem: str | None = Field(
        description="수집 기록을 쓸 수 없을 때의 설명(한국어). 정상이거나 아직 받지 않았으면 null"
    )


def _unfetched(record: DatasetRecord, problem: str | None = None) -> DatasetStatus:
    return DatasetStatus(
        **record.model_dump(),
        fetched=False,
        retrieved_at=None,
        record_count=None,
        quality=None,
        problem=problem,
    )


def dataset_status(record: DatasetRecord, data_dir: Path) -> DatasetStatus:
    folder = raw_dir(data_dir, record.dataset_id)
    try:
        manifest = read_manifest(manifest_path(data_dir, record.dataset_id))
    except ManifestError as exc:
        return _unfetched(record, f"수집 기록(manifest.json)을 쓸 수 없습니다: {exc}")
    if manifest is None:
        return _unfetched(record)
    if manifest.dataset_id != record.dataset_id:
        return _unfetched(record, "수집 기록(manifest.json)의 dataset_id가 이 항목과 다릅니다.")
    missing = missing_outputs(manifest, folder)
    if missing:
        return _unfetched(record, f"수집 기록에 적힌 결과 파일이 없습니다: {', '.join(missing)}")
    return DatasetStatus(
        **record.model_dump(),
        fetched=True,
        retrieved_at=manifest.retrieved_at,
        record_count=manifest.record_count,
        quality=QualityReport(checks=manifest.quality, summary=summarize(manifest.quality)),
        problem=None,
    )


def _require_unique(dataset_ids: Sequence[str]) -> None:
    if len(set(dataset_ids)) != len(dataset_ids):
        raise ValueError("dataset_id가 중복되었습니다")


class StatusFile(BaseModel):
    """`data/catalog/status.json`을 쓰는 모양. 읽을 때는 `_SavedStatusFile`을 쓴다."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    created_at: datetime
    datasets: list[DatasetStatus]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        _require_unique([entry.dataset_id for entry in self.datasets])
        return self


class _SavedResult(BaseModel):
    """상태 파일의 항목에서 읽는 값. 설명 칸은 datasets.json의 것을 쓰므로 나머지는 보지 않는다.

    설명 칸이 늘기 전에 내보낸 파일도 읽어야 해서, 설명 칸이 모자라거나 달라도 오류가 아니다.
    """

    model_config = ConfigDict(extra="ignore")

    dataset_id: str = Field(pattern=DATASET_ID_PATTERN)
    fetched: bool
    retrieved_at: datetime | None
    record_count: int | None
    quality: QualityReport | None
    problem: str | None


class _SavedStatusFile(BaseModel):
    """상태 파일을 읽는 모양. 최상위는 쓰는 모양(`StatusFile`)처럼 엄격하다."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    created_at: datetime
    datasets: list[_SavedResult]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        _require_unique([entry.dataset_id for entry in self.datasets])
        return self


def _with_saved(record: DatasetRecord, saved: _SavedResult | None) -> DatasetStatus:
    """설명 항목은 카탈로그에서, 수집 결과는 상태 파일에서 가져온다."""
    if saved is None:
        return _unfetched(record)
    return DatasetStatus(
        **record.model_dump(),
        fetched=saved.fetched,
        retrieved_at=saved.retrieved_at,
        record_count=saved.record_count,
        quality=saved.quality,
        problem=saved.problem,
    )


def _from_status_file(records: list[DatasetRecord], path: Path) -> list[DatasetStatus]:
    try:
        document = _SavedStatusFile.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        # 입력 내용은 남기지 않고 어느 항목이 틀렸는지만 적는다.
        fields = sorted(
            {".".join(str(part) for part in e["loc"]) or "(전체)" for e in exc.errors()}
        )
        reason = f"형식 오류(항목: {', '.join(fields[:5])})"
    except (OSError, UnicodeDecodeError, RecursionError) as exc:
        reason = type(exc).__name__
    else:
        saved = {entry.dataset_id: entry for entry in document.datasets}
        return [_with_saved(record, saved.get(record.dataset_id)) for record in records]
    logger.error("데이터셋 상태 파일을 쓸 수 없습니다: %s: %s", reason, path)
    return [_unfetched(record, STATUS_FILE_PROBLEM) for record in records]


def collected_statuses(data_dir: Path) -> list[DatasetStatus]:
    """`data/raw`의 수집 기록만으로 만든 상태. 상태 파일은 읽지 않는다."""
    return [dataset_status(record, data_dir) for record in load_catalog(catalog_path(data_dir))]


def dataset_statuses(data_dir: Path) -> list[DatasetStatus]:
    """카탈로그 전체의 상태. 카탈로그 파일이 없거나 틀리면 CatalogError.

    `data/raw` 폴더가 아예 없고 상태 파일이 있으면 상태 파일로 답한다.
    """
    saved = status_path(data_dir)
    if not (data_dir / RAW_DIRNAME).exists() and saved.exists():
        return _from_status_file(load_catalog(catalog_path(data_dir)), saved)
    return collected_statuses(data_dir)
