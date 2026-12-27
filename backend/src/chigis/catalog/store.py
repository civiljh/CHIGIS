"""카탈로그 파일과 수집 폴더의 위치, 카탈로그 읽기."""

from pathlib import Path
from typing import Final

from pydantic import ValidationError

from chigis.catalog.manifest import MANIFEST_FILENAME
from chigis.catalog.models import DATASET_ID_RE, CatalogFile, DatasetRecord

CATALOG_RELATIVE_PATH: Final = Path("catalog") / "datasets.json"
STATUS_RELATIVE_PATH: Final = Path("catalog") / "status.json"
RAW_DIRNAME: Final = "raw"


class CatalogError(Exception):
    """카탈로그 파일을 읽을 수 없다. 메시지는 한국어이며 입력 내용을 담지 않는다."""


def catalog_path(data_dir: Path) -> Path:
    return data_dir / CATALOG_RELATIVE_PATH


def status_path(data_dir: Path) -> Path:
    return data_dir / STATUS_RELATIVE_PATH


def raw_dir(data_dir: Path, dataset_id: str) -> Path:
    if not DATASET_ID_RE.fullmatch(dataset_id):
        raise ValueError(f"올바르지 않은 dataset_id입니다: {dataset_id!r}")
    return data_dir / RAW_DIRNAME / dataset_id


def manifest_path(data_dir: Path, dataset_id: str) -> Path:
    return raw_dir(data_dir, dataset_id) / MANIFEST_FILENAME


def load_catalog(path: Path) -> list[DatasetRecord]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CatalogError(
            f"카탈로그 파일을 읽을 수 없습니다({type(exc).__name__}): {path}"
        ) from exc
    try:
        return CatalogFile.model_validate_json(text).datasets
    except ValidationError as exc:
        fields = sorted(
            {".".join(str(part) for part in e["loc"]) or "(전체)" for e in exc.errors()}
        )
        raise CatalogError(
            f"카탈로그 파일의 형식이 올바르지 않습니다(항목: {', '.join(fields[:5])}): {path}"
        ) from exc
    except RecursionError as exc:
        raise CatalogError(f"카탈로그 파일의 JSON 중첩이 너무 깊습니다: {path}") from exc
