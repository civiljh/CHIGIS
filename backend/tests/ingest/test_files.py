import os
import stat
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.files import (
    DOWNLOAD_LOG_NAME,
    DownloadRecord,
    ZipLimits,
    append_download_log,
    describe_source_file,
    extract_zip,
    load_download_log,
    part_path,
    remove_part_files,
    write_bytes_atomic,
)
from tests.data_support import patch_declared_size, zip_bytes

SUFFIXES = frozenset({".shp", ".dbf"})


def write_zip(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "in.zip"
    path.write_bytes(data)
    return path


def extract(tmp_path: Path, data: bytes, **options: object) -> dict[str, Path]:
    destination = tmp_path / "out"
    destination.mkdir(exist_ok=True)
    return extract_zip(
        write_zip(tmp_path, data),
        destination,
        suffixes=SUFFIXES,
        encoding="cp949",
        **options,  # type: ignore[arg-type]
    )


def test_part_path_appends_suffix() -> None:
    assert part_path(Path("a") / "b.zip").name == "b.zip.part"


def test_write_bytes_atomic_replaces_and_leaves_no_part(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "x.json"
    write_bytes_atomic(target, b"1")
    write_bytes_atomic(target, b"2")

    assert target.read_bytes() == b"2"
    assert [p.name for p in target.parent.iterdir()] == ["x.json"]


def test_write_bytes_atomic_cleans_up_when_rename_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(source: object, destination: object) -> None:
        raise OSError("시험용 실패")

    monkeypatch.setattr(os, "replace", broken)
    target = tmp_path / "x.json"

    with pytest.raises(OSError, match="시험용"):
        write_bytes_atomic(target, b"1")

    assert list(tmp_path.iterdir()) == []


def test_remove_part_files_only_removes_partial_downloads(tmp_path: Path) -> None:
    (tmp_path / "detail").mkdir()
    keep = [tmp_path / "a.xml", tmp_path / "detail" / "b.xml", tmp_path / "c.xml.invalid"]
    drop = [
        tmp_path / "a.xml.part",
        tmp_path / "detail" / "b.xml.part",
        tmp_path / "boundary.part.gpkg",
        tmp_path / "boundary.part.gpkg-journal",
    ]
    keep.append(tmp_path / "boundary.gpkg")
    for path in [*keep, *drop]:
        path.write_bytes(b"x")

    removed = remove_part_files(tmp_path)

    assert sorted(removed) == sorted(drop)
    assert all(path.exists() for path in keep)
    assert not any(path.exists() for path in drop)


def test_extract_returns_cp949_names_and_lowercase_suffixes(tmp_path: Path) -> None:
    data = zip_bytes({"국가지정유산.SHP": b"s", "국가지정유산.dbf": b"d", "읽어보기.txt": b"t"})

    extracted = extract(tmp_path, data)

    assert sorted(extracted) == ["국가지정유산.dbf", "국가지정유산.shp"]
    assert extracted["국가지정유산.shp"].read_bytes() == b"s"
    assert not (tmp_path / "out" / "읽어보기.txt").exists()


def test_extract_uses_the_given_encoding_for_names(tmp_path: Path) -> None:
    data = zip_bytes({"국가지정유산.shp": b"s"})
    destination = tmp_path / "out"
    destination.mkdir()

    wrong = extract_zip(
        write_zip(tmp_path, data), destination, suffixes=frozenset({".shp"}), encoding="cp437"
    )

    assert "국가지정유산.shp" not in wrong


@pytest.mark.parametrize(
    "name",
    [
        "../evil.shp",
        "/abs.shp",
        "sub/inner.shp",
        "..\\evil.shp",
        "C:evil.shp",
        ".hidden.shp",
        "bad\x01name.shp",
        "",
    ],
)
def test_unsafe_member_names_are_rejected_and_nothing_is_written(tmp_path: Path, name: str) -> None:
    data = zip_bytes({"ok.shp": b"s", name: b"x"}, cp949_names=False)

    with pytest.raises(InvalidDownloadError):
        extract(tmp_path, data)

    assert list((tmp_path / "out").iterdir()) == []
    assert not (tmp_path / "evil.shp").exists()
    assert not (tmp_path.parent / "evil.shp").exists()


def test_member_larger_than_limit_is_rejected(tmp_path: Path) -> None:
    data = zip_bytes({"a.shp": b"0" * 5000})

    with pytest.raises(InvalidDownloadError, match="넘어"):
        extract(tmp_path, data, limits=ZipLimits(max_member_bytes=1000))


def test_total_size_over_limit_is_rejected(tmp_path: Path) -> None:
    data = zip_bytes({"a.shp": b"0" * 600, "b.dbf": b"0" * 600})

    with pytest.raises(InvalidDownloadError, match="전체 크기"):
        extract(tmp_path, data, limits=ZipLimits(max_member_bytes=1000, max_total_bytes=1000))


def test_too_many_members_are_rejected(tmp_path: Path) -> None:
    data = zip_bytes({f"f{n}.shp": b"x" for n in range(5)})

    with pytest.raises(InvalidDownloadError, match="개를 넘어"):
        extract(tmp_path, data, limits=ZipLimits(max_members=3))


def test_highly_compressed_member_is_judged_by_its_uncompressed_size(tmp_path: Path) -> None:
    data = zip_bytes({"bomb.shp": b"0" * 3_000_000})

    assert len(data) < 10_000
    with pytest.raises(InvalidDownloadError):
        extract(tmp_path, data, limits=ZipLimits(max_member_bytes=1_000_000))


def test_declared_size_that_lies_is_rejected(tmp_path: Path) -> None:
    data = patch_declared_size(zip_bytes({"a.shp": b"0123456789" * 100}), 10)

    with pytest.raises(InvalidDownloadError):
        extract(tmp_path, data)


def test_names_that_collide_after_lowercasing_are_rejected(tmp_path: Path) -> None:
    data = zip_bytes({"a.SHP": b"1", "a.shp": b"2"})

    with pytest.raises(InvalidDownloadError, match="겹치는"):
        extract(tmp_path, data)


def test_encrypted_member_is_rejected(tmp_path: Path) -> None:
    data = bytearray(zip_bytes({"a.shp": b"secret"}))
    for signature in (b"PK\x03\x04", b"PK\x01\x02"):
        offset = 6 if signature == b"PK\x03\x04" else 8
        position = data.index(signature)
        data[position + offset] |= 0x1

    with pytest.raises(InvalidDownloadError, match="암호화"):
        extract(tmp_path, bytes(data))


def test_symlink_member_is_rejected(tmp_path: Path) -> None:
    path = write_zip(tmp_path, b"")
    with zipfile.ZipFile(path, "w") as archive:
        link = zipfile.ZipInfo("link.shp")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, "/etc/passwd")
    destination = tmp_path / "out"
    destination.mkdir()

    with pytest.raises(InvalidDownloadError, match="링크"):
        extract_zip(path, destination, suffixes=SUFFIXES, encoding="cp949")


@pytest.mark.parametrize("payload", [b"", b"<html>blocked</html>", b"PK\x03\x04truncated"])
def test_non_zip_input_is_rejected(tmp_path: Path, payload: bytes) -> None:
    with pytest.raises(InvalidDownloadError, match="ZIP"):
        extract(tmp_path, payload)


def test_download_log_round_trip_and_tolerates_bad_lines(tmp_path: Path) -> None:
    when = datetime(2026, 12, 19, 3, 0, tzinfo=UTC)
    record = DownloadRecord(
        path="detail/a.xml",
        url="https://example.invalid/a",
        retrieved_at=when,
        sha256="0" * 64,
        size_bytes=3,
    )
    append_download_log(tmp_path, record)
    with (tmp_path / DOWNLOAD_LOG_NAME).open("a", encoding="utf-8") as log:
        log.write('깨진 줄\n{"path": 1}\n')
    append_download_log(tmp_path, record.model_copy(update={"size_bytes": 4}))

    loaded = load_download_log(tmp_path)

    assert [entry.size_bytes for entry in loaded["detail/a.xml"]] == [3, 4]
    assert load_download_log(tmp_path / "nowhere") == {}


def test_describe_source_file_marks_unlogged_files_as_inherited(tmp_path: Path) -> None:
    (tmp_path / "detail").mkdir()
    logged = tmp_path / "detail" / "a.xml"
    unlogged = tmp_path / "detail" / "b.xml"
    logged.write_bytes(b"abc")
    unlogged.write_bytes(b"xyz")
    os.utime(unlogged, (1_766_000_000, 1_766_000_000))
    when = datetime(2026, 12, 19, 3, 0, tzinfo=UTC)
    import hashlib

    append_download_log(
        tmp_path,
        DownloadRecord(
            path="detail/a.xml",
            url="https://example.invalid/a",
            retrieved_at=when,
            sha256=hashlib.sha256(b"abc").hexdigest(),
            size_bytes=3,
        ),
    )
    log = load_download_log(tmp_path)

    first = describe_source_file(tmp_path, "detail/a.xml", url="https://example.invalid/x", log=log)
    second = describe_source_file(
        tmp_path, "detail/b.xml", url="https://example.invalid/b", log=log
    )

    assert (first.origin, first.retrieved_at, first.url) == (
        "downloaded",
        when,
        "https://example.invalid/a",
    )
    assert (second.origin, second.url) == ("inherited", "https://example.invalid/b")
    assert second.retrieved_at == datetime.fromtimestamp(1_766_000_000, tz=UTC)


def test_logged_file_whose_content_changed_is_not_claimed_as_downloaded(tmp_path: Path) -> None:
    target = tmp_path / "a.xml"
    target.write_bytes(b"changed")
    when = datetime(2026, 12, 19, 3, 0, tzinfo=UTC)
    append_download_log(
        tmp_path,
        DownloadRecord(
            path="a.xml",
            url="https://example.invalid/a",
            retrieved_at=when,
            sha256="1" * 64,
            size_bytes=7,
        ),
    )

    entry = describe_source_file(tmp_path, "a.xml", url=None, log=load_download_log(tmp_path))

    assert entry.origin == "inherited"
