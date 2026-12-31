"""국가유산 공개 자료가 받아 둔 것과 달라졌는지 확인한다(`chigis check-updates`).

- 새로 받은 파일은 `data/updates/<UTC 시각>/`에만 둔다. `data/raw`는 읽기만 한다. 새 자료를
  반영하면 분석 ID와 점수가 바뀔 수 있으므로 사람이 결정한다.
- 서버에는 경계 ZIP과 국가유산 목록만 요청한다. 읽기·품질 검사·요청 간격·거부 처리는
  `chigis fetch`와 같은 것을 쓴다.
- 비교를 끝낸 확인만 `data/updates/latest.json`에 남긴다. 거부당하거나 실패한 실행은 지난 결과를
  바꾸지 않는다.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, Literal

import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from chigis import region
from chigis.catalog.manifest import (
    MANIFEST_FILENAME,
    Manifest,
    ManifestError,
    changed_files,
    read_manifest,
)
from chigis.catalog.quality import (
    QualityCheck,
    check_code_format,
    check_count_change,
    check_not_empty,
    check_unique_code,
    has_failure,
    run_boundary_checks,
)
from chigis.catalog.store import raw_dir
from chigis.ingest.context import FetchContext, Reporter
from chigis.ingest.errors import (
    IngestError,
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
)
from chigis.ingest.files import (
    DownloadRecord,
    append_download_log,
    remove_part_files,
    write_bytes_atomic,
)
from chigis.ingest.http import PoliteClient
from chigis.ingest.khs_attributes import (
    ATTRIBUTES_ID,
    LIST_DIR,
    ListPage,
    detail_relative,
    ensure_list,
    list_relative,
    parse_list_page,
)
from chigis.ingest.khs_attributes import OUTPUT_NAME as ATTRIBUTES_OUTPUT
from chigis.ingest.khs_boundary import (
    BOUNDARY_ID,
    SOURCE_NAME,
    ZIP_MAX_BYTES,
    BoundaryBuild,
    read_boundary_zip,
    request_url,
)
from chigis.ingest.refresh_compare import (
    BoundaryDiff,
    ListDiff,
    compare_boundaries,
    compare_lists,
)
from chigis.ingest.xml import child_text, parse_xml

UPDATES_DIRNAME: Final = "updates"
LATEST_NAME: Final = "latest.json"
RECHECK_AFTER: Final = timedelta(hours=20)
# 새 자료의 품질 검사 가운데 결과를 읽을 때 알아야 하는 경고. 면적 속성 차이(area_consistency)는
# 지금 자료에도 늘 있는 경고라 넣지 않는다.
REPORTED_CHECKS: Final = frozenset(
    {"required_fields", "unique_code", "geometry_valid", "bounds", "count_change"}
)
# 이런 경계는 `chigis build`가 받지 않고 멈춘다.
BUILD_STOPPING_CHECKS: Final = frozenset({"unique_code", "geometry_valid"})


class CheckRecord(BaseModel):
    """비교를 끝낸 확인 한 번. `latest.json`의 내용이며 좌표는 담지 않는다."""

    model_config = ConfigDict(extra="forbid")

    format_version: Literal[1] = 1
    checked_at: AwareDatetime
    folder: str
    """`data/updates` 아래 받은 파일을 둔 폴더 이름."""
    requests: int
    baseline: dict[str, str]
    """견준 저장 자료의 파일별 SHA-256. 그 뒤에 바뀌었는지 알아보는 데 쓴다."""
    boundary: BoundaryDiff
    listing: ListDiff
    warnings: list[str]
    detail_files: list[str]
    """반영하려면 먼저 이름을 바꿔야 다시 요청되는 상세 응답 파일."""

    @property
    def changed(self) -> bool:
        return self.boundary.changed or self.listing.changed


@dataclass(frozen=True)
class CheckOutcome:
    record: CheckRecord
    cached: bool = False
    """요청하지 않고 지난 결과를 돌려줬다."""
    age: timedelta = timedelta(0)
    baseline_changed: bool = False
    """지난 확인 뒤에 저장한 자료가 바뀌었다."""


def updates_dir(data_dir: Path) -> Path:
    return data_dir / UPDATES_DIRNAME


def latest_path(data_dir: Path) -> Path:
    return updates_dir(data_dir) / LATEST_NAME


def check_updates(
    data_dir: Path,
    client: PoliteClient,
    reporter: Reporter,
    tool_version: str,
    *,
    again: bool = False,
) -> CheckOutcome:
    """받아 둔 자료가 없으면 PrerequisiteError(요청 없음). 20시간 안이면 지난 결과를 돌려준다."""
    try:
        region.current()  # 도시 이름이 틀리면 폴더를 만들거나 요청하기 전에 멈춘다.
    except region.RegionError as exc:
        raise IngestError(str(exc)) from exc
    baseline = _read_baseline(data_dir)
    now = client.now()
    if not again and (last := _recent_record(latest_path(data_dir), now, reporter)) is not None:
        return CheckOutcome(
            last,
            cached=True,
            age=now - last.checked_at,
            baseline_changed=last.baseline != baseline.hashes,
        )
    updates = updates_dir(data_dir)
    if updates.is_dir():
        remove_part_files(updates)
    folder = _new_folder(updates, now)
    ctx = FetchContext(data_dir=folder, client=client, reporter=reporter, tool_version=tool_version)
    record = _download_and_compare(data_dir, ctx, baseline, now)
    write_bytes_atomic(
        latest_path(data_dir), (record.model_dump_json(indent=2) + "\n").encode("utf-8")
    )
    return CheckOutcome(record)


# --- 저장해 둔 자료 ------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Baseline:
    boundary: BoundaryBuild
    zone_counts: dict[str, int]
    pages: list[ListPage]
    used: dict[str, str | None]
    """분석에 쓰는 유산의 코드 → 이름(attributes.json)."""
    hashes: dict[str, str]


def _stored_manifest(data_dir: Path, dataset_id: str) -> tuple[Path, Manifest]:
    """받아 둔 자료의 폴더와 수집 기록. `chigis fetch`가 '이미 받음'으로 보는 상태여야 한다."""
    folder = raw_dir(data_dir, dataset_id)
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as exc:
        raise PrerequisiteError(f"{dataset_id}의 수집 기록을 읽을 수 없습니다: {exc}") from exc
    if manifest is None:
        raise PrerequisiteError(f"{dataset_id}를 받은 기록이 없습니다.")
    if changed := changed_files(manifest, folder):
        raise PrerequisiteError(
            f"{dataset_id}의 파일이 수집 기록과 다릅니다: {', '.join(changed[:3])}"
        )
    return folder, manifest


def _read_baseline(data_dir: Path) -> _Baseline:
    boundary_folder, boundary_manifest = _stored_manifest(data_dir, BOUNDARY_ID)
    attribute_folder, attribute_manifest = _stored_manifest(data_dir, ATTRIBUTES_ID)
    lists = sorted(
        entry.path for entry in attribute_manifest.files if entry.path.startswith(f"{LIST_DIR}/")
    )
    compared = (
        (BOUNDARY_ID, boundary_manifest, {SOURCE_NAME}),
        (ATTRIBUTES_ID, attribute_manifest, {ATTRIBUTES_OUTPUT, *lists}),
    )
    hashes = {
        f"{dataset_id}/{entry.path}": entry.sha256
        for dataset_id, manifest, names in compared
        for entry in manifest.files
        if entry.path in names
    }
    try:
        boundary = read_boundary_zip(boundary_folder / SOURCE_NAME)
        pages = [parse_list_page((attribute_folder / path).read_bytes()) for path in lists]
        text = (attribute_folder / ATTRIBUTES_OUTPUT).read_text(encoding="utf-8")
        used = {code: record.get("name") for code, record in json.loads(text).items()}
    except (InvalidDownloadError, OSError, ValueError, AttributeError) as exc:
        raise PrerequisiteError(f"받아 둔 자료를 읽을 수 없습니다: {exc}") from exc
    return _Baseline(boundary, dict(boundary_manifest.counts), pages, used, hashes)


# --- 지난 결과 -----------------------------------------------------------------------------------


def _recent_record(path: Path, now: datetime, reporter: Reporter) -> CheckRecord | None:
    """20시간이 지나지 않은 지난 확인. 없거나 읽을 수 없거나 시각이 미래면 None."""
    try:
        text = path.read_text(encoding="utf-8")
        record = CheckRecord.model_validate_json(text)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError, ValidationError) as exc:
        reporter.warn(
            f"지난 확인 결과({LATEST_NAME})를 읽을 수 없어 새로 확인합니다({type(exc).__name__})."
        )
        return None
    return record if timedelta(0) <= now - record.checked_at < RECHECK_AFTER else None


# --- 새로 받아 견주기 ----------------------------------------------------------------------------


def _new_folder(updates: Path, now: datetime) -> Path:
    """받을 폴더. Windows 드라이브에도 만들 수 있게 이름에 `:`을 쓰지 않는다. 같은 이름의 폴더는
    다시 쓰지 않는다(남아 있는 목록 쪽 파일을 새로 받은 것으로 알게 된다)."""
    stamp = now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    updates.mkdir(parents=True, exist_ok=True)
    number = 1
    while True:
        folder = updates / (stamp if number == 1 else f"{stamp}-{number}")
        try:
            folder.mkdir()
        except FileExistsError:
            number += 1
            continue
        return folder


def _download_boundary(
    ctx: FetchContext, previous_counts: dict[str, int]
) -> tuple[BoundaryBuild, list[QualityCheck]]:
    """경계 ZIP을 받아 검사한다. 믿을 수 없으면 받은 파일을 남기지 않는다."""
    folder = ctx.data_dir
    ctx.reporter.info("지정구역·보호구역 경계 ZIP을 요청합니다(gis-heritage.go.kr).")
    url = request_url()
    with ctx.client.download(url, folder / SOURCE_NAME, max_bytes=ZIP_MAX_BYTES) as pending:
        boundary = read_boundary_zip(pending.part)
        checks = run_boundary_checks(boundary.frame, boundary.layer_crs, previous_counts)
        if has_failure(checks):
            raise QualityFailedError(BOUNDARY_ID, checks)
        result = pending.result
        pending.commit()
    append_download_log(
        folder,
        DownloadRecord(
            path=SOURCE_NAME,
            url=result.url,
            retrieved_at=result.retrieved_at,
            sha256=result.sha256,
            size_bytes=result.size_bytes,
        ),
    )
    return boundary, checks


def _download_list(
    ctx: FetchContext, previous_city_count: int
) -> tuple[list[ListPage], list[QualityCheck]]:
    """목록을 받아 검사한다. 쪽을 나눠 받기와 끝까지 받았는지 확인은 `chigis fetch`와 같다."""
    pages = ensure_list(ctx, ctx.data_dir)
    name = region.current().names.ko
    city = [item.code for page in pages for item in page.items if item.city == name]
    checks = [
        check_not_empty(len(city)),
        check_code_format(city),
        check_unique_code(pd.DataFrame({"heritage_code": city}), code="heritage_code", group=None),
        check_count_change({"city_items": len(set(city))}, {"city_items": previous_city_count}),
    ]
    if has_failure(checks):
        raise QualityFailedError(ATTRIBUTES_ID, checks)
    return pages, checks


def _list_names(folder: Path, page_count: int) -> dict[str, str | None]:
    """목록 항목의 유산 이름. 목록 읽기 함수는 이름을 돌려주지 않아 같은 XML에서 이름만 더
    읽는다."""
    names: dict[str, str | None] = {}
    for number in range(1, page_count + 1):
        root = parse_xml((folder / list_relative(number)).read_bytes(), label="목록 응답")
        for element in root.findall("item"):
            parts = [child_text(element, tag) for tag in ("ccbaKdcd", "ccbaAsno", "ccbaCtcd")]
            code = "".join(part for part in parts if part is not None)
            names[code] = child_text(element, "ccbaMnm1")
    return names


def _warnings(
    boundary_checks: Sequence[QualityCheck],
    list_checks: Sequence[QualityCheck],
    pages: Sequence[ListPage],
) -> list[str]:
    lines: list[str] = []
    for dataset_id, checks in ((BOUNDARY_ID, boundary_checks), (ATTRIBUTES_ID, list_checks)):
        for check in checks:
            if check.status == "warn" and check.check_id in REPORTED_CHECKS:
                stops = dataset_id == BOUNDARY_ID and check.check_id in BUILD_STOPPING_CHECKS
                note = " `chigis build`는 이런 경계에서 멈춥니다." if stops else ""
                lines.append(f"{dataset_id} {check.check_id}: {check.message}{note}")
    if skipped := sum(page.skipped_items for page in pages):
        lines.append(f"목록에서 유산 코드를 읽을 수 없는 항목 {skipped}건은 견주지 않았습니다.")
    if invalid := sum(page.invalid_dates for page in pages):
        lines.append(f"목록에서 갱신 시각의 형식이 예상과 다른 항목이 {invalid}건 있습니다.")
    return lines


def _detail_files(
    data_dir: Path, boundary: BoundaryDiff, listing: ListDiff, before: set[str], after: set[str]
) -> list[str]:
    """반영할 때 다시 받아야 하는데 파일이 남아 있어 그대로 두면 요청되지 않는 상세 응답.

    갱신 시각이나 이름이 바뀐 유산과, 경계에 새로 생겼지만 예전에 받아 둔 파일이 있는 유산이다.
    `before`와 `after`는 앞뒤 경계의 유산 코드다.
    """
    changed = {item.heritage_code for item in listing.updated}
    changed |= {item.heritage_code for item in boundary.renamed}
    added = {zone.heritage_code for zone in boundary.added} - before
    folder = raw_dir(data_dir, ATTRIBUTES_ID)
    return [
        f"{code}.xml"
        for code in sorted((changed | added) & after)
        if (folder / detail_relative(code)).is_file()
    ]


def _codes(boundary: BoundaryBuild) -> set[str]:
    return {str(code) for code in boundary.frame["heritage_code"]}


def _download_and_compare(
    data_dir: Path, ctx: FetchContext, baseline: _Baseline, now: datetime
) -> CheckRecord:
    requests_before = ctx.client.request_count
    name = region.current().names.ko
    previous_city = {
        item.code for page in baseline.pages for item in page.items if item.city == name
    }
    boundary, boundary_checks = _download_boundary(ctx, baseline.zone_counts)
    pages, list_checks = _download_list(ctx, len(previous_city))
    boundary_diff = compare_boundaries(baseline.boundary.frame, boundary.frame)
    list_diff = compare_lists(
        baseline.used, baseline.pages, pages, _list_names(ctx.data_dir, len(pages))
    )
    return CheckRecord(
        checked_at=now,
        folder=ctx.data_dir.name,
        requests=ctx.client.request_count - requests_before,
        baseline=baseline.hashes,
        boundary=boundary_diff,
        listing=list_diff,
        warnings=_warnings(boundary_checks, list_checks, pages),
        detail_files=_detail_files(
            data_dir, boundary_diff, list_diff, _codes(baseline.boundary), _codes(boundary)
        ),
    )
