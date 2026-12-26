"""잉크, 봉우리, 조각의 이음매. 이음매 시험은 저장소의 가중치로 가짜 그림을 읽는다."""

import numpy as np
import pytest

from chigis.oldmap import reading
from chigis.oldmap.assets import load_assets
from chigis.oldmap.ink import ink, paper
from chigis.oldmap.reading import ReadSettings, read_sheet


def test_paper_is_the_upper_quartile_of_each_block_and_ink_is_relative_to_it() -> None:
    gray = np.full((128, 192), 200, dtype=np.uint8)
    gray[10:14, 10:14] = 76

    light = paper(gray)
    dark = ink(gray, light, 0, 0, 128, 192)

    assert light.shape == (2, 3)
    assert light == pytest.approx(200)
    assert dark[12, 12] == pytest.approx((200 - 76) / (200 * 0.62))
    assert dark[0, 0] == 0


def test_ink_is_zero_outside_the_image_and_where_the_paper_is_black() -> None:
    gray = np.zeros((128, 128), dtype=np.uint8)
    gray[:, 64:] = 200

    part = ink(gray, paper(gray), -32, -32, 192, 192)

    assert np.isfinite(part).all()
    assert not part[:32].any()
    assert not part[:, :32].any()
    assert not part[-32:].any()
    assert not part[:, -32:].any()


def test_paper_refuses_a_picture_smaller_than_two_blocks() -> None:
    with pytest.raises(ValueError, match="너무 작습니다"):
        paper(np.zeros((127, 400), dtype=np.uint8))


def test_peaks_are_local_maxima_moved_toward_the_larger_neighbour() -> None:
    heat = np.zeros((2, 4, 5), dtype=np.float32)
    heat[1, 1, 1:4] = (0.2, 0.9, 0.4)
    heat[0, 3, 4] = 0.05  # 0.1을 넘지 않는다

    found = reading.peaks(heat)

    assert found.shape == (1, 4)
    assert found[0] == pytest.approx([1, (2 + 0.2 / 1.5) * 4 + 1.5, 5.5, 0.9])


@pytest.mark.parametrize(
    ("tile", "margin"), [(1004, 96), (1024, 100), (1024, 40), (192, 96), (1024, 44)]
)
def test_tile_origins_must_stay_on_multiples_of_eight(tile: int, margin: int) -> None:
    with pytest.raises(ValueError, match="조각"):
        ReadSettings(tile, margin)


def test_a_cell_outside_the_picture_is_refused() -> None:
    gray = np.full((128, 128), 200, dtype=np.uint8)

    with pytest.raises(ValueError, match="그림 밖"):
        read_sheet(gray, {}, np.array([[128.0, 3.0]]), ReadSettings())


def _strokes() -> "np.ndarray[tuple[int, int], np.dtype[np.uint8]]":
    rng = np.random.default_rng(4)
    gray = np.full((320, 320), 205, dtype=np.uint8)
    columns, rows = rng.integers(0, 300, (2, 500))
    for x, y, wide in zip(columns, rows, rng.integers(0, 2, 500), strict=True):
        height, width = (12, 2) if wide else (2, 12)
        gray[y : y + height, x : x + width] = 60
    return gray


def test_tile_seams_do_not_change_the_reading() -> None:
    gray = _strokes()
    weights = load_assets().weights
    columns, rows = np.meshgrid(np.arange(3.0, 320, 29), np.arange(5.0, 320, 29))
    pixels = np.column_stack([columns.ravel(), rows.ravel()])
    seen: list[tuple[int, int]] = []

    whole = read_sheet(gray, weights, pixels, ReadSettings(512, 96))
    parts = read_sheet(gray, weights, pixels, ReadSettings(256, 96), lambda *p: seen.append(p))

    assert seen == [(n, 25) for n in range(1, 26)]
    assert len(whole.found) == len(parts.found) > 10
    order = [
        np.lexsort((r.found[:, 1].round(), r.found[:, 2].round(), r.found[:, 0]))
        for r in (whole, parts)
    ]
    assert parts.found[order[1]] == pytest.approx(whole.found[order[0]], abs=1e-3)
    assert parts.middle == pytest.approx(whole.middle, abs=1e-4)
    assert parts.grain == pytest.approx(whole.grain, abs=1e-4)
