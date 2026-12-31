"""`data/catalog/literature.json`, 문헌 검색에 쓰는 공개 논문 목록.

저장소에 둔 파일이며 사람이 고른 것이다. 논문의 이름·지은이·이용 조건(CC BY)과 PDF의 주소·크기·
해시를 담는다. 수집(`literature_papers`)과 문헌 검색이 이 함수로 읽는다. 받은 PDF의 품질 검사(순수
함수)도 여기에 둔다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chigis.catalog.quality import QualityCheck, make_check
from chigis.catalog.store import CatalogError

LITERATURE_RELATIVE_PATH: Final = Path("catalog") / "literature.json"
# `<paper_id>.pdf`로 저장하므로 파일 이름으로 안전한 모양만 받는다.
PAPER_ID_PATTERN: Final = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
LICENSE_URLS: Final = {
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
}


class Paper(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    paper_id: str = Field(pattern=PAPER_ID_PATTERN)
    title: str = Field(min_length=1)
    title_ko: str = Field(min_length=1, description="AI가 옮긴 참고 번역(title_ko_note)")
    authors: list[str] = Field(min_length=1)
    year: int = Field(ge=1900, le=2100)
    citation: str = Field(min_length=1)
    doi: str = Field(min_length=1)
    license: Literal["CC BY 3.0", "CC BY 4.0"]
    license_url: str
    language: str = Field(min_length=2)
    pdf_url: str = Field(pattern=r"^https://")
    page_count: int = Field(gt=0)
    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _license_address(self) -> "Paper":
        if self.license_url != LICENSE_URLS[self.license]:
            raise ValueError("license_url이 이용 조건과 맞지 않습니다")
        return self


class LiteratureList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    searched_on: date
    selection: str = Field(min_length=1)
    title_ko_note: str = Field(min_length=1)
    papers: list[Paper] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> "LiteratureList":
        ids = [paper.paper_id for paper in self.papers]
        if len(ids) != len(set(ids)):
            raise ValueError("paper_id가 겹칩니다")
        return self


def literature_path(data_dir: Path) -> Path:
    return data_dir / LITERATURE_RELATIVE_PATH


def load_literature(path: Path) -> LiteratureList:
    """목록을 읽는다. 읽을 수 없거나 형식이 틀리면 CatalogError(입력 내용은 담지 않는다)."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CatalogError(
            f"논문 목록 파일을 읽을 수 없습니다({type(exc).__name__}): {path}"
        ) from exc
    try:
        return LiteratureList.model_validate_json(text)
    except ValidationError as exc:
        fields = sorted(
            {".".join(str(part) for part in e["loc"]) or "(전체)" for e in exc.errors()}
        )
        raise CatalogError(
            f"논문 목록 파일의 형식이 올바르지 않습니다(항목: {', '.join(fields[:5])}): {path}"
        ) from exc
    except RecursionError as exc:
        raise CatalogError(f"논문 목록 파일의 JSON 중첩이 너무 깊습니다: {path}") from exc


# --- 받은 PDF의 검사 -------------------------------------------------------------------------


@dataclass(frozen=True)
class StoredPdf:
    size_bytes: int
    sha256: str
    is_pdf: bool
    """첫 바이트가 `%PDF-`인지."""


def check_papers(papers: Sequence[Paper], stored: Mapping[str, StoredPdf]) -> list[QualityCheck]:
    """`stored`는 보관한 파일(논문 번호별)이다. 크기와 해시가 다른 것은 경고다(출판사가 파일을 다시
    만들 수 있다)."""
    missing = [paper.paper_id for paper in papers if paper.paper_id not in stored]
    present = [paper for paper in papers if paper.paper_id in stored]
    broken = [paper.paper_id for paper in present if not stored[paper.paper_id].is_pdf]
    changed = []
    for paper in present:
        file = stored[paper.paper_id]
        differs = [
            name
            for name, same in (
                ("size", file.size_bytes == paper.size_bytes),
                ("sha256", file.sha256 == paper.sha256),
            )
            if not same
        ]
        if differs:
            changed.append(f"{paper.paper_id} ({', '.join(differs)})")
    return [
        make_check(
            "papers_present",
            "fail" if missing else "pass",
            len(present),
            "목록의 모든 논문",
            f"목록의 논문 가운데 {len(missing)}편이 없습니다."
            if missing
            else f"목록의 논문 {len(present)}편이 모두 있습니다.",
            missing,
        ),
        make_check(
            "pdf_shape",
            "fail" if broken else "pass",
            len(broken),
            "모두 %PDF-로 시작",
            f"PDF가 아닌 파일이 {len(broken)}개 있습니다." if broken else "모든 파일이 PDF입니다.",
            broken,
        ),
        make_check(
            "list_match",
            "warn" if changed else "pass",
            len(changed),
            "목록의 크기·SHA-256과 같음",
            f"크기나 해시가 목록과 다른 논문이 {len(changed)}편 있습니다."
            if changed
            else "크기와 해시가 목록과 같습니다.",
            changed,
        ),
    ]
