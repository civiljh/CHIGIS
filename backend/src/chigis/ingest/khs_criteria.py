"""국가유산 주변 현상변경 허용기준 구역(`khs_alteration_criteria`).

국가유산청 지리정보 사이트의 시·군·구 다운로드에서 `tab=2`의 ZIP(셰이프파일 한 벌, CP949, `.cpg`
없음)을 받아 `criteria.gpkg`(층 `zones`)와 `criteria_groups.json`으로 만든다. 원본은 유산마다 같은
구역을 되풀이하므로 (묶음, 구역 이름)으로 하나만 남긴다. 좌표는 바꾸지 않는다. 유산은
`khs_heritage_attributes`가 받아 둔 목록의 이름과 종목으로 유산 코드와 잇는다(다시 요청하지
않는다). 분석에는 쓰지 않는다.
"""

import hashlib
import json
import re
import tempfile
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

import geopandas as gpd
import pandas as pd

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import (
    QualityCheck,
    check_count_change,
    check_crs,
    check_not_empty,
    has_failure,
)
from chigis.catalog.quality_criteria import (
    ZONE_NAME_RE,
    GroupHeritage,
    ZoneGroup,
    ZoneRow,
    check_boundary_coverage,
    check_columns,
    check_group_consistency,
    check_heritage_codes,
    check_single_layer,
    check_zone_names,
    check_zone_shapes,
    unknown_zone_names,
)
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import InvalidDownloadError, PrerequisiteError, QualityFailedError
from chigis.ingest.files import (
    DownloadRecord,
    ZipLimits,
    append_download_log,
    describe_output_file,
    describe_source_file,
    extract_zip,
    load_download_log,
    part_gpkg_path,
    remove_part_files,
    write_bytes_atomic,
    write_manifest,
)
from chigis.ingest.http import PendingDownload
from chigis.ingest.khs_attributes import ListItem, codes_digest, read_boundary_codes
from chigis.ingest.khs_boundary import (
    BOUNDARY_ID,
    SHAPEFILE_SUFFIXES,
    ZIP_ENCODING,
    check_encoding_hint,
    crs_label,
    request_url,
    to_multipolygon,
)
from chigis.ingest.khs_boundary import OUTPUT_NAME as BOUNDARY_OUTPUT
from chigis.ingest.khs_descriptions import city_items

CRITERIA_ID: Final = "khs_alteration_criteria"
SOURCE_NAME: Final = "source.zip"
OUTPUT_NAME: Final = "criteria.gpkg"
OUTPUT_LAYER: Final = "zones"
GROUPS_NAME: Final = "criteria_groups.json"
SCHEMA_VERSION: Final = 1
# 사이트의 자료 종류 2가 현상변경 허용기준이다(`khs_boundary.request_url`).
TAB: Final = "2"
# 줄이기와 잇기의 규칙이 바뀌면 올린다. 받아 둔 ZIP으로 결과를 다시 만든다(요청하지 않음).
RULES: Final = "1"
ZIP_MAX_BYTES: Final = 100 * 1024 * 1024
# 2026-12-31의 셰이프파일은 약 37MB다. 경계 ZIP의 기본 한도(50MB)로는 여유가 적다.
ZIP_LIMITS: Final = ZipLimits(max_member_bytes=200 * 1024 * 1024, max_total_bytes=500 * 1024 * 1024)
SOURCE_COLUMNS: Final = {
    "유산코드": "group_code",
    "국가유산명": "name",
    "지정종목": "designation_name",
    "소재지": "address",
    "구역명": "zone_name",
}
_MIDDLE_DOTS: Final = re.compile(r"[‧·.]")


def criteria_url() -> str:
    return request_url(TAB)


def match_key(name: str, designation_name: str) -> tuple[str, str]:
    """이름과 종목을 견줄 때만 공백을 없애고 가운뎃점류(`‧`, `·`, `.`)를 하나로 본다."""

    def flat(text: str) -> str:
        return _MIDDLE_DOTS.sub("·", "".join(text.split()))

    return flat(name), flat(designation_name)


def zone_order(zone_name: str) -> tuple[int, int]:
    """1구역, 2구역, 2-1구역, …, 3구역의 순. 모양은 `check_zone_names`가 먼저 확인한다."""
    found = ZONE_NAME_RE.fullmatch(zone_name)
    if found is None:
        raise ValueError(f"구역 이름의 모양이 아닙니다: {zone_name}")
    return int(found["first"]), int(found["sub"] or 0)


def zone_id(group_code: str, zone_name: str) -> str:
    return f"{group_code}-{zone_name.removesuffix('구역')}"


# --- 원본 --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CriteriaSource:
    layers: list[str]
    crs: str | None
    missing_columns: list[str]
    rows: list[ZoneRow]
    geometry_types: dict[str, int]


def _text(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    return str(value).strip() or None


def _rows(frame: gpd.GeoDataFrame) -> tuple[list[ZoneRow], list[str]]:
    renamed = frame.rename(columns=SOURCE_COLUMNS)
    missing = [column for column in SOURCE_COLUMNS.values() if column not in renamed.columns]
    empty: list[Any] = [None] * len(renamed)
    values = {
        column: empty if column in missing else [_text(value) for value in renamed[column]]
        for column in SOURCE_COLUMNS.values()
    }
    rows = [
        ZoneRow(**{column: values[column][index] for column in values}, geometry=geometry)
        for index, geometry in enumerate(renamed.geometry)
    ]
    return rows, missing


def read_criteria_zip(zip_path: Path) -> CriteriaSource:
    """ZIP을 안전하게 풀어 셰이프파일 한 벌을 읽는다. 층이 하나가 아니면 층 이름만 돌려준다."""
    with tempfile.TemporaryDirectory(prefix="chigis-criteria-") as scratch:
        extracted = extract_zip(
            zip_path,
            Path(scratch),
            suffixes=SHAPEFILE_SUFFIXES,
            encoding=ZIP_ENCODING,
            limits=ZIP_LIMITS,
        )
        files = {unicodedata.normalize("NFC", name): path for name, path in extracted.items()}
        layers = sorted(name.removesuffix(".shp") for name in files if name.endswith(".shp"))
        if len(layers) != 1:
            return CriteriaSource(layers, None, [], [], {})
        for suffix in (".shx", ".dbf"):
            if layers[0] + suffix not in files:
                raise InvalidDownloadError(f"허용기준 레이어에 {suffix} 파일이 없습니다.")
        check_encoding_hint(files)
        try:
            frame = gpd.read_file(files[layers[0] + ".shp"], encoding=ZIP_ENCODING)
        except (OSError, RuntimeError, ValueError) as exc:
            raise InvalidDownloadError("허용기준 레이어를 읽을 수 없습니다.") from exc
    rows, missing = _rows(frame)
    types = {str(kind): int(count) for kind, count in frame.geom_type.value_counts().items()}
    return CriteriaSource(layers, crs_label(frame.crs), missing, rows, types)


# --- 만들기 ------------------------------------------------------------------------------------


def build_zones(rows: Sequence[ZoneRow], crs: str) -> gpd.GeoDataFrame:
    """(묶음, 구역 이름)마다 첫 도형 하나(모두 같음을 먼저 확인한다). 묶음 번호, 구역 순."""
    shapes: dict[tuple[str, str], Any] = {}
    for row in rows:
        shapes.setdefault((str(row.group_code), str(row.zone_name)), row.geometry)
    keys = sorted(shapes, key=lambda key: (key[0], zone_order(key[1])))
    return gpd.GeoDataFrame(
        {
            "zone_id": [zone_id(group, name) for group, name in keys],
            "group_code": [group for group, _ in keys],
            "zone_name": [name for _, name in keys],
            "zone_class": [zone_order(name)[0] for _, name in keys],
        },
        geometry=[to_multipolygon(shapes[key]) for key in keys],
        crs=crs,
    )


def heritage_index(items: Sequence[ListItem]) -> dict[tuple[str, str], set[str]]:
    index: dict[tuple[str, str], set[str]] = {}
    for item in items:
        if item.name is not None and item.designation_name is not None:
            index.setdefault(match_key(item.name, item.designation_name), set()).add(item.code)
    return index


def _heritage(
    name: str | None,
    designation_name: str | None,
    address: str | None,
    index: dict[tuple[str, str], set[str]],
) -> GroupHeritage:
    codes: set[str] = set()
    if name is not None and designation_name is not None:
        codes = index.get(match_key(name, designation_name), set())
    return GroupHeritage(
        name=name,
        designation_name=designation_name,
        address=address,
        heritage_code=next(iter(codes)) if len(codes) == 1 else None,
    )


def build_groups(
    rows: Sequence[ZoneRow], index: dict[tuple[str, str], set[str]]
) -> list[ZoneGroup]:
    by_group: dict[str, list[ZoneRow]] = {}
    for row in rows:
        by_group.setdefault(str(row.group_code), []).append(row)
    groups: list[ZoneGroup] = []
    for code, part in sorted(by_group.items()):
        names = sorted({str(row.zone_name) for row in part}, key=zone_order)
        heritages = sorted(
            {(row.name, row.designation_name, row.address) for row in part},
            key=lambda heritage: tuple(value or "" for value in heritage),
        )
        groups.append(
            ZoneGroup(
                group_code=code,
                zone_ids=[zone_id(code, name) for name in names],
                heritages=[_heritage(*heritage, index) for heritage in heritages],
            )
        )
    return groups


def _groups_document(groups: list[ZoneGroup]) -> bytes:
    document = {"schema_version": SCHEMA_VERSION, "groups": groups}
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _write_gpkg(frame: gpd.GeoDataFrame, path: Path) -> None:
    part = part_gpkg_path(path)
    try:
        frame.to_file(part, driver="GPKG", layer=OUTPUT_LAYER)
        part.replace(path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def _stop_on_failure(checks: list[QualityCheck]) -> None:
    if has_failure(checks):
        raise QualityFailedError(CRITERIA_ID, checks)


def _notes() -> list[str]:
    profile = region.current()
    code, city = profile.khs.region_code, profile.names.ko
    return [
        f"지역 코드 {code}({city})의 시·군·구 다운로드에서 현상변경 허용기준(tab={TAB})을 받았다. "
        "원본은 유산마다 같은 구역을 되풀이하므로 (묶음 번호, 구역 이름)으로 하나만 남겼다.",
        "ZIP 안의 파일 이름과 속성은 CP949다. 좌표는 변환하지 않았고(EPSG:5179 그대로), "
        "MultiPolygon으로 통일했다. 기하는 고치지 않았다.",
        "유산 코드는 khs_heritage_attributes의 목록에서 이름과 종목이 같은(공백과 가운뎃점류의 "
        "차이는 무시) 유산이 하나일 때만 적었다.",
        "제공 기관이 고시일과 자료 기준일을 표기하지 않아 valid_time은 알 수 없다.",
    ]


def _prerequisites(ctx: FetchContext) -> tuple[list[ListItem], list[str]]:
    """속성 자료가 받아 둔 도시 목록과 경계의 유산 코드."""
    if not (ctx.raw_dir(BOUNDARY_ID) / BOUNDARY_OUTPUT).is_file():
        raise PrerequisiteError(
            "경계 자료가 없어 허용기준 구역을 만들 수 없습니다. "
            f"먼저 `chigis fetch --only {BOUNDARY_ID}`를 실행하세요."
        )
    return city_items(ctx), read_boundary_codes(ctx)


def _finish(
    ctx: FetchContext,
    folder: Path,
    items: Sequence[ListItem],
    boundary_codes: Sequence[str],
    inputs: dict[str, str],
    previous: Manifest | None,
    pending: PendingDownload | None,
) -> DatasetOutcome:
    source = read_criteria_zip(pending.part if pending is not None else folder / SOURCE_NAME)
    checks = [check_single_layer(source.layers)]
    _stop_on_failure(checks)
    checks.append(check_columns(source.missing_columns, source.rows))
    _stop_on_failure(checks)
    checks.append(check_crs({OUTPUT_LAYER: source.crs}))
    checks.append(check_not_empty(len(source.rows)))
    _stop_on_failure(checks)
    checks.append(check_group_consistency(source.rows))
    checks.append(check_zone_names(source.rows))
    if unknown := unknown_zone_names(source.rows):
        ctx.reporter.warn(f"정해진 모양이 아닌 구역 이름: {', '.join(unknown)}")
    _stop_on_failure(checks)

    zones = build_zones(source.rows, "EPSG:5179")
    groups = build_groups(source.rows, heritage_index(items))
    matched = {
        heritage["heritage_code"]
        for group in groups
        for heritage in group["heritages"]
        if heritage["heritage_code"] is not None
    }
    without = sorted(set(boundary_codes) - matched)
    counts = {"zones": len(zones), "groups": len(groups)}
    checks.extend(check_zone_shapes(zones))
    checks.append(check_heritage_codes(groups))
    checks.append(check_boundary_coverage(without))
    checks.append(check_count_change(counts, previous.counts if previous is not None else None))
    _stop_on_failure(checks)

    if pending is not None:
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
        ctx.stats.saved_files += 1
    _write_gpkg(zones, folder / OUTPUT_NAME)
    write_bytes_atomic(folder / GROUPS_NAME, _groups_document(groups))
    log = load_download_log(folder)
    files = [
        describe_source_file(folder, SOURCE_NAME, url=criteria_url(), log=log),
        describe_output_file(folder, OUTPUT_NAME),
        describe_output_file(folder, GROUPS_NAME),
    ]
    retrieved = [entry.retrieved_at for entry in files if entry.retrieved_at is not None]
    names = {item.code: item.name for item in items}
    manifest = Manifest(
        manifest_version=1,
        dataset_id=CRITERIA_ID,
        retrieved_at=max(retrieved),
        record_count=len(zones),
        counts=counts,
        files=files,
        inputs=inputs,
        quality=checks,
        notes=_notes(),
        details={
            "region_code": region.current().khs.region_code,
            "layer": source.layers[0],
            "source_rows": len(source.rows),
            "source_geometry_types": dict(source.geometry_types),
            "heritage_entries": sum(len(group["heritages"]) for group in groups),
            "matched_heritage_codes": len(matched),
            "unmatched_heritages": [
                f"{group['group_code']}: {heritage['name']} ({heritage['designation_name']})"
                for group in groups
                for heritage in group["heritages"]
                if heritage["heritage_code"] is None
            ],
            "boundary_heritages_without_criteria": [
                {"code": code, "name": names.get(code)} for code in without
            ],
        },
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    state: Literal["fetched", "rebuilt"] = "fetched" if pending is not None else "rebuilt"
    return make_outcome(CRITERIA_ID, state, len(zones), checks)


def fetch_criteria(ctx: FetchContext) -> DatasetOutcome:
    folder = ctx.raw_dir(CRITERIA_ID)
    items, boundary_codes = _prerequisites(ctx)
    heritage_names = sorted({f"{i.code}|{i.name}|{i.designation_name}" for i in items})
    inputs = {
        "boundary_codes": codes_digest(boundary_codes),
        "heritage_names": hashlib.sha256("\n".join(heritage_names).encode("utf-8")).hexdigest(),
        "rules": RULES,
    }
    previous = ctx.previous_manifest(CRITERIA_ID)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == inputs
        and not changed_files(previous, folder)
    ):
        day = previous.retrieved_at.date().isoformat()
        ctx.reporter.info(f"이미 받은 자료입니다({day} 수집). 다시 요청하지 않습니다.")
        return make_outcome(CRITERIA_ID, "skipped", previous.record_count, previous.quality)
    folder.mkdir(parents=True, exist_ok=True)
    for leftover in remove_part_files(folder):
        ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    source = folder / SOURCE_NAME
    if not ctx.force and source.is_file():
        ctx.reporter.info("저장된 원본 ZIP으로 결과를 다시 만듭니다(서버에 요청하지 않음).")
        return _finish(ctx, folder, items, boundary_codes, inputs, previous, None)
    ctx.reporter.info("현상변경 허용기준 구역 ZIP을 요청합니다(gis-heritage.go.kr).")
    with ctx.client.download(criteria_url(), source, max_bytes=ZIP_MAX_BYTES) as pending:
        ctx.reporter.info(f"받았습니다({pending.result.size_bytes / 1024 / 1024:.1f}MB).")
        return _finish(ctx, folder, items, boundary_codes, inputs, previous, pending)
