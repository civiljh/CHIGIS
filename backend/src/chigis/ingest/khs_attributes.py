"""국가유산 목록·상세 속성(`khs_heritage_attributes`).

경계(`khs_designated_boundary`)에 있는 유산 코드마다 상세 응답을 한 건씩 받아 유형·시대를 읽는다.
받은 응답은 `detail/<유산코드>.xml`로 보관하고, 있으면 다시 요청하지 않는다.
API의 경도·위도는 저장하지만 분석에는 쓰지 않는다(docs/DECISIONS/0003-data-sourcing.md).
"""

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Final
from urllib.parse import urlencode
from xml.etree.ElementTree import Element

import pyogrio
from pydantic import JsonValue

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, ManifestFile, changed_files
from chigis.catalog.quality import QualityCheck, has_failure, run_attribute_checks, skipped
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import InvalidDownloadError, PrerequisiteError, QualityFailedError
from chigis.ingest.files import (
    DownloadRecord,
    append_download_log,
    describe_output_file,
    describe_source_file,
    load_download_log,
    remove_part_files,
    write_bytes_atomic,
    write_manifest,
)
from chigis.ingest.khs_boundary import BOUNDARY_ID, OUTPUT_LAYER
from chigis.ingest.khs_boundary import OUTPUT_NAME as BOUNDARY_OUTPUT
from chigis.ingest.xml import child_text, parse_xml

ATTRIBUTES_ID: Final = "khs_heritage_attributes"
OUTPUT_NAME: Final = "attributes.json"
LIST_DIR: Final = "list"
DETAIL_DIR: Final = "detail"

LIST_ENDPOINT: Final = "https://www.khs.go.kr/cha/SearchKindOpenapiList.do"
DETAIL_ENDPOINT: Final = "https://www.khs.go.kr/cha/SearchKindOpenapiDt.do"
PAGE_UNIT: Final = 2500
MAX_LIST_PAGES: Final = 20
LIST_MAX_BYTES: Final = 30 * 1024 * 1024
DETAIL_MAX_BYTES: Final = 2 * 1024 * 1024
BOUNDARY_CODES_INPUT: Final = f"{BOUNDARY_ID}.heritage_codes"
PROGRESS_EVERY: Final = 10

_CODE_RE: Final = re.compile(r"([0-9]{2})([0-9]{13})([0-9]{2})")
_DATE_RE: Final = re.compile(r"[0-9]{8}")


def split_code(code: str) -> tuple[str, str, str]:
    """유산 코드 = 종목(2) + 관리번호(13) + 시도(2)."""
    match = _CODE_RE.fullmatch(code)
    if match is None:
        raise ValueError(f"17자리 숫자가 아닌 유산 코드입니다: {code!r}")
    return match.group(1), match.group(2), match.group(3)


def list_url(page: int) -> str:
    province = region.current().khs.province_code
    query = urlencode(
        {"pageUnit": PAGE_UNIT, "pageIndex": page, "ccbaCtcd": province, "ccbaCncl": "N"}
    )
    return f"{LIST_ENDPOINT}?{query}"


def detail_url(code: str) -> str:
    kind, number, province = split_code(code)
    query = urlencode({"ccbaKdcd": kind, "ccbaAsno": number, "ccbaCtcd": province})
    return f"{DETAIL_ENDPOINT}?{query}"


def list_relative(page: int) -> str:
    return f"{LIST_DIR}/page-{page:03d}.xml"


def detail_relative(code: str) -> str:
    return f"{DETAIL_DIR}/{code}.xml"


# --- 목록 --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ListItem:
    code: str
    city: str | None
    registered_at: str | None
    """목록 API의 regDt를 ISO 8601(시간대 없음)로 바꾼 값."""
    name: str | None = None
    designation_name: str | None = None
    """이름과 종목. 허용기준 구역의 유산을 코드와 이을 때 쓴다(`khs_criteria`)."""


@dataclass(frozen=True)
class ListPage:
    total: int
    raw_count: int
    items: tuple[ListItem, ...]
    skipped_items: int
    invalid_dates: int


def _iso_datetime(text: str | None) -> str | None:
    if text is None:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").isoformat()
    except ValueError:
        return None


def parse_list_page(data: bytes) -> ListPage:
    root = parse_xml(data, label="목록 응답")
    if root.tag != "result":
        raise InvalidDownloadError("목록 응답의 최상위 요소가 <result>가 아닙니다.")
    total_text = child_text(root, "totalCnt")
    if total_text is None or not total_text.isdigit():
        raise InvalidDownloadError("목록 응답에 totalCnt가 없습니다.")
    items: list[ListItem] = []
    skipped = 0
    invalid_dates = 0
    elements = root.findall("item")
    for element in elements:
        parts = [child_text(element, tag) for tag in ("ccbaKdcd", "ccbaAsno", "ccbaCtcd")]
        if any(part is None for part in parts):
            skipped += 1
            continue
        registered = child_text(element, "regDt")
        converted = _iso_datetime(registered)
        if registered is not None and converted is None:
            invalid_dates += 1
        items.append(
            ListItem(
                code="".join(part for part in parts if part is not None),
                city=child_text(element, "ccsiName"),
                registered_at=converted,
                name=child_text(element, "ccbaMnm1"),
                designation_name=child_text(element, "ccmaName"),
            )
        )
    return ListPage(
        total=int(total_text),
        raw_count=len(elements),
        items=tuple(items),
        skipped_items=skipped,
        invalid_dates=invalid_dates,
    )


# --- 상세 --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DetailRecord:
    name: str | None
    designation_name: str | None
    category_major: str | None
    category_mid: str | None
    category_minor: str | None
    category_detail: str | None
    era: str | None
    address: str | None
    designated_on: str | None
    designated_on_invalid: bool
    api_lon: float | None
    api_lat: float | None
    coordinates_missing: bool
    """API가 좌표 없음을 0으로 표기한 경우(null로 저장한다)."""


def _coordinate(text: str | None) -> float | None:
    if text is None:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _designated_on(text: str | None) -> tuple[str | None, bool]:
    if text is None:
        return None, False
    if _DATE_RE.fullmatch(text):
        try:
            return datetime.strptime(text, "%Y%m%d").date().isoformat(), False
        except ValueError:
            pass
    return None, True


def detail_elements(data: bytes, code: str) -> tuple[Element, Element | None]:
    """상세 응답의 최상위 요소와 항목. 항목이 없는 정상 응답이면 항목은 None이고, 다른 유산의
    응답이면 거부한다."""
    root = parse_xml(data, label=f"상세 응답({code})")
    if root.tag != "result":
        raise InvalidDownloadError(f"상세 응답({code})의 최상위 요소가 <result>가 아닙니다.")
    expected = split_code(code)
    reported = tuple(child_text(root, tag) for tag in ("ccbaKdcd", "ccbaAsno", "ccbaCtcd"))
    item = root.find("item")
    if item is None:
        if any(part is not None for part in reported) and reported != expected:
            raise InvalidDownloadError(f"상세 응답의 유산 코드가 요청({code})과 다릅니다.")
        return root, None
    if reported != expected:
        raise InvalidDownloadError(f"상세 응답의 유산 코드가 요청({code})과 다릅니다.")
    return root, item


def parse_detail(data: bytes, code: str) -> DetailRecord | None:
    """상세 응답을 읽는다. 항목이 없는 정상 응답이면 None. 다른 유산의 응답이면 거부한다."""
    root, item = detail_elements(data, code)
    return None if item is None else _record_from_item(root, item)


def _record_from_item(root: Element, item: Element) -> DetailRecord:
    longitude = _coordinate(child_text(root, "longitude"))
    latitude = _coordinate(child_text(root, "latitude"))
    missing = longitude is None or latitude is None or longitude == 0 or latitude == 0
    designated_on, invalid = _designated_on(child_text(item, "ccbaAsdt"))
    return DetailRecord(
        name=child_text(item, "ccbaMnm1"),
        designation_name=child_text(item, "ccmaName"),
        category_major=child_text(item, "gcodeName"),
        category_mid=child_text(item, "bcodeName"),
        category_minor=child_text(item, "mcodeName"),
        category_detail=child_text(item, "scodeName"),
        era=child_text(item, "ccceName"),
        address=child_text(item, "ccbaLcad"),
        designated_on=designated_on,
        designated_on_invalid=invalid,
        api_lon=None if missing else longitude,
        api_lat=None if missing else latitude,
        coordinates_missing=missing and (longitude == 0 or latitude == 0),
    )


def attribute_record(detail: DetailRecord, source_updated_at: str | None) -> dict[str, object]:
    museum = region.current().khs.museum_name
    return {
        "name": detail.name,
        "designation_name": detail.designation_name,
        "category_major": detail.category_major,
        "category_mid": detail.category_mid,
        "category_minor": detail.category_minor,
        "category_detail": detail.category_detail,
        "era": detail.era,
        "address": detail.address,
        "designated_on": detail.designated_on,
        "relocated": museum is not None and detail.address is not None and museum in detail.address,
        "source_updated_at": source_updated_at,
        "api_lon": detail.api_lon,
        "api_lat": detail.api_lat,
    }


# --- 받기 --------------------------------------------------------------------------------------


def _absolute(folder: Path, relative: str) -> Path:
    return folder.joinpath(*PurePosixPath(relative).parts)


def download_and_store[T](
    ctx: FetchContext,
    folder: Path,
    relative: str,
    url: str,
    *,
    max_bytes: int,
    parse: Callable[[bytes], T],
) -> T:
    """받아서 검증한 뒤에만 최종 이름으로 저장하고 요청 기록을 남긴다. 실패하면 저장하지 않는다."""
    final = _absolute(folder, relative)
    with ctx.client.download(url, final, max_bytes=max_bytes) as pending:
        parsed = parse(pending.part.read_bytes())
        result = pending.result
        pending.commit()
    append_download_log(
        folder,
        DownloadRecord(
            path=relative,
            url=url,
            retrieved_at=result.retrieved_at,
            sha256=result.sha256,
            size_bytes=result.size_bytes,
        ),
    )
    ctx.stats.saved_files += 1
    return parsed


def quarantine(path: Path) -> None:
    """읽을 수 없는 보관 파일을 `.invalid`로 옮겨 두고 다시 받게 한다(내용은 지우지 않는다)."""
    path.replace(path.with_name(path.name + ".invalid"))


def read_stored[T](path: Path, max_bytes: int, parse: Callable[[bytes], T]) -> T | None:
    """보관된 파일을 읽는다. 없으면 None. 크기·형식이 틀리면 InvalidDownloadError."""
    if not path.is_file():
        return None
    if path.stat().st_size > max_bytes:
        raise InvalidDownloadError("보관된 파일이 허용 크기를 넘습니다.")
    return parse(path.read_bytes())


def ensure_list(ctx: FetchContext, folder: Path) -> list[ListPage]:
    pages: list[ListPage] = []
    index = 1
    while True:
        relative = list_relative(index)
        page: ListPage | None = None
        if not (ctx.force or not _absolute(folder, relative).is_file()):
            try:
                page = read_stored(_absolute(folder, relative), LIST_MAX_BYTES, parse_list_page)
            except InvalidDownloadError as exc:
                ctx.reporter.warn(f"보관된 목록 {index}쪽을 쓸 수 없어 다시 받습니다: {exc}")
                quarantine(_absolute(folder, relative))
        if page is None:
            ctx.reporter.info(f"목록 {index}쪽을 요청합니다(khs.go.kr).")
            page = download_and_store(
                ctx,
                folder,
                relative,
                list_url(index),
                max_bytes=LIST_MAX_BYTES,
                parse=parse_list_page,
            )
            if ctx.force and index == 1:
                # 새 목록과 섞이지 않도록 이전 쪽 파일을 지운다.
                for stale in sorted((folder / LIST_DIR).glob("page-*.xml")):
                    if stale.name != PurePosixPath(relative).name:
                        stale.unlink()
        pages.append(page)
        received = sum(item.raw_count for item in pages)
        if received >= page.total:
            return pages
        if page.raw_count == 0 or index >= MAX_LIST_PAGES:
            raise InvalidDownloadError(
                f"목록을 끝까지 받지 못했습니다(전체 {page.total}건 중 {received}건)."
            )
        index += 1


def read_boundary_codes(ctx: FetchContext) -> list[str]:
    path = ctx.raw_dir(BOUNDARY_ID) / BOUNDARY_OUTPUT
    if not path.is_file():
        raise PrerequisiteError(
            "경계 자료가 없어 속성을 받을 수 없습니다. "
            f"먼저 `chigis fetch --only {BOUNDARY_ID}`를 실행하세요."
        )
    try:
        table = pyogrio.read_dataframe(
            path, layer=OUTPUT_LAYER, columns=["heritage_code"], read_geometry=False
        )
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        raise PrerequisiteError(f"경계 자료({BOUNDARY_OUTPUT})를 읽을 수 없습니다.") from exc
    return sorted({str(code) for code in table["heritage_code"]})


def codes_digest(codes: list[str]) -> str:
    return hashlib.sha256("\n".join(codes).encode("utf-8")).hexdigest()


def _estimate(count: int) -> str:
    seconds = count * 1.5
    return f"약 {seconds / 60:.0f}분" if seconds >= 90 else f"약 {seconds:.0f}초"


def _detail_parser(code: str) -> Callable[[bytes], DetailRecord | None]:
    def parse(data: bytes) -> DetailRecord | None:
        return parse_detail(data, code)

    return parse


def ensure_details(
    ctx: FetchContext, folder: Path, codes: list[str]
) -> dict[str, DetailRecord | None]:
    """코드마다 상세 응답을 확보한다. 보관된 것은 검증해서 쓰고, 없는 것만 한 건씩 요청한다."""
    details: dict[str, DetailRecord | None] = {}
    missing: list[str] = []
    for code in codes:
        path = _absolute(folder, detail_relative(code))
        try:
            if path.is_file():
                details[code] = read_stored(path, DETAIL_MAX_BYTES, _detail_parser(code))
            else:
                missing.append(code)
        except InvalidDownloadError as exc:
            ctx.reporter.warn(f"보관된 상세 응답({code})을 쓸 수 없어 다시 받습니다: {exc}")
            quarantine(path)
            missing.append(code)
    ctx.reporter.info(
        f"상세 응답: 필요 {len(codes)}건 중 보관 {len(codes) - len(missing)}건, "
        f"새로 요청 {len(missing)}건" + (f"({_estimate(len(missing))} 걸림)." if missing else ".")
    )
    for number, code in enumerate(missing, start=1):
        details[code] = download_and_store(
            ctx,
            folder,
            detail_relative(code),
            detail_url(code),
            max_bytes=DETAIL_MAX_BYTES,
            parse=_detail_parser(code),
        )
        if number == 1 or number % PROGRESS_EVERY == 0 or number == len(missing):
            ctx.reporter.info(f"  상세 {number}/{len(missing)} 받음(유산 코드 {code})")
    return details


# --- 만들기 ------------------------------------------------------------------------------------


def _json(records: dict[str, dict[str, object]]) -> bytes:
    text = json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True)
    return (text + "\n").encode("utf-8")


def _latest_by_code(items: list[ListItem]) -> dict[str, ListItem]:
    chosen: dict[str, ListItem] = {}
    for item in items:
        current = chosen.get(item.code)
        if current is None or (item.registered_at or "") > (current.registered_at or ""):
            chosen[item.code] = item
    return chosen


def _relocation_note(museum: str | None) -> str:
    if museum is None:
        return "유물을 옮겨 둔 박물관 이름이 없어 relocated는 판정하지 않았다(모두 false)."
    josa = region.particle(museum, "이/가")
    return f"relocated는 주소(address)에 '{museum}'{josa} 들어 있으면 true다."


def _relocation_checks() -> list[QualityCheck]:
    """박물관 이름이 없는 도시는 옮겨진 유물을 판정하지 못했다고 남긴다."""
    if region.current().khs.museum_name is not None:
        return []
    return [skipped("relocated", "유물을 옮겨 둔 박물관 이름이 없습니다")]


def _notes(inherited: int) -> list[str]:
    khs = region.current().khs
    remark = f"({khs.coordinate_remark})" if khs.coordinate_remark else ""
    notes = [
        "API의 경도·위도는 api_lon, api_lat로 저장했지만 분석에는 쓰지 않는다. 소장 유물의 좌표는 "
        f"출토지가 아니라 보관 장소이고{remark}, 좌표가 없는 "
        "항목은 API가 0으로 표기한다. 0은 null로 저장했다(docs/DECISIONS/0003-data-sourcing.md).",
        _relocation_note(khs.museum_name),
        "source_updated_at은 목록 API의 regDt이며 시간대 표기가 없다. 목록에 없는 코드는 null이다.",
        "attributes.json은 경계(지정·보호구역)에 있는 유산 코드만 담는다. 경계가 없는 유산"
        "(소장 유물 등)의 상세 응답은 내려받았더라도 담지 않는다.",
    ]
    if inherited:
        notes.append(
            f"상세 응답 {inherited}건은 이 도구가 요청 기록을 남기기 전에 같은 API에서 "
            "받아 둔 것을 이어받았다(origin=inherited). 이 파일들의 retrieved_at은 파일 수정 "
            "시각이며 실제로 받은 시각보다 늦을 수 있다."
        )
    return notes


def _manifest_files(folder: Path, pages: list[ListPage], codes: list[str]) -> list[ManifestFile]:
    log = load_download_log(folder)
    files = [
        describe_source_file(folder, list_relative(number), url=list_url(number), log=log)
        for number in range(1, len(pages) + 1)
    ]
    files.extend(
        describe_source_file(folder, detail_relative(code), url=detail_url(code), log=log)
        for code in codes
    )
    files.append(describe_output_file(folder, OUTPUT_NAME))
    return files


def fetch_attributes(ctx: FetchContext) -> DatasetOutcome:
    folder = ctx.raw_dir(ATTRIBUTES_ID)
    codes = read_boundary_codes(ctx)
    inputs = {BOUNDARY_CODES_INPUT: codes_digest(codes)}
    previous = ctx.previous_manifest(ATTRIBUTES_ID)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == inputs
        and not changed_files(previous, folder)
    ):
        day = previous.retrieved_at.date().isoformat()
        ctx.reporter.info(f"이미 받은 자료입니다({day} 수집). 다시 요청하지 않습니다.")
        return make_outcome(ATTRIBUTES_ID, "skipped", previous.record_count, previous.quality)
    folder.mkdir(parents=True, exist_ok=True)
    for leftover in remove_part_files(folder):
        ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    requests_before = ctx.client.request_count

    pages = ensure_list(ctx, folder)
    names = region.current().names
    in_city = [item for page in pages for item in page.items if item.city == names.ko]
    ctx.reporter.info(
        f"목록: {names.province_ko} {pages[0].total}건 중 {names.ko} {len(in_city)}건."
    )
    updated = _latest_by_code(in_city)
    details = ensure_details(ctx, folder, codes)

    records: dict[str, dict[str, object]] = {}
    for code in codes:
        detail = details[code]
        if detail is not None:
            listed = updated.get(code)
            records[code] = attribute_record(detail, listed.registered_at if listed else None)
    checks = run_attribute_checks(
        records,
        boundary_codes=codes,
        list_codes=[item.code for item in in_city],
        previous_counts=previous.counts if previous is not None else None,
    )
    checks.extend(_relocation_checks())
    if has_failure(checks):
        raise QualityFailedError(ATTRIBUTES_ID, checks)

    write_bytes_atomic(folder / OUTPUT_NAME, _json(records))
    files = _manifest_files(folder, pages, codes)
    inherited = sum(1 for entry in files if entry.origin == "inherited")
    stamps = [entry.retrieved_at for entry in files if entry.retrieved_at is not None]
    updated_values = sorted(r for r in (u.registered_at for u in updated.values()) if r is not None)
    without_item: list[JsonValue] = [code for code in codes if details[code] is None]
    relocated_codes: list[JsonValue] = [
        code for code in sorted(records) if records[code]["relocated"]
    ]
    invalid_dates: list[JsonValue] = [
        code for code in codes if (d := details[code]) is not None and d.designated_on_invalid
    ]
    manifest_details: dict[str, JsonValue] = {
        "list_total_count": pages[0].total,
        "list_city_count": len(in_city),
        "boundary_code_count": len(codes),
        "codes_without_item": without_item,
        "relocated_codes": relocated_codes,
        "zero_coordinate_count": sum(
            1 for detail in details.values() if detail is not None and detail.coordinates_missing
        ),
        "invalid_designated_on": invalid_dates,
        "skipped_list_items": sum(page.skipped_items for page in pages),
        "invalid_list_dates": sum(page.invalid_dates for page in pages),
        "source_updated_at_min": updated_values[0] if updated_values else None,
        "source_updated_at_max": updated_values[-1] if updated_values else None,
    }
    manifest = Manifest(
        manifest_version=1,
        dataset_id=ATTRIBUTES_ID,
        retrieved_at=max(stamps),
        record_count=len(records),
        counts={"records": len(records)},
        files=files,
        inputs=inputs,
        quality=checks,
        notes=_notes(inherited),
        details=manifest_details,
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    made = ctx.client.request_count - requests_before
    return make_outcome(
        ATTRIBUTES_ID, "fetched" if made else "rebuilt", len(records), checks, requests=made
    )
