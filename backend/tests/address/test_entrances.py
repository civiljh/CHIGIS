"""공식 출입구 좌표 파일. 지어낸 표본이며 실제 파일의 형식은 확인하지 못했다."""

import hashlib
from pathlib import Path

import pytest
from shapely.geometry import box

from chigis.address.entrances import EntranceError, read_entrances
from chigis.address.records import Key
from tests.data_support import patch_declared_size, zip_bytes

CITY = box(1_100_000, 1_700_000, 1_200_000, 1_800_000)


def line(
    main: int,
    x: str = "1150000.0",
    y: str = "1750000.0",
    *,
    road: str = "471300000001",
    serial: int = 1,
    sub: int = 0,
    underground: int = 0,
) -> str:
    cells = [
        road[:5], str(serial), "4713010100", "경상북도", "경주시", "가상동", road, "시험로",
        str(underground), str(main), str(sub), "", "38000", "", "0", "", x, y,
    ]  # fmt: skip
    return "|".join(cells)


def write(tmp_path: Path, lines: list[str], name: str = "entrc_gyeongbuk.txt") -> Path:
    path = tmp_path / name
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("cp949"))
    return path


def read(path: Path, min_rows: int = 1) -> object:
    return read_entrances(path, CITY, min_rows=min_rows)


def test_entrances_of_gyeongju_addresses(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        [
            line(1, serial=7, x="1150007.0"),
            line(1, serial=3, x="1150003.0"),
            line(2, x="", y=""),
            line(3, road="111100000001"),  # 다른 시
            line(4, sub=2, underground=1),
        ],
    )

    found = read_entrances(path, CITY, min_rows=1)

    assert set(found.positions) == {
        Key("471300000001", 0, 1, 0),
        Key("471300000001", 1, 4, 2),
    }
    assert tuple(found.positions[Key("471300000001", 0, 1, 0)]) == (1150003.0, 1750000.0)
    assert found.withheld == {Key("471300000001", 0, 2, 0)}
    assert (found.rows, found.outside) == (4, 0)
    assert found.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_smallest_serial_decides_even_without_coordinates(tmp_path: Path) -> None:
    path = write(tmp_path, [line(1, serial=5), line(1, serial=2, x="", y="")])

    found = read_entrances(path, CITY, min_rows=1)

    assert (found.positions, found.withheld) == ({}, {Key("471300000001", 0, 1, 0)})


def test_a_zip_is_read_from_the_member(tmp_path: Path) -> None:
    content = (line(1) + "\r\n").encode("cp949")
    path = tmp_path / "entrance.zip"
    path.write_bytes(zip_bytes({"위치/entrc_gyeongbuk.txt": content, "entrc_seoul.txt": b"x"}))

    found = read_entrances(path, CITY, min_rows=1)

    assert set(found.positions) == {Key("471300000001", 0, 1, 0)}
    assert found.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (zip_bytes({"다른파일.txt": b"x"}), "하나 있어야"),
        (b"PK\x05\x06" + b"\x00" * 18, "하나 있어야"),
        (patch_declared_size(zip_bytes({"entrc_gyeongbuk.txt": b"x" * 9}), 2**31), "크기"),
    ],
)
def test_a_wrong_zip_is_refused(tmp_path: Path, content: bytes, reason: str) -> None:
    path = tmp_path / "entrance.zip"
    path.write_bytes(content)

    with pytest.raises(EntranceError, match=reason):
        read(path)


@pytest.mark.parametrize(
    ("lines", "reason"),
    [
        (["a|b|c"], "18개가 아닙니다"),
        ([line(1), line(2) + "|extra"], "2번째 줄의 열이 18개가 아닙니다"),
        ([line(1, x="abc")], "좌표가 숫자가 아닙니다"),
        ([line(1, x="inf")], "좌표가 숫자가 아닙니다"),
        ([line(1, serial=1).replace("|0|1|0|", "|0|x|0|")], "번호 형식"),
        ([line(1, x="1.0", y="1.0"), line(2)], "범위 밖"),
    ],
)
def test_an_unexpected_file_stops_with_the_reason(
    tmp_path: Path, lines: list[str], reason: str
) -> None:
    with pytest.raises(EntranceError, match=reason):
        read(write(tmp_path, lines))


def test_swapped_coordinates_are_refused(tmp_path: Path) -> None:
    path = write(tmp_path, [line(n, x="1750000.0", y="1150000.0") for n in range(1, 5)])

    with pytest.raises(EntranceError, match="X·Y의 순서"):
        read(path)


def test_a_few_coordinates_outside_are_left_alone(tmp_path: Path) -> None:
    lines = [line(n) for n in range(1, 200)] + [line(200, x="1.0", y="1.0")]

    found = read_entrances(write(tmp_path, lines), CITY, min_rows=1)

    assert (len(found.positions), found.outside) == (199, 1)


def test_too_few_gyeongju_rows_means_another_file(tmp_path: Path) -> None:
    with pytest.raises(EntranceError, match="경주시 줄이 2개"):
        read(write(tmp_path, [line(1), line(2)]), min_rows=1000)


def test_another_encoding_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "entrc_gyeongbuk.txt"
    path.write_bytes((line(1) + "\n").encode("utf-8"))

    with pytest.raises(EntranceError, match="CP949"):
        read(path)


def test_a_missing_file_is_explained_without_the_path(tmp_path: Path) -> None:
    with pytest.raises(EntranceError) as caught:
        read(tmp_path / "없음.txt")

    assert str(tmp_path) not in str(caught.value)
