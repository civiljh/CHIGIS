"""공식 출입구 좌표(행정안전부 위치정보요약DB의 `entrc_gyeongbuk.txt`)를 읽는다.

사용자가 신청해 받은 파일이 있을 때만 쓴다. 구분자 `|`, CP949, 18열, EPSG:5179(X가 동쪽)로 알고
읽으며, 다르게 보이면 까닭을 알리고 멈춘다. 좌표를 공개하지 않는 건물은 좌표 칸이 비어 있고,
추정해 채우지 않는다. 파일은 읽기만 한다. 실제 파일로는 확인하지 못했고 지어낸 표본으로만 시험했다.
"""

import hashlib
import zipfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Final

import numpy as np
from shapely.geometry.base import BaseGeometry

from chigis.address.records import Key
from chigis.address.roads import FloatArray

MEMBER_NAME: Final = "entrc_gyeongbuk.txt"
COLUMNS: Final = 18
MIN_ROWS: Final = 1000
"""경주시 줄이 이보다 적으면 다른 파일로 본다."""
MIN_INSIDE: Final = 0.99
"""좌표가 있는 줄 가운데 경주시 범위 안인 비율이 이보다 낮으면 좌표계나 순서가 다른 것으로 본다."""
MAX_BYTES: Final = 1024 * 1024 * 1024
_MAX_LINE: Final = 64 * 1024
_CITY: Final = "47130"


class EntranceError(Exception):
    """공식 파일을 쓸 수 없다. 메시지는 사용자에게 보여 줄 수 있는 한국어이며 내용을 담지 않는다."""


@dataclass(frozen=True)
class Entrances:
    positions: dict[Key, FloatArray]
    """출입구 좌표가 있는 주소(EPSG:5179)."""
    withheld: set[Key]
    """좌표를 공개하지 않는 주소."""
    outside: int
    """좌표가 경주시 범위 밖이라 쓰지 않은 주소 수."""
    rows: int
    sha256: str
    """받은 파일(ZIP이면 ZIP)의 SHA-256."""


@dataclass(frozen=True)
class _Entrance:
    serial: int
    xy: tuple[float, float] | None


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _member(archive: zipfile.ZipFile) -> zipfile.ZipInfo:
    found = [
        info for info in archive.infolist() if PurePosixPath(info.filename).name == MEMBER_NAME
    ]
    if len(found) != 1:
        raise EntranceError(f"ZIP 안에 {MEMBER_NAME}이 하나 있어야 합니다(지금 {len(found)}개).")
    info = found[0]
    if info.flag_bits & 0x1:
        raise EntranceError("암호가 걸린 ZIP은 읽을 수 없습니다.")
    if info.file_size > MAX_BYTES:
        raise EntranceError("파일이 허용 크기보다 큽니다.")
    return info


def _lines(stream: IO[bytes]) -> Iterator[str]:
    size = 0
    number = 0
    while raw := stream.readline(_MAX_LINE):
        number += 1
        size += len(raw)
        if size > MAX_BYTES or (len(raw) == _MAX_LINE and not raw.endswith(b"\n")):
            raise EntranceError("파일이나 한 줄이 허용 크기보다 큽니다.")
        try:
            line = raw.decode("cp949").rstrip("\r\n")
        except UnicodeDecodeError:
            raise EntranceError(f"{number}번째 줄을 CP949로 읽을 수 없습니다.") from None
        if line:
            yield line


def _integer(text: str, number: int) -> int:
    if not (text.isascii() and text.isdigit() and len(text) <= 12):
        raise EntranceError(f"{number}번째 경주시 줄의 번호 형식이 올바르지 않습니다.")
    return int(text)


def _coordinates(east: str, north: str, number: int) -> tuple[float, float] | None:
    if not east.strip() and not north.strip():
        return None
    try:
        xy = float(east), float(north)
    except ValueError:
        raise EntranceError(f"{number}번째 경주시 줄의 좌표가 숫자가 아닙니다.") from None
    if not all(np.isfinite(xy)):
        raise EntranceError(f"{number}번째 경주시 줄의 좌표가 숫자가 아닙니다.")
    return xy


def _rows(stream: IO[bytes]) -> Iterator[tuple[Key, _Entrance]]:
    """경주시 줄의 (주소 키, 출입구). 열의 수는 모든 줄을 확인한다."""
    number = 0
    for total, line in enumerate(_lines(stream), start=1):
        cells = line.split("|")
        if len(cells) != COLUMNS:
            raise EntranceError(
                f"{total}번째 줄의 열이 {COLUMNS}개가 아닙니다({len(cells)}개). "
                "파일의 형식이 알고 있는 것과 다릅니다."
            )
        road_code = cells[6]
        if road_code[:5] != _CITY:
            continue
        number += 1
        key = Key(
            road_code,
            _integer(cells[8], number),
            _integer(cells[9], number),
            _integer(cells[10], number),
        )
        serial = _integer(cells[1], number)
        yield key, _Entrance(serial, _coordinates(cells[16], cells[17], number))


def _collect(stream: IO[bytes]) -> tuple[dict[Key, _Entrance], int]:
    """주소마다 일련번호가 가장 작은 출입구와, 경주시 줄의 수."""
    chosen: dict[Key, _Entrance] = {}
    count = 0
    for key, entrance in _rows(stream):
        count += 1
        if key not in chosen or entrance.serial < chosen[key].serial:
            chosen[key] = entrance
    return chosen, count


def _read(path: Path) -> tuple[dict[Key, _Entrance], int]:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive, archive.open(_member(archive)) as stream:
            return _collect(stream)
    with path.open("rb") as stream:
        return _collect(stream)


def read_entrances(path: Path, city: BaseGeometry, *, min_rows: int = MIN_ROWS) -> Entrances:
    """`city`는 EPSG:5179의 경주시 경계이며 그 범위(네모)로 좌표를 확인한다."""
    try:
        chosen, rows = _read(path)
        digest = _digest(path)
    except OSError as error:
        reason = error.strerror or type(error).__name__
        raise EntranceError(f"파일을 읽을 수 없습니다({reason}).") from None
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as error:
        raise EntranceError(f"ZIP을 풀 수 없습니다({type(error).__name__}).") from None
    if rows < min_rows:
        raise EntranceError(
            f"경주시 줄이 {rows:,}개입니다. {min_rows:,}개보다 적으면 다른 파일로 봅니다."
        )
    west, south, east, north = city.bounds
    positions: dict[Key, FloatArray] = {}
    withheld: set[Key] = set()
    outside = 0
    for key, entrance in chosen.items():
        if entrance.xy is None:
            withheld.add(key)
        elif west <= entrance.xy[0] <= east and south <= entrance.xy[1] <= north:
            positions[key] = np.array(entrance.xy)
        else:
            outside += 1
    with_xy = len(positions) + outside
    if with_xy and len(positions) / with_xy < MIN_INSIDE:
        raise EntranceError(
            f"좌표의 {100 * outside / with_xy:.1f}%가 경주시 범위 밖입니다. "
            "좌표계(EPSG:5179)나 X·Y의 순서가 다를 수 있어 쓰지 않습니다."
        )
    return Entrances(positions, withheld, outside, rows, digest)
