"""저장소에 함께 둔 자료. 읽기 전에 SHA-256을 확인한다."""

import hashlib
import shutil
from pathlib import Path

import pytest

from chigis.oldmap import assets
from chigis.oldmap.codes import CLASSES, KINDS
from chigis.oldmap.errors import OldmapError


def test_the_packaged_files_load() -> None:
    loaded = assets.load_assets()

    assert 350_000 < loaded.parameters < 370_000
    assert loaded.classifier.coef.shape == (len(CLASSES), 256 + 25 + 4 + 6)
    assert loaded.classifier.levels == (0.5, 0.7)
    labels = loaded.labels
    assert (len(labels.test_cells), len(labels.train_cells), len(labels.windows)) == (200, 300, 48)
    assert (labels.training_cells, labels.window_half_px) == (600, 120)
    ids = [c.cell_id for c in (*labels.test_cells, *labels.train_cells)]
    assert len(set(ids)) == 500
    assert all(c.terrain_only is not None for c in labels.test_cells)
    assert {m.kind for w in labels.windows for m in w.marks} <= {None, *KINDS}


def test_the_labels_file_says_who_read_it() -> None:
    text = (assets.ASSET_DIR / assets.LABELS_NAME).read_text(encoding="utf-8")

    assert "AI(Claude)" in text[:200]
    assert "검수를 받지 않았다" in text[:200]


def _copy(folder: Path) -> Path:
    shutil.copytree(assets.ASSET_DIR, folder)
    return folder


@pytest.mark.parametrize("name", list(assets.HASHES))
def test_a_changed_file_is_refused(name: str, tmp_path: Path) -> None:
    folder = _copy(tmp_path / "assets")
    path = folder / name
    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(OldmapError, match=f"{name}의 SHA-256"):
        assets.load_assets(folder)


def test_a_missing_file_is_named(tmp_path: Path) -> None:
    with pytest.raises(OldmapError, match=r"symbols\.npz을 읽을 수 없습니다"):
        assets.load_assets(tmp_path)


@pytest.mark.parametrize("name", list(assets.HASHES))
def test_a_broken_file_with_the_recorded_hash_is_still_refused(name: str, tmp_path: Path) -> None:
    folder = _copy(tmp_path / "assets")
    (folder / name).write_bytes(b"broken")
    hashes = assets.HASHES | {name: hashlib.sha256(b"broken").hexdigest()}

    with pytest.raises(OldmapError, match=f"{name}의 형식"):
        assets.load_assets(folder, hashes)


def test_marks_repeat_by_their_count() -> None:
    marks = assets.parse_marks("A2p C3n2 F6? B1t")

    assert [(m.column, m.row, m.kind, m.unsure) for m in marks] == [
        (0, 1, "paddy", False),
        (2, 2, "pine", False),
        (2, 2, "pine", False),
        (5, 5, None, True),
        (1, 0, "trig", False),
    ]


def test_an_unknown_mark_is_refused() -> None:
    with pytest.raises(OldmapError, match="G1p"):
        assets.parse_marks("A1p G1p")
