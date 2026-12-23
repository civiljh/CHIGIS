"""받은 파일을 안전하게 저장하고, 압축을 안전하게 풀고, 요청 기록을 남긴다."""

import json
import os
import stat
import zipfile
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, ValidationError

from chigis.catalog.manifest import FileRole, Manifest, ManifestFile, sha256_of
from chigis.ingest.errors import InvalidDownloadError

PART_SUFFIX = ".part"
DOWNLOAD_LOG_NAME = "downloads.jsonl"
_CHUNK = 64 * 1024
_ENCRYPTED_FLAG = 0x1


def part_path(final: Path) -> Path:
    """저장 중인 파일의 임시 이름. 끝까지 받고 검증을 통과한 뒤에만 최종 이름으로 바꾼다."""
    return final.with_name(final.name + PART_SUFFIX)


def write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = part_path(path)
    try:
        part.write_bytes(data)
        os.replace(part, path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def write_manifest(path: Path, manifest: Manifest) -> None:
    write_bytes_atomic(path, (manifest.model_dump_json(indent=2) + "\n").encode("utf-8"))


def part_gpkg_path(final: Path) -> Path:
    """GeoPackage의 임시 이름. GDAL이 확장자가 gpkg가 아니면 경고하므로 `.part.gpkg`로 끝낸다."""
    return final.with_name(f"{final.stem}{PART_SUFFIX}{final.suffix}")


def remove_part_files(folder: Path) -> list[Path]:
    """끊긴 실행이 남긴 임시 파일(`.part`, `.part.gpkg`)을 지운다. 최종 파일은 건드리지 않는다."""
    leftovers = {
        *folder.rglob(f"*{PART_SUFFIX}"),
        *folder.rglob(f"*{PART_SUFFIX}.gpkg*"),
    }
    removed: list[Path] = []
    for leftover in sorted(leftovers):
        if leftover.is_file() and not leftover.is_symlink():
            leftover.unlink()
            removed.append(leftover)
    return removed


# --- 압축 해제 -------------------------------------------------------------------------------


@dataclass(frozen=True)
class ZipLimits:
    max_member_bytes: int = 50 * 1024 * 1024
    max_total_bytes: int = 200 * 1024 * 1024
    max_members: int = 200


def _size_text(size: int) -> str:
    megabytes = 1024 * 1024
    return f"{size // megabytes}MB" if size >= megabytes else f"{size}바이트"


def _safe_member_name(raw: str) -> str:
    """폴더 구분자나 상위 경로가 없는 평평한 이름만 허용한다(zip slip 방지)."""
    unsafe = (
        not raw
        or raw != raw.strip()
        or any(ord(char) < 32 or char == "\x7f" for char in raw)
        or any(char in raw for char in "/\\:")
        or raw.startswith(".")
    )
    if unsafe:
        raise InvalidDownloadError(
            "ZIP 안에 안전하지 않은 파일 이름이 있어 거부했습니다(폴더 이동·절대 경로·특수 문자)."
        )
    return raw


def extract_zip(
    zip_path: Path,
    destination: Path,
    *,
    suffixes: frozenset[str],
    encoding: str,
    limits: ZipLimits | None = None,
) -> dict[str, Path]:
    """`suffixes`에 해당하는 파일만 `destination`에 푼다. 이름에는 접미사를 소문자로 맞춰 돌려준다.

    풀기 전에 모든 항목의 이름·크기를 검사하고, 푸는 동안 실제로 쓴 바이트 수도 센다.
    `encoding`은 UTF-8 표시가 없는 파일 이름에 적용된다.
    """
    limits = limits or ZipLimits()
    try:
        archive = zipfile.ZipFile(zip_path, metadata_encoding=encoding)
    except (zipfile.BadZipFile, OSError) as exc:
        raise InvalidDownloadError("받은 파일이 올바른 ZIP이 아닙니다.") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > limits.max_members:
            raise InvalidDownloadError(
                f"ZIP 안의 파일이 {limits.max_members}개를 넘어 거부했습니다."
            )
        planned = _plan_extraction(infos, suffixes, limits)
        extracted: dict[str, Path] = {}
        for info, name in planned:
            target = destination / name
            _copy_member(archive, info, target, limits.max_member_bytes)
            extracted[name] = target
        return extracted


def _plan_extraction(
    infos: list[zipfile.ZipInfo], suffixes: frozenset[str], limits: ZipLimits
) -> list[tuple[zipfile.ZipInfo, str]]:
    planned: list[tuple[zipfile.ZipInfo, str]] = []
    seen: set[str] = set()
    total = 0
    for info in infos:
        name = _safe_member_name(info.filename)
        if info.flag_bits & _ENCRYPTED_FLAG or stat.S_ISLNK(info.external_attr >> 16):
            raise InvalidDownloadError("ZIP 안에 암호화되었거나 링크인 항목이 있어 거부했습니다.")
        if info.file_size > limits.max_member_bytes:
            raise InvalidDownloadError(
                f"ZIP 안의 파일 하나가 {_size_text(limits.max_member_bytes)}를 넘어 거부했습니다."
            )
        total += info.file_size
        if total > limits.max_total_bytes:
            raise InvalidDownloadError(
                f"ZIP의 전체 크기가 {_size_text(limits.max_total_bytes)}를 넘어 거부했습니다."
            )
        suffix = PurePosixPath(name).suffix.lower()
        if suffix not in suffixes:
            continue
        normalized = PurePosixPath(name).stem + suffix
        if normalized in seen:
            raise InvalidDownloadError("ZIP 안에 이름이 겹치는 파일이 있어 거부했습니다.")
        seen.add(normalized)
        planned.append((info, normalized))
    return planned


def _copy_member(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path, max_bytes: int
) -> None:
    written = 0
    try:
        with archive.open(info) as source, target.open("xb") as sink:
            while chunk := source.read(_CHUNK):
                written += len(chunk)
                if written > max_bytes:
                    raise InvalidDownloadError("ZIP 안의 파일이 선언한 크기보다 커서 거부했습니다.")
                sink.write(chunk)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, zlib.error, EOFError) as exc:
        raise InvalidDownloadError(
            "ZIP 안의 파일을 풀 수 없어 거부했습니다(손상 또는 지원하지 않는 형식)."
        ) from exc
    if written != info.file_size:
        raise InvalidDownloadError("ZIP 안의 파일 크기가 선언과 달라 거부했습니다.")


# --- 요청 기록 ---------------------------------------------------------------------------------


class DownloadRecord(BaseModel):
    """실제로 요청해서 받은 파일 하나의 기록. 수집이 끊겨도 출처를 잃지 않으려고 바로 남긴다."""

    model_config = ConfigDict(extra="forbid")

    path: str
    url: str
    retrieved_at: datetime
    sha256: str
    size_bytes: int


def append_download_log(folder: Path, record: DownloadRecord) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / DOWNLOAD_LOG_NAME).open("a", encoding="utf-8") as log:
        log.write(record.model_dump_json() + "\n")


def load_download_log(folder: Path) -> dict[str, list[DownloadRecord]]:
    """경로별 기록(오래된 것부터). 읽을 수 없는 줄은 건너뛴다. 기록이 없으면 비어 있다."""
    records: dict[str, list[DownloadRecord]] = {}
    try:
        text = (folder / DOWNLOAD_LOG_NAME).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return records
    for line in text.splitlines():
        try:
            record = DownloadRecord.model_validate(json.loads(line))
        except (ValueError, ValidationError):
            continue
        records.setdefault(record.path, []).append(record)
    return records


def describe_source_file(
    folder: Path,
    relative: str,
    *,
    url: str | None,
    log: dict[str, list[DownloadRecord]],
    role: FileRole = "source",
) -> ManifestFile:
    """받아 둔 원본 파일의 해시와 출처. 요청 기록과 해시가 맞으면 downloaded, 아니면 inherited."""
    target = folder.joinpath(*PurePosixPath(relative).parts)
    digest = sha256_of(target)
    size = target.stat().st_size
    for record in reversed(log.get(relative, [])):
        if record.sha256 == digest:
            return ManifestFile(
                path=relative,
                role=role,
                sha256=digest,
                size_bytes=size,
                url=record.url,
                retrieved_at=record.retrieved_at,
                origin="downloaded",
            )
    modified = datetime.fromtimestamp(target.stat().st_mtime, tz=UTC).replace(microsecond=0)
    return ManifestFile(
        path=relative,
        role=role,
        sha256=digest,
        size_bytes=size,
        url=url,
        retrieved_at=modified,
        origin="inherited",
    )


def describe_output_file(folder: Path, relative: str) -> ManifestFile:
    target = folder.joinpath(*PurePosixPath(relative).parts)
    return ManifestFile(
        path=relative,
        role="derived",
        sha256=sha256_of(target),
        size_bytes=target.stat().st_size,
        url=None,
        retrieved_at=None,
        origin=None,
    )
