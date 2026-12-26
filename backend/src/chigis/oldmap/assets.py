"""꾸러미에 담긴 기호 신경망·칸 분류기·AI가 읽은 라벨. 읽기 전에 SHA-256을 코드의 값과 견준다.

세 파일은 학습과 시험을 끝낸 뒤 굳힌 것이며 이 꾸러미로는 다시 만들 수 없다(README.md).
"""

import hashlib
import io
import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, ValidationError

from chigis.oldmap.codes import CLASSES, ClassId, SymbolId
from chigis.oldmap.errors import OldmapError

ASSET_DIR: Final = Path(__file__).parent / "assets"
WEIGHTS_NAME: Final = "symbols.npz"
CLASSIFIER_NAME: Final = "classifier.npz"
LABELS_NAME: Final = "labels.json"
HASHES: Final[dict[str, str]] = {
    WEIGHTS_NAME: "962f81e828650e9caa44282a3627bc201b0913d490adcc5136fcb6c0b8603334",
    CLASSIFIER_NAME: "a3ff752fc94c7e80a69b6a283402d6b03a1db834181c3c1f82e718f9f879cdc6",
    LABELS_NAME: "6a2c185fddda3b3a11219ddc0fba91a01760f61b6d7476cd6db9aa4fbcd599bf",
}
# 분류기의 종류 차례(classifier.npz의 classes). CLASSES와 같은 차례다.
_CLASS_LETTERS: Final = ("p", "d", "v", "f", "g", "s")
_MARK_KINDS: Final[dict[str, SymbolId]] = {
    "p": "paddy",
    "g": "waste",
    "n": "pine",
    "c": "conifer",
    "b": "broadleaf",
    "t": "trig",
}
_MARK: Final = re.compile(r"([A-F])([1-6])([pgcnbt]?)(\d?)(\??)")
_NETWORK_KEYS: Final = (
    *(f"{block}{layer}_{part}" for block in "abcdu" for layer in "01" for part in "wb"),
    "o_w",
    "o_b",
)

Weights = dict[str, NDArray[np.float32]]


@dataclass(frozen=True, eq=False)
class Classifier:
    """굳힌 칸 분류기: 표준화 → 로지스틱 회귀 → 종류 비율의 거듭제곱 → 둘레 여덟 칸."""

    coef: NDArray[np.float32]
    """(6, 특징 수)."""
    intercept: NDArray[np.float64]
    mean: NDArray[np.float32]
    std: NDArray[np.float32]
    weight: NDArray[np.float32]
    prior: NDArray[np.float64]
    prior_power: float
    neighbour: float
    levels: tuple[float, float]
    """확실함 단계의 경계."""


@dataclass(frozen=True)
class CellLabel:
    cell_id: str
    label: ClassId | None
    """모르면 None."""
    certain: bool
    terrain_only: ClassId | None
    """지형 자료만 쓴 분류기의 답(시험 칸에만 있다)."""


@dataclass(frozen=True)
class Mark:
    """시험 창의 기호 하나. 창(240화소) 안의 40화소 칸과 종류."""

    column: int
    row: int
    kind: SymbolId | None
    """종류를 가를 수 없으면 None(확실하지 않은 표시에만 있다)."""
    unsure: bool


@dataclass(frozen=True)
class Window:
    sheet: str
    x: int
    y: int
    """창 가운데의 원본 화소."""
    marks: tuple[Mark, ...]


@dataclass(frozen=True)
class Labels:
    training_cells: int
    """학습에 쓴 라벨 칸의 수(train_cells에 담지 않은 것까지)."""
    window_half_px: int
    windows: tuple[Window, ...]
    test_cells: tuple[CellLabel, ...]
    train_cells: tuple[CellLabel, ...]


@dataclass(frozen=True, eq=False)
class Assets:
    weights: Weights
    weights_sha256: str
    classifier: Classifier
    classifier_sha256: str
    labels: Labels

    @property
    def parameters(self) -> int:
        return sum(value.size for value in self.weights.values())


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Cell(_Model):
    cell_id: str
    label: ClassId | None
    certain: bool
    terrain_only: ClassId | None = None


class _Window(_Model):
    sheet: str
    x: int
    y: int
    labels: str


class _LabelsFile(_Model):
    notice: str
    made_on: str
    about: list[str]
    training_cells: int
    window_half_px: int
    windows: list[_Window]
    test_cells: list[_Cell]
    train_cells: list[_Cell]


def _read(folder: Path, name: str, hashes: Mapping[str, str]) -> tuple[bytes, str]:
    try:
        content = (folder / name).read_bytes()
    except OSError as error:
        reason = error.strerror or type(error).__name__
        raise OldmapError(f"옛 지도 읽기의 자료 파일 {name}을 읽을 수 없습니다: {reason}") from None
    digest = hashlib.sha256(content).hexdigest()
    if digest != hashes[name]:
        raise OldmapError(
            f"자료 파일 {name}의 SHA-256이 코드에 적힌 값과 다릅니다. 저장소의 파일을 그대로 "
            "되돌리세요."
        )
    return content, digest


def _arrays(content: bytes, name: str) -> dict[str, NDArray[np.generic]]:
    try:
        with np.load(io.BytesIO(content), allow_pickle=False) as data:
            return {key: data[key] for key in data.files}
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        raise OldmapError(f"자료 파일 {name}의 형식이 올바르지 않습니다.") from error


def _weights(content: bytes) -> Weights:
    data = _arrays(content, WEIGHTS_NAME)
    if sorted(data) != sorted(_NETWORK_KEYS):
        raise OldmapError(f"자료 파일 {WEIGHTS_NAME}의 형식이 올바르지 않습니다.")
    return {key: value.astype(np.float32) for key, value in data.items()}


def _classifier(content: bytes) -> Classifier:
    data = _arrays(content, CLASSIFIER_NAME)
    problem = OldmapError(f"자료 파일 {CLASSIFIER_NAME}의 형식이 올바르지 않습니다.")
    try:
        if tuple(str(value) for value in data["classes"]) != _CLASS_LETTERS:
            raise problem
        coef = np.asarray(data["coef"], dtype=np.float32)
        count = coef.shape[1] if coef.ndim == 2 else 0
        columns = {
            name: np.asarray(data[name], dtype=np.float32) for name in ("mean", "std", "weight")
        }
        prior = np.asarray(data["prior"], dtype=np.float64)
        intercept = np.asarray(data["intercept"], dtype=np.float64)
        low, high = (float(value) for value in data["levels"])
        if coef.shape != (len(CLASSES), count) or any(
            v.shape != (count,) for v in columns.values()
        ):
            raise problem
        if prior.shape != (len(CLASSES),) or intercept.shape != (len(CLASSES),):
            raise problem
        return Classifier(
            coef=coef,
            intercept=intercept,
            mean=columns["mean"],
            std=columns["std"],
            weight=columns["weight"],
            prior=prior,
            prior_power=float(data["prior_power"]),
            neighbour=float(data["neighbour"]),
            levels=(low, high),
        )
    except (KeyError, ValueError, TypeError) as error:
        raise problem from error


def parse_marks(text: str) -> tuple[Mark, ...]:
    """`A2p A3n2 C5b?`처럼 적은 창의 라벨. 수가 있으면 그만큼 되풀이한다."""
    marks: list[Mark] = []
    for token in text.split():
        match = _MARK.fullmatch(token)
        if match is None:
            raise OldmapError(f"라벨 {token!r}의 형식이 올바르지 않습니다.")
        column, row, kind, count, unsure = match.groups()
        mark = Mark(
            column="ABCDEF".index(column),
            row=int(row) - 1,
            kind=_MARK_KINDS.get(kind),
            unsure=bool(unsure),
        )
        marks += [mark] * int(count or 1)
    return tuple(marks)


def _labels(content: bytes) -> Labels:
    try:
        document = _LabelsFile.model_validate_json(content)
    except ValidationError as error:
        raise OldmapError(f"자료 파일 {LABELS_NAME}의 형식이 올바르지 않습니다.") from error

    def cell(item: _Cell) -> CellLabel:
        return CellLabel(item.cell_id, item.label, item.certain, item.terrain_only)

    return Labels(
        training_cells=document.training_cells,
        window_half_px=document.window_half_px,
        windows=tuple(
            Window(item.sheet, item.x, item.y, parse_marks(item.labels))
            for item in document.windows
        ),
        test_cells=tuple(cell(item) for item in document.test_cells),
        train_cells=tuple(cell(item) for item in document.train_cells),
    )


def load_assets(folder: Path = ASSET_DIR, hashes: Mapping[str, str] = HASHES) -> Assets:
    """세 파일을 읽는다. 없거나 SHA-256·형식이 다르면 `OldmapError`."""
    weights, weights_sha = _read(folder, WEIGHTS_NAME, hashes)
    classifier, classifier_sha = _read(folder, CLASSIFIER_NAME, hashes)
    labels, _ = _read(folder, LABELS_NAME, hashes)
    return Assets(
        weights=_weights(weights),
        weights_sha256=weights_sha,
        classifier=_classifier(classifier),
        classifier_sha256=classifier_sha,
        labels=_labels(labels),
    )
