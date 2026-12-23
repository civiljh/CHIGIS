"""시험용 PMTiles 3 읽기. 만드는 코드(`chigis.histmap.pmtiles`) 없이 형식 설명대로 따로 짠다."""

import gzip
import json
import struct
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Archive:
    header: dict[str, int]
    metadata: dict[str, Any]
    tiles: dict[tuple[int, int, int], bytes]


_FIELDS = (
    "root_offset",
    "root_length",
    "metadata_offset",
    "metadata_length",
    "leaf_offset",
    "leaf_length",
    "data_offset",
    "data_length",
    "addressed",
    "entries",
    "contents",
)


def _header(data: bytes) -> dict[str, int]:
    assert data[:7] == b"PMTiles"
    assert data[7] == 3
    header = dict(zip(_FIELDS, struct.unpack_from("<11Q", data, 8), strict=True))
    names = ("clustered", "internal_compression", "tile_compression", "tile_type")
    header |= dict(zip(names, data[96:100], strict=True))
    header["min_zoom"], header["max_zoom"] = data[100], data[101]
    bounds = ("min_lon_e7", "min_lat_e7", "max_lon_e7", "max_lat_e7")
    header |= dict(zip(bounds, struct.unpack_from("<4i", data, 102), strict=True))
    header["center_zoom"] = data[118]
    header["center_lon_e7"], header["center_lat_e7"] = struct.unpack_from("<2i", data, 119)
    return header


def _varints(data: bytes) -> list[int]:
    values, value, shift = [], 0, 0
    for byte in data:
        value |= (byte & 0x7F) << shift
        if byte & 0x80:
            shift += 7
        else:
            values.append(value)
            value, shift = 0, 0
    return values


def _zxy(tile_id: int) -> tuple[int, int, int]:
    z, first = 0, 0
    while tile_id >= first + 4**z:
        first += 4**z
        z += 1
    position, x, y, side = tile_id - first, 0, 0, 1
    while side < 2**z:
        right = 1 & (position // 2)
        lower = 1 & (position ^ right)
        if lower == 0:
            if right == 1:
                x, y = side - 1 - x, side - 1 - y
            x, y = y, x
        x += side * right
        y += side * lower
        position //= 4
        side *= 2
    return z, x, y


def read(data: bytes) -> Archive:
    header = _header(data)
    start, length = header["root_offset"], header["root_length"]
    numbers = _varints(gzip.decompress(data[start : start + length]))
    count = numbers[0]
    deltas = numbers[1 : 1 + count]
    runs = numbers[1 + count : 1 + 2 * count]
    lengths = numbers[1 + 2 * count : 1 + 3 * count]
    offsets = numbers[1 + 3 * count : 1 + 4 * count]
    assert len(numbers) == 1 + 4 * count
    assert set(runs) == {1}
    tiles: dict[tuple[int, int, int], bytes] = {}
    tile_id, position = 0, 0
    for index in range(count):
        tile_id += deltas[index]
        if offsets[index] == 0:
            assert index > 0
            position += lengths[index - 1]
        else:
            position = offsets[index] - 1
        begin = header["data_offset"] + position
        tiles[_zxy(tile_id)] = data[begin : begin + lengths[index]]
    assert len(tiles) == count == header["entries"] == header["addressed"] == header["contents"]
    begin, size = header["metadata_offset"], header["metadata_length"]
    metadata = json.loads(gzip.decompress(data[begin : begin + size]))
    return Archive(header, metadata, tiles)
