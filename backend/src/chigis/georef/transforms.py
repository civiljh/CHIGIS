"""화소 → EPSG:5179의 일곱 가지 변환과 그 역변환.

맞출 때 화소는 평균을 빼고 3,000으로 나누며, 땅 좌표는 평균을 뺀다. `corners`(지금 방식)는 맞추지
않는다. 점이 모자라거나 배치가 치우쳐 풀 수 없으면 `FitError`로 까닭을 알린다.
"""

from collections.abc import Callable
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
Mapping = Callable[[FloatArray], FloatArray]
"""화소 (N, 2) → EPSG:5179 (N, 2)."""

TransformId = Literal["corners", "similarity", "affine", "projective", "poly2", "poly3", "tps"]
FITTED: Final[tuple[TransformId, ...]] = (
    "similarity",
    "affine",
    "projective",
    "poly2",
    "poly3",
    "tps",
)
TRANSFORMS: Final[tuple[TransformId, ...]] = ("corners", *FITTED)
NAMES: Final[dict[TransformId, str]] = {
    "corners": "지금 방식(네 모서리)",
    "similarity": "닮음",
    "affine": "아핀",
    "projective": "투영",
    "poly2": "2차 다항식",
    "poly3": "3차 다항식",
    "tps": "얇은 판 스플라인",
}
MIN_POINTS: Final[dict[TransformId, int]] = {
    "similarity": 4,
    "affine": 6,
    "projective": 8,
    "poly2": 12,
    "poly3": 20,
    "tps": 12,
}
PIXEL_SCALE: Final = 3000.0
TPS_SMOOTHING: Final = 1.0
_GROUND_SCALE: Final = 10_000.0
"""투영 변환을 풀 때 땅 좌표(m)를 나누는 값(계수의 크기를 비슷하게 맞춘다)."""
_LINE_RATIO: Final = 1e-2
"""화소의 흩어짐이 가장 긴 쪽의 1%보다 좁으면 한 줄로 본다(도곽이 휘어 완전한 직선은 아니다)."""
_RANK_RATIO: Final = 1e-6
_TOLERANCE_PX: Final = 0.01
_MAX_STEPS: Final = 60

TOO_FEW: Final = "기준점이 {need}곳 이상 필요합니다(지금 {have}곳)."
ON_A_LINE: Final = "기준점이 한 줄로 놓여 있어 풀 수 없습니다."
LOPSIDED: Final = "기준점의 배치가 치우쳐 있어 풀 수 없습니다."
UNSOLVABLE: Final = "이 기준점으로는 식을 풀 수 없습니다."


class FitError(Exception):
    """변환을 만들거나 쓸 수 없는 까닭. 메시지는 사용자에게 보여 줄 한국어이며 좌표가 없다."""


class InverseError(Exception):
    """역변환이 모이지 않는다. 메시지는 한국어다."""


Predict = Callable[[FloatArray], FloatArray]
"""줄인 화소 좌표 → 평균을 뺀 땅 좌표."""


def _check_spread(normalized: FloatArray) -> None:
    spread = np.linalg.svd(normalized - normalized.mean(axis=0), compute_uv=False)
    if spread[0] == 0 or spread[-1] <= _LINE_RATIO * spread[0]:
        raise FitError(ON_A_LINE)


def _check_rank(design: FloatArray) -> None:
    """열의 크기를 맞춘 뒤에도 풀 수 없는 배치인지(예: 두 줄에만 있는 점의 2차식)."""
    norms = np.linalg.norm(design, axis=0)
    values = np.linalg.svd(design / np.where(norms > 0, norms, 1.0), compute_uv=False)
    if values[-1] <= _RANK_RATIO * values[0]:
        raise FitError(LOPSIDED)


def _monomials(points: FloatArray, degree: int) -> FloatArray:
    x, y = points[:, 0], points[:, 1]
    return np.column_stack([x**i * y**j for i in range(degree + 1) for j in range(degree + 1 - i)])


def _similarity(source: FloatArray, target: FloatArray) -> Predict:
    # 화소의 y는 아래로, 북은 위로 늘어난다. 그래서 (x − i·y)에 복소수를 곱해 (동 + i·북)을 만든다.
    z = source[:, 0] - 1j * source[:, 1]
    w = target[:, 0] + 1j * target[:, 1]
    factor = np.vdot(z, w) / np.vdot(z, z)

    def predict(points: FloatArray) -> FloatArray:
        moved = factor * (points[:, 0] - 1j * points[:, 1])
        return np.column_stack([moved.real, moved.imag])

    return predict


def _polynomial(source: FloatArray, target: FloatArray, degree: int) -> Predict:
    design = _monomials(source, degree)
    _check_rank(design)
    coefficients = np.linalg.lstsq(design, target, rcond=None)[0]

    def predict(points: FloatArray) -> FloatArray:
        return np.asarray(_monomials(points, degree) @ coefficients, dtype=np.float64)

    return predict


def _projective(source: FloatArray, target: FloatArray) -> Predict:
    x, y = source[:, 0], source[:, 1]
    east, north = target[:, 0] / _GROUND_SCALE, target[:, 1] / _GROUND_SCALE
    zero, one = np.zeros_like(x), np.ones_like(x)
    design = np.vstack(
        [
            np.column_stack([x, y, one, zero, zero, zero, -x * east, -y * east]),
            np.column_stack([zero, zero, zero, x, y, one, -x * north, -y * north]),
        ]
    )
    _check_rank(design)
    h = np.linalg.lstsq(design, np.concatenate([east, north]), rcond=None)[0]

    def predict(points: FloatArray) -> FloatArray:
        px, py = points[:, 0], points[:, 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            below = h[6] * px + h[7] * py + 1
            moved = np.column_stack(
                [(h[0] * px + h[1] * py + h[2]) / below, (h[3] * px + h[4] * py + h[5]) / below]
            )
        return np.asarray(moved * _GROUND_SCALE, dtype=np.float64)

    return predict


def _thin_plate(source: FloatArray, target: FloatArray) -> Predict:
    # scipy는 서버의 메모리를 크게 늘려 처음 쓸 때 가져온다.
    from scipy.interpolate import RBFInterpolator

    try:
        spline = RBFInterpolator(
            source, target, kernel="thin_plate_spline", smoothing=TPS_SMOOTHING
        )
    except (np.linalg.LinAlgError, ValueError) as error:
        raise FitError(UNSOLVABLE) from error

    def predict(points: FloatArray) -> FloatArray:
        return np.asarray(spline(points), dtype=np.float64)

    return predict


def _build(kind: TransformId, source: FloatArray, target: FloatArray) -> Predict:
    if kind == "similarity":
        return _similarity(source, target)
    if kind == "affine":
        return _polynomial(source, target, 1)
    if kind == "projective":
        return _projective(source, target)
    if kind == "poly2":
        return _polynomial(source, target, 2)
    if kind == "poly3":
        return _polynomial(source, target, 3)
    if kind == "tps":
        return _thin_plate(source, target)
    raise ValueError(f"맞추지 않는 변환입니다: {kind}")


def fit(kind: TransformId, pixels: FloatArray, ground: FloatArray) -> Mapping:
    """`pixels`(N, 2)를 `ground`(N, 2)로 보내는 변환을 맞춘다. `corners`는 맞출 수 없다.

    돌려준 함수는 값이 무한대·NaN이 되면 `FitError`를 낸다.
    """
    need = MIN_POINTS[kind]
    if len(pixels) < need:
        raise FitError(TOO_FEW.format(need=need, have=len(pixels)))
    center, middle = pixels.mean(axis=0), ground.mean(axis=0)
    source = (pixels - center) / PIXEL_SCALE
    _check_spread(source)
    predict = _build(kind, source, ground - middle)

    def mapping(points: FloatArray) -> FloatArray:
        moved = predict((points - center) / PIXEL_SCALE) + middle
        if not np.isfinite(moved).all():
            raise FitError(UNSOLVABLE)
        return np.asarray(moved, dtype=np.float64)

    return mapping


def invert(
    mapping: Mapping, targets: FloatArray, start: FloatArray, linear: FloatArray
) -> FloatArray:
    """`mapping(p') = targets`인 화소 p'를 `p' ← p' + A⁻¹(q − T(p'))`로 찾는다.

    `linear`(A)는 지금 방식의 아핀 근사(화소 → m, 2×2)다. 0.01화소 안으로 모이지 않으면
    `InverseError`다.
    """
    inverse = np.linalg.inv(linear)
    pixels = np.array(start, dtype=np.float64)
    for _ in range(_MAX_STEPS):
        try:
            step = (targets - mapping(pixels)) @ inverse.T
        except FitError as error:
            raise InverseError("역변환이 모이지 않습니다.") from error
        pixels = pixels + step
        if np.abs(step).max(initial=0.0) < _TOLERANCE_PX:
            return pixels
    raise InverseError("역변환이 0.01화소 안으로 모이지 않습니다.")
