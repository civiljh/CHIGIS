"""국가유산 설명문(`khs_heritage_descriptions`), 한국어와 영어.

`khs_heritage_attributes`가 받아 둔 목록에서 도시의 유산을 모두 고른다(목록은 다시 요청하지 않는다).
한국어 상세 응답은 그 자료에 있으면 읽기만 하고, 없는 것만 `ko/<코드>.xml`로 받는다. 영어는 상세
주소에 `lang=en`을 붙여 `en/<코드>.xml`로 받는다. 받은 응답은 `--force`에서도 다시 요청하지 않으며,
중간에 끊기거나 거부당하면 다음 실행이 이어받는다. 결과 `descriptions.json`의 글은 고치지 않고
공백과 줄바꿈을 정리하며, HTML 태그는 지우고 문자 표기(`&lt;`, `&nbsp;` 등)는 글자로 바꾼다.
분석에는 쓰지 않는다.
"""

import hashlib
import html
import json
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypedDict

from pydantic import JsonValue

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import has_failure
from chigis.catalog.quality_descriptions import counts_of, missing_of, run_description_checks
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import InvalidDownloadError, PrerequisiteError, QualityFailedError
from chigis.ingest.files import (
    describe_output_file,
    describe_source_file,
    load_download_log,
    remove_part_files,
    write_bytes_atomic,
    write_manifest,
)
from chigis.ingest.khs_attributes import (
    ATTRIBUTES_ID,
    DETAIL_MAX_BYTES,
    LIST_MAX_BYTES,
    MAX_LIST_PAGES,
    ListItem,
    codes_digest,
    detail_elements,
    detail_relative,
    detail_url,
    download_and_store,
    list_relative,
    parse_list_page,
    quarantine,
    read_boundary_codes,
    read_stored,
)
from chigis.ingest.khs_boundary import BOUNDARY_ID
from chigis.ingest.khs_boundary import OUTPUT_NAME as BOUNDARY_OUTPUT
from chigis.ingest.xml import child_text

DESCRIPTIONS_ID: Final = "khs_heritage_descriptions"
OUTPUT_NAME: Final = "descriptions.json"
KOREAN_DIR: Final = "ko"
ENGLISH_DIR: Final = "en"
SCHEMA_VERSION: Final = 1
# 글 다듬기 규칙이 바뀌면 올린다. 받아 둔 응답으로 결과를 다시 만든다(요청하지 않음).
TEXT_RULES: Final = "1"
PROGRESS_EVERY: Final = 25
# 결과의 칸과 응답의 태그. 본문(content)만 문단을 나눈다.
FIELDS: Final = (
    ("name", "ccbaMnm1"),
    ("designation_name", "ccmaName"),
    ("era", "ccceName"),
    ("address", "ccbaLcad"),
    ("text", "content"),
)
_BLOCK_TAGS: Final = frozenset(
    {"blockquote", "br", "div", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "li", "ol", "p"}
    | {"table", "tbody", "thead", "tr", "ul"}
)
_INLINE_TAGS: Final = frozenset(
    {"a", "b", "em", "font", "i", "img", "span", "strong", "sub", "sup", "td", "th", "u"}
)
# 알려진 HTML 태그 이름 뒤에 `>`, `/>`, 또는 `속성=`이 올 때만 태그로 본다. 설명문에는
# `<고려사>`, `널<관(棺)>`처럼 태그가 아닌 `<…>`가 있다.
_TAG: Final = re.compile(
    r"</?(?P<name>"
    + "|".join(sorted(_BLOCK_TAGS | _INLINE_TAGS, key=len, reverse=True))
    + r")(?=\s*/?>|\s+[A-Za-z_:][-A-Za-z0-9_:.]*\s*=)[^<>]*>",
    re.IGNORECASE,
)
_ENTITY: Final = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
_HANGUL: Final = re.compile(r"[ᄀ-ᇿ㄰-㆏ꥠ-꥿가-힣ힰ-퟿]")


def english_url(code: str) -> str:
    return f"{detail_url(code)}&lang=en"


# --- 글 ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CleanText:
    text: str | None
    tags: Counter[str]
    """지운 HTML 태그(이름별 개수)."""
    entities: int
    """글자로 바꾼 문자 표기의 수."""


def clean_text(value: str | None, *, lines: bool) -> CleanText:
    """앞뒤 공백을 지우고 이어진 공백을 한 칸으로 줄인다. `lines`면 문단을 나누는 줄바꿈을 `\\n`
    하나로 남기고, 아니면 한 칸으로 잇는다. 글자는 고치지 않는다. 비면 None."""
    tags: Counter[str] = Counter()
    if value is None:
        return CleanText(None, tags, 0)
    entities = len(_ENTITY.findall(value))
    text = _ENTITY.sub(lambda found: html.unescape(found.group(0)), value)

    def remove(found: re.Match[str]) -> str:
        name = found.group("name").lower()
        tags[name] += 1
        return "\n" if name in _BLOCK_TAGS else ""

    text = _TAG.sub(remove, text)
    parts = (" ".join(line.split()) for line in text.splitlines())
    joined = ("\n" if lines else " ").join(part for part in parts if part)
    return CleanText(joined or None, tags, entities)


def mostly_hangul(text: str) -> bool:
    """글자(공백·숫자·문장부호 제외)의 절반을 넘게 한글이면 번역이 없는 것으로 본다."""
    letters = [character for character in text if character.isalpha()]
    hangul = sum(1 for character in letters if _HANGUL.match(character))
    return hangul * 2 > len(letters)


# --- 응답 --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Description:
    detail_no: str | None
    fields: dict[str, str | None] | None
    """칸 이름과 값. 항목이 없는 정상 응답이면 None."""
    tags: Counter[str]
    entities: int


def parse_description(data: bytes, code: str) -> Description:
    """상세 응답을 읽는다. 다른 유산의 응답이면 InvalidDownloadError."""
    root, item = detail_elements(data, code)
    detail_no = child_text(root, "ccbaCpno")
    if item is None:
        return Description(detail_no, None, Counter(), 0)
    fields: dict[str, str | None] = {}
    tags: Counter[str] = Counter()
    entities = 0
    for key, tag in FIELDS:
        cleaned = clean_text(child_text(item, tag), lines=key == "text")
        fields[key] = cleaned.text
        tags += cleaned.tags
        entities += cleaned.entities
    return Description(detail_no, fields, tags, entities)


def _parser(code: str) -> Callable[[bytes], Description]:
    def parse(data: bytes) -> Description:
        return parse_description(data, code)

    return parse


# --- 입력 --------------------------------------------------------------------------------------


def city_items(ctx: FetchContext) -> list[ListItem]:
    """속성 자료가 받아 둔 목록에서 지금 도시의 항목(겹친 것 포함)을 읽는다. 요청하지 않는다."""
    folder = ctx.raw_dir(ATTRIBUTES_ID)
    advice = f"먼저 `chigis fetch --only {ATTRIBUTES_ID}`를 실행하세요."
    city = region.current().names.ko
    items: list[ListItem] = []
    received = 0
    for index in range(1, MAX_LIST_PAGES + 1):
        path = folder / list_relative(index)
        try:
            page = read_stored(path, LIST_MAX_BYTES, parse_list_page)
        except InvalidDownloadError as exc:
            raise PrerequisiteError(f"국가유산 목록을 읽을 수 없습니다: {exc} {advice}") from exc
        if page is None:
            raise PrerequisiteError(f"국가유산 목록이 없습니다: {path}. {advice}")
        items.extend(item for item in page.items if item.city == city)
        received += page.raw_count
        if received >= page.total:
            return items
    raise PrerequisiteError(f"국가유산 목록이 끝까지 받아져 있지 않습니다. {advice}")


def _boundary_codes(ctx: FetchContext) -> list[str]:
    if not (ctx.raw_dir(BOUNDARY_ID) / BOUNDARY_OUTPUT).is_file():
        raise PrerequisiteError(
            "경계 자료가 없어 설명문을 만들 수 없습니다. "
            f"먼저 `chigis fetch --only {BOUNDARY_ID}`를 실행하세요."
        )
    return read_boundary_codes(ctx)


def _shared_details(ctx: FetchContext, codes: Sequence[str]) -> dict[str, tuple[Description, str]]:
    """속성 자료의 상세 응답 가운데 제대로 읽히는 것과 그 SHA-256. 남의 파일은 고치지 않는다."""
    folder = ctx.raw_dir(ATTRIBUTES_ID)
    found: dict[str, tuple[Description, str]] = {}
    for code in codes:
        path = folder / detail_relative(code)
        if not path.is_file() or path.stat().st_size > DETAIL_MAX_BYTES:
            continue
        data = path.read_bytes()
        try:
            description = parse_description(data, code)
        except InvalidDownloadError as exc:
            ctx.reporter.warn(f"보관된 상세 응답({code})을 쓸 수 없어 따로 받습니다: {exc}")
            continue
        found[code] = description, hashlib.sha256(data).hexdigest()
    return found


# --- 받기 --------------------------------------------------------------------------------------


def _ensure(
    ctx: FetchContext,
    folder: Path,
    subdir: str,
    codes: Sequence[str],
    url: Callable[[str], str],
    label: str,
) -> dict[str, Description]:
    """코드마다 상세 응답을 확보한다. 보관된 것은 검증해서 쓰고, 없는 것만 한 건씩 요청한다."""
    found: dict[str, Description] = {}
    missing: list[str] = []
    for code in codes:
        path = folder / subdir / f"{code}.xml"
        try:
            stored = read_stored(path, DETAIL_MAX_BYTES, _parser(code))
        except InvalidDownloadError as exc:
            ctx.reporter.warn(f"보관된 {label} 설명문({code})을 쓸 수 없어 다시 받습니다: {exc}")
            quarantine(path)
            stored = None
        if stored is None:
            missing.append(code)
        else:
            found[code] = stored
    seconds = len(missing) * 1.5
    estimate = f"(약 {seconds / 60:.0f}분 걸림)" if seconds >= 90 else ""
    ctx.reporter.info(
        f"{label} 설명문: 필요 {len(codes)}건 중 보관 {len(found)}건, "
        f"새로 요청 {len(missing)}건{estimate}."
    )
    for number, code in enumerate(missing, start=1):
        found[code] = download_and_store(
            ctx,
            folder,
            f"{subdir}/{code}.xml",
            url(code),
            max_bytes=DETAIL_MAX_BYTES,
            parse=_parser(code),
        )
        if number == 1 or number % PROGRESS_EVERY == 0 or number == len(missing):
            ctx.reporter.info(f"  {label} {number}/{len(missing)} 받음(유산 코드 {code})")
    return found


# --- 만들기 ------------------------------------------------------------------------------------


class Heritage(TypedDict):
    """`descriptions.json`의 유산 하나."""

    code: str
    detail_no: str | None
    has_boundary: bool
    ko: dict[str, str | None]
    en: dict[str, str | None] | None


def _empty_fields() -> dict[str, str | None]:
    return {key: None for key, _ in FIELDS}


def _heritage(
    code: str, korean: Description, english: Description, *, has_boundary: bool
) -> tuple[Heritage, bool]:
    """결과의 유산 하나와, 영어 글이 한글이라 비웠는지."""
    translated = None if english.fields is None else dict(english.fields)
    in_hangul = False
    if translated is not None and translated["text"] is not None:
        in_hangul = mostly_hangul(translated["text"])
        if in_hangul:
            translated["text"] = None
    heritage: Heritage = {
        "code": code,
        "detail_no": korean.detail_no or english.detail_no,
        "has_boundary": has_boundary,
        "ko": _empty_fields() if korean.fields is None else dict(korean.fields),
        "en": translated,
    }
    return heritage, in_hangul


def _document(heritages: list[Heritage]) -> bytes:
    document = {
        "schema_version": SCHEMA_VERSION,
        "city": region.current().names.ko,
        "heritages": heritages,
    }
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _notes() -> list[str]:
    return [
        "글은 고치지 않았다. 앞뒤 공백을 지우고 이어진 공백을 한 칸으로 줄였으며 본문의 문단은 "
        "줄바꿈 하나로 나눈다. HTML 태그는 지우고 문자 표기(&lt; 등)는 글자로 바꿨다(details에 "
        "개수).",
        "한국어 상세 응답은 khs_heritage_attributes가 받아 둔 것이 있으면 그것을 읽고, 없는 것만 "
        "이 자료의 ko/에 받았다. 영어는 lang=en을 붙여 en/에 받았다.",
        "영어 본문에서 한글이 글자의 절반을 넘으면 번역이 없는 것으로 보고 비웠다.",
        "제공 기관이 글의 작성 시점을 표기하지 않아 valid_time은 알 수 없다.",
    ]


def fetch_descriptions(ctx: FetchContext) -> DatasetOutcome:
    folder = ctx.raw_dir(DESCRIPTIONS_ID)
    list_codes = [item.code for item in city_items(ctx)]
    codes = sorted(set(list_codes))
    boundary_codes = _boundary_codes(ctx)
    shared = _shared_details(ctx, codes)
    shared_digest = "\n".join(f"{code} {shared[code][1]}" for code in sorted(shared))
    inputs = {
        "city_codes": codes_digest(codes),
        "boundary_codes": codes_digest(boundary_codes),
        "attribute_details": hashlib.sha256(shared_digest.encode("utf-8")).hexdigest(),
        "text_rules": TEXT_RULES,
    }
    previous = ctx.previous_manifest(DESCRIPTIONS_ID)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == inputs
        and not changed_files(previous, folder)
    ):
        day = previous.retrieved_at.date().isoformat()
        ctx.reporter.info(f"이미 받은 자료입니다({day} 수집). 다시 요청하지 않습니다.")
        return make_outcome(DESCRIPTIONS_ID, "skipped", previous.record_count, previous.quality)
    folder.mkdir(parents=True, exist_ok=True)
    for leftover in remove_part_files(folder):
        ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    requests_before = ctx.client.request_count

    own = [code for code in codes if code not in shared]
    korean = {code: description for code, (description, _) in shared.items()}
    korean.update(_ensure(ctx, folder, KOREAN_DIR, own, detail_url, "한국어"))
    english = _ensure(ctx, folder, ENGLISH_DIR, codes, english_url, "영어")

    bounded = set(boundary_codes)
    heritages: list[Heritage] = []
    in_hangul: list[str] = []
    for code in codes:
        heritage, hangul = _heritage(
            code, korean[code], english[code], has_boundary=code in bounded
        )
        heritages.append(heritage)
        if hangul:
            in_hangul.append(code)
    checks = run_description_checks(
        heritages,
        list_codes=list_codes,
        boundary_codes=boundary_codes,
        previous_counts=previous.counts if previous is not None else None,
    )
    if has_failure(checks):
        raise QualityFailedError(DESCRIPTIONS_ID, checks)

    write_bytes_atomic(folder / OUTPUT_NAME, _document(heritages))
    log = load_download_log(folder)
    files = [
        describe_source_file(folder, f"{KOREAN_DIR}/{code}.xml", url=detail_url(code), log=log)
        for code in own
    ]
    files.extend(
        describe_source_file(folder, f"{ENGLISH_DIR}/{code}.xml", url=english_url(code), log=log)
        for code in codes
    )
    files.append(describe_output_file(folder, OUTPUT_NAME))
    stamps = [entry.retrieved_at for entry in files if entry.retrieved_at is not None]
    read = [*korean.values(), *english.values()]
    tags = sum((description.tags for description in read), Counter[str]())
    missing = missing_of(heritages)
    details: dict[str, JsonValue] = {
        "city_code_count": len(codes),
        "boundary_code_count": len(boundary_codes),
        "shared_korean_details": len(shared),
        "own_korean_details": len(own),
        "removed_tags": {name: tags[name] for name in sorted(tags)},
        "replaced_entities": sum(description.entities for description in read),
        "codes_without_korean_item": [c for c in codes if korean[c].fields is None],
        "codes_without_english_item": [c for c in codes if english[c].fields is None],
        "codes_with_english_text_in_hangul": list(in_hangul),
        "codes_without_korean_text": list(missing["korean_text"]),
        "codes_without_english_text": list(missing["english_text"]),
        "codes_without_detail_no": list(missing["detail_no"]),
    }
    manifest = Manifest(
        manifest_version=1,
        dataset_id=DESCRIPTIONS_ID,
        retrieved_at=max(stamps) if stamps else ctx.client.now(),
        record_count=len(heritages),
        counts=counts_of(heritages),
        files=files,
        inputs=inputs,
        quality=checks,
        notes=_notes(),
        details=details,
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    made = ctx.client.request_count - requests_before
    return make_outcome(
        DESCRIPTIONS_ID,
        "fetched" if made else "rebuilt",
        len(heritages),
        checks,
        requests=made,
    )
