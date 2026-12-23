"""PMTiles 3 형식으로 타일을 한 파일에 담는다. 잎 목록 없이 첫 목록만 쓴다.

형식: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md
같은 입력이면 바이트까지 같다(만든 시각을 넣지 않고 gzip의 시각도 0이다).
"""

import gzip
import json
import struct
from collections.abc import Mapping
from typing import Final

ROOT_LIMIT: Final = 16384
"""읽는 쪽이 처음에 받는 크기. 머리말과 첫 목록이 이 안에 있어야 한다."""
HEADER_SIZE: Final = 127
_HEADER: Final = struct.Struct("<7sB8Q3Q6B2i2iB2i")
_MAGIC: Final = b"PMTiles"
_VERSION: Final = 3
_GZIP: Final = 2
_UNCOMPRESSED: Final = 1
_WEBP: Final = 4
_COORDINATE_SCALE: Final = 10_000_000

TileKey = tuple[int, int, int]
"""(z, x, y)."""
Bounds = tuple[float, float, float, float]
"""(west, south, east, north), 도."""


def tile_id(z: int, x: int, y: int) -> int:
    """앞선 줌의 타일 수에 이 줌의 힐베르트 순서를 더한 번호."""
    size = 1 << z
    if not (0 <= x < size and 0 <= y < size):
        raise ValueError(f"줌 {z}에 없는 타일입니다: ({x}, {y})")
    index = 0
    side = size >> 1
    while side > 0:
        right = 1 if x & side else 0
        lower = 1 if y & side else 0
        index += side * side * ((3 * right) ^ lower)
        if not lower:
            if right:
                x = side - 1 - x
                y = side - 1 - y
            x, y = y, x
        x &= side - 1
        y &= side - 1
        side >>= 1
    return ((1 << 2 * z) - 1) // 3 + index


def _varint(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _directory(entries: list[tuple[int, int, int]]) -> bytes:
    """(번호, 위치, 길이) 목록을 직렬화해 gzip으로 누른다. 타일마다 항목 하나(run_length 1)다."""
    out = bytearray(_varint(len(entries)))
    previous = 0
    for number, _, _ in entries:
        out += _varint(number - previous)
        previous = number
    out += _varint(1) * len(entries)
    for _, _, length in entries:
        out += _varint(length)
    following = -1
    for _, offset, length in entries:
        out += _varint(0 if offset == following else offset + 1)
        following = offset + length
    return gzip.compress(bytes(out), compresslevel=9, mtime=0)


def _degrees(value: float) -> int:
    return round(value * _COORDINATE_SCALE)


def pack(tiles: Mapping[TileKey, bytes], *, bounds: Bounds, metadata: Mapping[str, str]) -> bytes:
    """WebP 타일들을 PMTiles 파일 내용으로 만든다. 타일 자료는 번호 순서로 이어 놓는다."""
    if not tiles:
        raise ValueError("담을 타일이 없습니다.")
    ordered = sorted((tile_id(*key), key) for key in tiles)
    entries: list[tuple[int, int, int]] = []
    offset = 0
    for number, key in ordered:
        entries.append((number, offset, len(tiles[key])))
        offset += len(tiles[key])
    root = _directory(entries)
    if HEADER_SIZE + len(root) > ROOT_LIMIT:
        raise ValueError(f"머리말과 첫 목록이 {ROOT_LIMIT}바이트를 넘습니다.")
    described = gzip.compress(
        json.dumps(dict(metadata), ensure_ascii=False, sort_keys=True).encode("utf-8"),
        compresslevel=9,
        mtime=0,
    )
    zooms = [key[0] for key in tiles]
    west, south, east, north = bounds
    metadata_at = HEADER_SIZE + len(root)
    data_at = metadata_at + len(described)
    header = _HEADER.pack(
        _MAGIC,
        _VERSION,
        HEADER_SIZE,
        len(root),
        metadata_at,
        len(described),
        data_at,
        0,  # 잎 목록 없음
        data_at,
        offset,
        len(entries),
        len(entries),
        len(entries),
        1,  # 타일 자료가 번호 순서로 놓여 있다
        _GZIP,
        _UNCOMPRESSED,
        _WEBP,
        min(zooms),
        max(zooms),
        _degrees(west),
        _degrees(south),
        _degrees(east),
        _degrees(north),
        min(zooms),
        _degrees((west + east) / 2),
        _degrees((south + north) / 2),
    )
    return b"".join([header, root, described, *(tiles[key] for _, key in ordered)])
