"""과거 지도 원본(`stanford_topo50k_1936`)을 받는다. 선택 항목이라 `chigis fetch`의 기본 수집에는
들어가지 않으며 `--only stanford_topo50k_1936`으로 받는다.

스탠퍼드대학교 도서관의 IIIF 주소에서 도엽 네 장을 전체 크기 JPEG로 받아 `data/raw/`에 그대로 둔다.
모서리 값을 읽은 그림과 크기가 다르면 위치가 맞지 않으므로 저장하지 않는다. 서버가 그림을 다시
만들어 바이트만 달라진 것은 오류가 아니며 수집 기록에 남긴다.
"""

import time
import warnings
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final, Literal

import rasterio
import rasterio.errors
from pydantic import JsonValue

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import QualityCheck, make_check
from chigis.histmap.sheets import SHEETS, Sheet
from chigis.histmap.texts import DATASET_ID, source_url
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.files import (
    DownloadRecord,
    append_download_log,
    describe_source_file,
    load_download_log,
    remove_part_files,
    write_manifest,
)

MAX_BYTES: Final = 40 * 1024 * 1024
# 요청기의 기본 간격(1초)보다 길게, 앞 요청이 끝난 뒤 이만큼 기다리고 다음 도엽을 요청한다.
PAUSE_SECONDS: Final = 2.0
pause: Callable[[float], None] = time.sleep

_JPEG_START: Final = b"\xff\xd8\xff"
_JPEG_END: Final = b"\xff\xd9"
_RETRY_HINT: Final = "`uv run chigis fetch --only stanford_topo50k_1936 --force`로 다시 받으세요."


def image_name(sheet: Sheet) -> str:
    return f"{sheet.sheet_id}.jpg"


def image_url(sheet: Sheet) -> str:
    item = sheet.sheet_id
    return f"https://stacks.stanford.edu/image/iiif/{item}%2F{item}_00_0001/full/full/0/default.jpg"


def _is_complete_jpeg(path: Path) -> bool:
    with path.open("rb") as stream:
        if stream.read(len(_JPEG_START)) != _JPEG_START:
            return False
        stream.seek(-len(_JPEG_END), 2)
        return stream.read() == _JPEG_END


def verify_image(path: Path, sheet: Sheet) -> None:
    """JPEG이고 모서리 값을 읽은 그림과 크기가 같은지 머리글만 읽어 확인한다."""
    label = f"{sheet.name_ko} 도엽({sheet.sheet_id})"
    if path.stat().st_size < len(_JPEG_START) or not _is_complete_jpeg(path):
        raise InvalidDownloadError(f"{label}: 온전한 JPEG 그림이 아닙니다.")
    try:
        # 다른 형식으로 해석되지 않도록 JPEG 드라이버로만 연다. 좌표 정보가 없는 그림이라는 경고는
        # 예상한 것이다.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
            with rasterio.open(path, driver="JPEG") as image:
                size = (image.width, image.height)
    except rasterio.errors.RasterioError as error:
        raise InvalidDownloadError(f"{label}: JPEG 그림을 읽을 수 없습니다.") from error
    if size != sheet.size:
        raise InvalidDownloadError(
            f"{label}: 크기가 {size[0]}×{size[1]}로, 위치를 맞춘 그림"
            f"({sheet.size[0]}×{sheet.size[1]})과 다릅니다. 그대로 쓰면 위치가 어긋나므로 "
            "저장하지 않았습니다."
        )


def _checks(sheets: Sequence[Sheet], digests: dict[str, str]) -> list[QualityCheck]:
    """크기·형식은 저장하기 전에 확인했으므로 통과만 남는다. 해시는 달라도 경고일 뿐이다."""
    sizes: JsonValue = {s.sheet_id: list(s.size) for s in sheets}
    changed = [s.sheet_id for s in sheets if digests[s.sheet_id] != s.reference_sha256]
    hash_check = make_check(
        "content_hash",
        "warn" if changed else "pass",
        len(changed),
        0,
        "모서리 픽셀을 읽은 그림과 바이트가 다른 도엽이 있습니다(크기는 같음). 만든 지도의 위치를 "
        "눈으로 확인하세요."
        if changed
        else "모서리 픽셀을 읽은 그림과 같은 파일입니다.",
        changed,
    )
    return [
        make_check(
            "image_size",
            "pass",
            sizes,
            sizes,
            f"{len(sheets)}장 모두 JPEG이고 위치를 맞춘 그림과 크기가 같습니다.",
        ),
        hash_check,
    ]


def _download_missing(ctx: FetchContext, folder: Path, sheets: Sequence[Sheet]) -> int:
    """없는 그림만 받는다(--force면 모두). 받은 장수를 돌려준다."""
    downloaded = 0
    for sheet in sheets:
        target = folder / image_name(sheet)
        if target.is_file() and not ctx.force:
            try:
                verify_image(target, sheet)
            except InvalidDownloadError as error:
                raise InvalidDownloadError(f"{error} {_RETRY_HINT}") from error
            continue
        if downloaded:
            pause(PAUSE_SECONDS)
        ctx.reporter.info(f"{sheet.name_ko} 도엽을 요청합니다(stacks.stanford.edu, 약 11MB).")
        url = image_url(sheet)
        with ctx.client.download(url, target, max_bytes=MAX_BYTES) as pending:
            verify_image(pending.part, sheet)
            pending.commit()
        result = pending.result
        append_download_log(
            folder,
            DownloadRecord(
                path=image_name(sheet),
                url=result.url,
                retrieved_at=result.retrieved_at,
                sha256=result.sha256,
                size_bytes=result.size_bytes,
            ),
        )
        ctx.stats.saved_files += 1
        downloaded += 1
        ctx.reporter.info(f"받았습니다({result.size_bytes / 1024 / 1024:.1f}MB).")
    return downloaded


def _record(
    ctx: FetchContext, folder: Path, sheets: Sequence[Sheet]
) -> tuple[Manifest, list[QualityCheck]]:
    log = load_download_log(folder)
    files = [
        describe_source_file(folder, image_name(sheet), url=image_url(sheet), log=log)
        for sheet in sheets
    ]
    digests = {sheet.sheet_id: entry.sha256 for sheet, entry in zip(sheets, files, strict=True)}
    checks = _checks(sheets, digests)
    manifest = Manifest(
        manifest_version=1,
        dataset_id=DATASET_ID,
        retrieved_at=max(entry.retrieved_at for entry in files if entry.retrieved_at is not None),
        record_count=len(sheets),
        counts={"sheets": len(sheets)},
        files=files,
        inputs={},
        quality=checks,
        notes=[
            "도엽 여백의 도쿄 측지계 경위도와 네 모서리 화소로 위치를 맞춘다. 받은 그림은 바꾸지 "
            "않는다.",
        ],
        details={
            "sheets": {
                sheet.sheet_id: {"name": sheet.name, "page": source_url(sheet.sheet_id)}
                for sheet in sheets
            }
        },
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    return manifest, checks


def fetch_history(ctx: FetchContext, sheets: Sequence[Sheet] = SHEETS) -> DatasetOutcome:
    folder = ctx.raw_dir(DATASET_ID)
    previous = ctx.previous_manifest(DATASET_ID)
    if not ctx.force and previous is not None and not changed_files(previous, folder):
        day = previous.retrieved_at.date().isoformat()
        ctx.reporter.info(f"이미 받은 자료입니다({day} 수집). 다시 요청하지 않습니다.")
        return make_outcome(DATASET_ID, "skipped", previous.record_count, previous.quality)
    folder.mkdir(parents=True, exist_ok=True)
    for leftover in remove_part_files(folder):
        ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    downloaded = _download_missing(ctx, folder, sheets)
    manifest, checks = _record(ctx, folder, sheets)
    state: Literal["fetched", "rebuilt"] = "fetched" if downloaded else "rebuilt"
    return make_outcome(DATASET_ID, state, manifest.record_count, checks)
