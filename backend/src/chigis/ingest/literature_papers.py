"""문헌 검색에 쓰는 공개 논문(`literature_papers`).

`data/catalog/literature.json`의 논문마다 PDF를 받아 `<paper_id>.pdf`로 둔다. 이미 있는 PDF는
`--force`에서도 다시 요청하지 않는다(같은 주소에서 먼저 받아 둔 파일을 옮겨 놓아도 된다).
첫 바이트가 `%PDF-`가 아니면 저장하지 않는다. 크기나 해시가 목록과 달라도 저장하고 품질 검사에
적는다. PDF는 저장소와 공개 서버에 올리지 않는다. 분석에는 쓰지 않는다.
"""

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from chigis.catalog.literature import (
    Paper,
    StoredPdf,
    check_papers,
    literature_path,
    load_literature,
)
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, sha256_of
from chigis.catalog.quality import has_failure
from chigis.catalog.store import CatalogError
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import InvalidDownloadError, PrerequisiteError, QualityFailedError
from chigis.ingest.files import (
    DownloadRecord,
    append_download_log,
    describe_source_file,
    load_download_log,
    remove_part_files,
    write_manifest,
)
from chigis.ingest.khs_attributes import quarantine

LITERATURE_ID: Final = "literature_papers"
RULES: Final = "1"
PDF_MAGIC: Final = b"%PDF-"
# 가장 큰 논문(2026-12-31)은 69MB다.
PAPER_MAX_BYTES: Final = 100 * 1024 * 1024
# 출판사가 주소를 옮기면 이 호스트(와 하위 호스트)의 https 주소만 따라간다.
PAPER_HOSTS: Final = (
    "mdpi.com",
    "mdpi-res.com",
    "copernicus.org",
    "springer.com",
    "silkroadsarchaeoheritage.org",
    "plos.org",
)


def pdf_name(paper: Paper) -> str:
    return f"{paper.paper_id}.pdf"


def _is_pdf(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(len(PDF_MAGIC)) == PDF_MAGIC


def _digest(papers: Sequence[Paper]) -> str:
    lines = sorted(f"{p.paper_id} {p.pdf_url} {p.sha256} {p.size_bytes}" for p in papers)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _download(ctx: FetchContext, folder: Path, paper: Paper) -> None:
    name = pdf_name(paper)
    with ctx.client.download(
        paper.pdf_url, folder / name, max_bytes=PAPER_MAX_BYTES, redirect_hosts=PAPER_HOSTS
    ) as pending:
        if not _is_pdf(pending.part):
            raise InvalidDownloadError(
                f"{paper.paper_id}: PDF가 아닌 응답이라 저장하지 않았습니다."
            )
        result = pending.result
        pending.commit()
        append_download_log(
            folder,
            DownloadRecord(
                path=name,
                url=result.url,
                retrieved_at=result.retrieved_at,
                sha256=result.sha256,
                size_bytes=result.size_bytes,
            ),
        )
        ctx.stats.saved_files += 1


def _notes() -> list[str]:
    return [
        "PDF는 data/catalog/literature.json의 주소에서 받았거나, 같은 주소에서 먼저 받아 둔 파일을 "
        "옮겨 놓은 것이다(files의 origin). 저장소와 공개 서버에 올리지 않는다.",
        "크기와 해시가 목록과 달라도 저장하고 품질 검사에 적는다. 출판사가 파일을 다시 만들 수 "
        "있다.",
    ]


def fetch_literature(ctx: FetchContext) -> DatasetOutcome:
    try:
        papers = load_literature(literature_path(ctx.data_dir)).papers
    except CatalogError as exc:
        raise PrerequisiteError(str(exc)) from exc
    folder = ctx.raw_dir(LITERATURE_ID)
    inputs = {"papers": _digest(papers), "rules": RULES}
    previous = ctx.previous_manifest(LITERATURE_ID)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == inputs
        and not changed_files(previous, folder)
    ):
        day = previous.retrieved_at.date().isoformat()
        ctx.reporter.info(f"이미 받은 자료입니다({day} 수집). 다시 요청하지 않습니다.")
        return make_outcome(LITERATURE_ID, "skipped", previous.record_count, previous.quality)
    folder.mkdir(parents=True, exist_ok=True)
    for leftover in remove_part_files(folder):
        ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    requests_before = ctx.client.request_count

    missing: list[Paper] = []
    for paper in papers:
        path = folder / pdf_name(paper)
        if path.is_file() and not _is_pdf(path):
            ctx.reporter.warn(f"보관된 파일({path.name})이 PDF가 아니라서 다시 받습니다.")
            quarantine(path)
        if not path.is_file():
            missing.append(paper)
    ctx.reporter.info(
        f"논문 {len(papers)}편 중 보관 {len(papers) - len(missing)}편, 새로 요청 {len(missing)}편."
    )
    for number, paper in enumerate(missing, start=1):
        ctx.reporter.info(f"  {number}/{len(missing)} {paper.paper_id}")
        _download(ctx, folder, paper)

    stored: dict[str, StoredPdf] = {}
    for paper in papers:
        path = folder / pdf_name(paper)
        if path.is_file():
            stored[paper.paper_id] = StoredPdf(path.stat().st_size, sha256_of(path), _is_pdf(path))
    checks = check_papers(papers, stored)
    if has_failure(checks):
        raise QualityFailedError(LITERATURE_ID, checks)

    log = load_download_log(folder)
    files = [
        describe_source_file(folder, pdf_name(paper), url=paper.pdf_url, log=log)
        for paper in papers
    ]
    manifest = Manifest(
        manifest_version=1,
        dataset_id=LITERATURE_ID,
        retrieved_at=max(entry.retrieved_at for entry in files if entry.retrieved_at is not None),
        record_count=len(stored),
        counts={"papers": len(stored)},
        files=files,
        inputs=inputs,
        quality=checks,
        notes=_notes(),
        details={"allowed_hosts": list(PAPER_HOSTS)},
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    made = ctx.client.request_count - requests_before
    return make_outcome(
        LITERATURE_ID,
        "fetched" if made else "rebuilt",
        len(stored),
        checks,
        requests=made,
    )
