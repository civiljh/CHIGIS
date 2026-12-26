"""작은 합성곱 신경망의 계산(NumPy만 쓴다). 잉크 → 기호 여섯 종류의 값과 중간 특징.

층: 블록 a(원래 크기) → b(1/2) → c(1/4) → d(1/8) → u(d를 두 배로 늘려 c와 이어 1/4) → 출력.
블록은 3×3 합성곱과 ReLU 두 번이며, 학습할 때의 묶음 정규화는 가중치에 합쳐 두었다.
출력 격자 (i, j)는 화소 (4j + 1.5, 4i + 1.5)다. 입력의 크기는 8의 배수다.
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.oldmap.assets import Weights

STRIDE: Final = 4

Array = NDArray[np.float32]


def conv3(x: Array, weight: Array, bias: Array) -> Array:
    """(C, H, W)에 3×3 합성곱(빈 테두리 0)."""
    channels, height, width = x.shape
    padded = np.zeros((channels, height + 2, width + 2), dtype=np.float32)
    padded[:, 1:-1, 1:-1] = x
    out = np.zeros((weight.shape[0], height * width), dtype=np.float32)
    for i in range(3):
        for j in range(3):
            shifted = padded[:, i : i + height, j : j + width].reshape(channels, -1)
            out += weight[:, :, i, j] @ shifted
    out += bias[:, None]
    return out.reshape(-1, height, width)


def block(x: Array, weights: Weights, name: str) -> Array:
    first = np.maximum(conv3(x, weights[f"{name}0_w"], weights[f"{name}0_b"]), 0)
    return np.maximum(conv3(first, weights[f"{name}1_w"], weights[f"{name}1_b"]), 0)


def pool(x: Array) -> Array:
    """2×2 가장 큰 값."""
    channels, height, width = x.shape
    return x.reshape(channels, height // 2, 2, width // 2, 2).max((2, 4))


def double(x: Array) -> Array:
    """두 배로 늘리기(쌍선형, 칸의 가운데 기준, 끝은 고정)."""
    for axis in (1, 2):
        size = x.shape[axis]
        before = np.take(x, np.maximum(np.arange(size) - 1, 0), axis)
        after = np.take(x, np.minimum(np.arange(size) + 1, size - 1), axis)
        shape = list(x.shape)
        shape[axis] = 2 * size
        out = np.empty(shape, dtype=np.float32)
        even = [slice(None)] * 3
        odd = [slice(None)] * 3
        even[axis], odd[axis] = slice(0, None, 2), slice(1, None, 2)
        out[tuple(even)] = 0.75 * x + 0.25 * before
        out[tuple(odd)] = 0.75 * x + 0.25 * after
        x = out
    return x


def forward(ink: Array, weights: Weights) -> tuple[Array, Array]:
    """잉크 (H, W) → (기호 값 (6, H/4, W/4), 중간 특징 (C, H/4, W/4))."""
    a = block(ink[None], weights, "a")
    b = block(pool(a), weights, "b")
    c = block(pool(b), weights, "c")
    d = block(pool(c), weights, "d")
    u = block(np.concatenate([double(d), c]), weights, "u")
    channels, height, width = u.shape
    logits = weights["o_w"] @ u.reshape(channels, -1) + weights["o_b"][:, None]
    # 아주 작은 값의 exp는 무한대가 되어 0이 된다.
    with np.errstate(over="ignore"):
        heat = 1 / (1 + np.exp(-logits.reshape(-1, height, width)))
    return heat.astype(np.float32), u
