"""`chigis check-updates`의 결과를 화면에 적는 문구와 다음에 할 일.

안내하는 명령은 지금 `chigis fetch`로 실제로 되는 것만 적는다. `--force`는 목록과 경계를 다시
받지만 보관한 상세 응답은 그대로 쓰므로, 바뀐 유산의 상세 응답은 사람이 먼저 이름을 바꿔야 한다.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from chigis import region
from chigis.catalog.store import raw_dir
from chigis.ingest.khs_attributes import ATTRIBUTES_ID, DETAIL_DIR
from chigis.ingest.khs_boundary import BOUNDARY_ID
from chigis.ingest.refresh import (
    RECHECK_AFTER,
    CheckOutcome,
    CheckRecord,
    latest_path,
    updates_dir,
)
from chigis.ingest.refresh_compare import BoundaryDiff, ListDiff, NameChange

ZONE_NAMES: Final = {"designated": "지정구역", "protection": "보호구역"}
NOT_CHECKED: Final = (
    "표고·토지피복: 판이 정해진 파일이라 바뀌지 않습니다.",
    "행정경계·하천(OpenStreetMap): 저장소에 둔 사본(data/snapshots/)을 쓰므로 확인하지 않습니다.",
    "주소 찾기 자료(주소·건물 위치·도로): 저장소에 둔 사본을 쓰므로 확인하지 않습니다.",
)
# 화면에 한 종류를 이보다 많이 적지 않는다. 전부는 latest.json에 있다.
MAX_LINES: Final = 50


def _when(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M} UTC"


def _ago(age: timedelta) -> str:
    minutes = int(age.total_seconds() // 60)
    return f"{minutes // 60}시간" if minutes >= 60 else f"{minutes}분"


def _name(name: str | None) -> str:
    return name or "이름 없음"


def _zone(kind: str) -> str:
    return ZONE_NAMES.get(kind, kind)


def _capped(lines: Sequence[str]) -> list[str]:
    if len(lines) <= MAX_LINES:
        return list(lines)
    return [*lines[:MAX_LINES], f"  … 외 {len(lines) - MAX_LINES}건(latest.json에 모두 있습니다)"]


def _renamed_line(change: NameChange) -> str:
    # 종목코드만 바뀌면 앞뒤 글자가 같아지므로 그때는 코드도 적는다.
    codes_differ = change.previous_designation_code != change.current_designation_code

    def side(name: str | None, designation: str | None, code: str | None) -> str:
        kind = designation or "지정 종류 없음"
        return f"'{_name(name)}'({kind}{f', 종목코드 {code}' if codes_differ else ''})"

    before = side(
        change.previous_name, change.previous_designation_name, change.previous_designation_code
    )
    after = side(
        change.current_name, change.current_designation_name, change.current_designation_code
    )
    return (
        f"  이름·지정 종류 바뀜: {change.heritage_code} ({_zone(change.zone_kind)}): "
        f"{before} → {after}"
    )


def _boundary_lines(diff: BoundaryDiff) -> list[str]:
    head = (
        f"지정·보호구역 경계: {diff.previous_count}건 → {diff.current_count}건 "
        f"(새로 생김 {len(diff.added)}, 없어짐 {len(diff.removed)}, "
        f"모양 바뀜 {len(diff.reshaped)}, 이름·지정 종류 바뀜 {len(diff.renamed)})"
    )
    added_or_removed = [
        f"  {label}: {_name(z.name)} ({z.heritage_code}, {_zone(z.zone_kind)}, "
        f"{z.designation_name or '지정 종류 없음'})"
        for label, zones in (("새로 생김", diff.added), ("없어짐", diff.removed))
        for z in zones
    ]
    reshaped = [
        f"  모양 바뀜: {_name(c.name)} ({c.heritage_code}, {_zone(c.zone_kind)}): "
        f"면적 {c.previous_area_m2:,.1f}㎡ → {c.current_area_m2:,.1f}㎡, "
        f"겹치지 않는 면적 {c.difference_area_m2:,.1f}㎡"
        for c in diff.reshaped
    ]
    renamed = [_renamed_line(c) for c in diff.renamed]
    return [head, *_capped(added_or_removed), *_capped(reshaped), *_capped(renamed)]


def _time(value: str | None) -> str:
    return value.replace("T", " ") if value else "없음"


def _list_lines(diff: ListDiff) -> list[str]:
    city = region.current().names.ko
    head = (
        f"국가유산 목록: 쓰는 유산 {diff.used_count}건, {city} 항목 "
        f"{diff.previous_city_count}건 → {diff.current_city_count}건 "
        f"(갱신 시각 바뀜 {len(diff.updated)}, 목록에 없음 {len(diff.missing)}, "
        f"새로 나타남 {len(diff.new_city_items)})"
    )
    updated = [
        f"  갱신 시각 바뀜: {_name(i.name)} ({i.heritage_code}): "
        f"{_time(i.previous_updated_at)} → {_time(i.current_updated_at)}"
        for i in diff.updated
    ]
    missing = [f"  목록에 없음: {_name(i.name)} ({i.heritage_code})" for i in diff.missing]
    new = [
        f"  새로 나타남({city}): {_name(i.name)} ({i.heritage_code})" for i in diff.new_city_items
    ]
    return [head, *_capped(updated), *_capped(missing), *_capped(new)]


def _fetch_command(record: CheckRecord) -> str:
    """다시 받을 데이터셋만 적은 `chigis fetch` 명령."""
    boundary, listing = record.boundary, record.listing
    datasets = [BOUNDARY_ID] if boundary.changed else []
    # 유산이 늘거나 줄거나 이름이 바뀌면 속성 자료도 다시 만들어야 한다.
    if listing.changed or boundary.added or boundary.removed or boundary.renamed:
        datasets.append(ATTRIBUTES_ID)
    return f"uv run chigis fetch --only {' '.join(datasets)} --force"


def _next_steps(record: CheckRecord, data_dir: Path) -> list[str]:
    steps: list[list[str]] = []
    if record.detail_files:
        steps.append(
            [
                "아래 상세 응답 파일의 이름을 바꾸거나 다른 폴더로 옮깁니다(예: 이름 끝에 .old). "
                "그대로 두면 다시 요청하지 않아 예전 내용이 남습니다.",
                f"폴더: {raw_dir(data_dir, ATTRIBUTES_ID) / DETAIL_DIR}",
                *(f"  - {name}" for name in record.detail_files),
            ]
        )
    steps.append([f"자료를 다시 받습니다: {_fetch_command(record)}"])
    # 분석은 경계와 상세 응답의 값만 쓴다. 목록의 갱신 시각이나 새 항목만으로는 달라지지 않는다.
    affects_analysis = record.boundary.changed or bool(record.detail_files)
    if affects_analysis:
        steps.append(
            [
                "분석을 다시 만듭니다: uv run chigis build",
                "분석에 쓰는 내용이 달라지면 분석 ID와 점수가 바뀝니다. 이미 만든 보고서·문서의 "
                "수치와 달라집니다.",
                "분석 ID가 바뀌면 uv run chigis model-card, uv run chigis compare-models로 "
                "문서도 다시 만듭니다.",
            ]
        )
    lines = [
        "다음에 할 일 (이 명령은 저장해 둔 자료와 분석을 바꾸지 않았습니다. backend 폴더에서 "
        "실행합니다)"
    ]
    for number, (first, *rest) in enumerate(steps, start=1):
        lines.append(f"  {number}) {first}")
        lines.extend(f"     {line}" for line in rest)
    if record.listing.new_city_items:
        lines.append(
            "  새로 나타난 항목은 지정·보호구역 경계에 들어오기 전까지 분석에 쓰지 않습니다."
        )
    if not affects_analysis:
        lines.append("  분석에 쓰는 값은 달라지지 않아 chigis build는 하지 않아도 됩니다.")
    return lines


def _cache_notice(outcome: CheckOutcome) -> list[str]:
    if not outcome.cached:
        return []
    hours = int(RECHECK_AFTER.total_seconds() // 3600)
    lines = [
        f"마지막 확인에서 {hours}시간이 지나지 않아 서버에 요청하지 않고 그 결과를 보입니다"
        f"({_ago(outcome.age)} 전). 다시 확인하려면 --again을 주세요."
    ]
    if outcome.baseline_changed:
        lines.append(
            "주의: 그 확인 뒤에 저장해 둔 국가유산 자료가 바뀌었습니다. 아래는 바뀌기 전 자료와 "
            "견준 것이라 다음에 할 일은 적지 않습니다. --again으로 다시 확인하세요."
        )
    return lines


def describe(outcome: CheckOutcome, data_dir: Path) -> list[str]:
    record = outcome.record
    verdict = "바뀐 것이 있습니다." if record.changed else "바뀐 것이 없습니다."
    lines = [
        *_cache_notice(outcome),
        f"국가유산 자료 확인({_when(record.checked_at)}): {verdict}",
        *_boundary_lines(record.boundary),
        *_list_lines(record.listing),
    ]
    if record.warnings:
        lines.append("주의:")
        lines.extend(f"  - {warning}" for warning in record.warnings)
    lines.append("확인하지 않은 자료:")
    lines.extend(f"  - {text}" for text in NOT_CHECKED)
    # 저장한 자료가 그 뒤에 바뀌었으면 지난 안내는 이미 한 일을 다시 시킬 수 있다.
    if record.changed and not outcome.baseline_changed:
        lines.extend(_next_steps(record, data_dir))
    lines.append(f"받은 파일: {updates_dir(data_dir) / record.folder}")
    lines.append(f"자세한 결과: {latest_path(data_dir)}")
    return lines
