"""카탈로그 항목에 수집 결과(manifest)를 붙인 현재 상태. `GET /api/v1/datasets`가 쓴다."""

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from chigis.catalog.manifest import ManifestError, missing_outputs, read_manifest
from chigis.catalog.models import DatasetRecord
from chigis.catalog.quality import QualityCheck, summarize
from chigis.catalog.store import catalog_path, load_catalog, manifest_path, raw_dir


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


def dataset_statuses(data_dir: Path) -> list[DatasetStatus]:
    """카탈로그 전체의 상태. 카탈로그 파일이 없거나 틀리면 CatalogError."""
    return [dataset_status(record, data_dir) for record in load_catalog(catalog_path(data_dir))]
