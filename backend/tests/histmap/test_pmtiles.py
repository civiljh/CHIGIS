import gzip
import random

import pytest

from chigis.histmap import pmtiles
from tests.histmap import reader

BOUNDS = (129.0, 35.67, 129.51, 36.0)


@pytest.mark.parametrize(
    ("zxy", "expected"),
    [
        ((0, 0, 0), 0),
        ((1, 0, 0), 1),
        ((1, 0, 1), 2),
        ((1, 1, 1), 3),
        ((1, 1, 0), 4),
        ((2, 0, 0), 5),
        ((12, 3423, 1763), 19078479),
    ],
)
def test_tile_ids_follow_the_hilbert_order_of_the_specification(
    zxy: tuple[int, int, int], expected: int
) -> None:
    assert pmtiles.tile_id(*zxy) == expected


def test_a_tile_outside_its_zoom_is_refused() -> None:
    with pytest.raises(ValueError, match="줌 1"):
        pmtiles.tile_id(1, 2, 0)


def sample_tiles() -> dict[tuple[int, int, int], bytes]:
    rng = random.Random(3)  # noqa: S311  # 시험 자료를 같은 값으로 만든다
    keys = [
        (z, x, y)
        for z in (9, 10, 11)
        for x in range(439 << (z - 9), (439 << (z - 9)) + 6)
        for y in range(201 << (z - 9), (201 << (z - 9)) + 5)
    ]
    rng.shuffle(keys)
    return {key: bytes(rng.randrange(256) for _ in range(rng.randrange(1, 300))) for key in keys}


def test_every_tile_reads_back_with_a_separate_reader() -> None:
    tiles = sample_tiles()

    archive = reader.read(pmtiles.pack(tiles, bounds=BOUNDS, metadata={"name": "시험"}))

    assert archive.tiles == tiles
    assert archive.metadata == {"name": "시험"}
    header = archive.header
    assert (header["min_zoom"], header["max_zoom"], header["center_zoom"]) == (9, 11, 9)
    assert (header["tile_type"], header["tile_compression"], header["clustered"]) == (4, 1, 1)
    assert header["internal_compression"] == 2
    assert (header["min_lon_e7"], header["max_lat_e7"]) == (1_290_000_000, 360_000_000)
    assert header["root_offset"] == 127
    assert header["root_offset"] + header["root_length"] <= pmtiles.ROOT_LIMIT
    assert header["leaf_length"] == 0


def test_the_same_tiles_make_the_same_bytes() -> None:
    tiles = sample_tiles()
    reordered = dict(sorted(tiles.items(), reverse=True))

    first = pmtiles.pack(tiles, bounds=BOUNDS, metadata={"b": "2", "a": "1"})
    second = pmtiles.pack(reordered, bounds=BOUNDS, metadata={"a": "1", "b": "2"})

    assert first == second
    start, length = reader.read(first).header["root_offset"], 10
    assert first[start : start + 4] == b"\x1f\x8b\x08\x00"  # gzip, 선택 필드 없음
    assert first[start + 4 : start + length - 2] == b"\x00\x00\x00\x00"  # 시각 0
    assert gzip.decompress(first[start : start + reader.read(first).header["root_length"]])


def test_a_root_directory_too_large_for_the_first_request_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pmtiles, "ROOT_LIMIT", 200)

    with pytest.raises(ValueError, match="200바이트"):
        pmtiles.pack(sample_tiles(), bounds=BOUNDS, metadata={})


def test_no_tiles_is_an_error() -> None:
    with pytest.raises(ValueError, match="타일이 없습니다"):
        pmtiles.pack({}, bounds=BOUNDS, metadata={})
