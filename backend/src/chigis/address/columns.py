"""행마다 파이썬 객체를 두지 않고 값을 열로 들고 있는다(주소 색인의 메모리를 줄인다).

글자는 같은 것을 한 번만 두고 행에는 그 번호를, 수는 numpy 배열에 둔다. 꺼낸 값은 파이썬의
str, int, float, None이다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class TextColumn:
    codes: NDArray[np.int32]
    pool: list[str | None]
    """처음 나온 차례."""

    def __getitem__(self, row: int) -> str | None:
        return self.pool[self.codes.item(row)]


@dataclass(frozen=True, slots=True)
class NumberColumn:
    values: NDArray[Any]
    missing: NDArray[np.bool_] | None = None
    """빈 값인 행. 빈 값이 없으면 None."""

    def __getitem__(self, row: int) -> Any:
        if self.missing is not None and self.missing.item(row):
            return None
        return self.values.item(row)


Column = TextColumn | NumberColumn


def text_column(values: Sequence[str | None]) -> TextColumn:
    codes: dict[str | None, int] = {}
    numbers = np.fromiter(
        (codes.setdefault(value, len(codes)) for value in values), np.int32, len(values)
    )
    return TextColumn(numbers, list(codes))


def number_column(values: Sequence[float | None]) -> NumberColumn:
    """빈 값이 아닌 것이 모두 정수면 정수 열이다."""
    missing = np.array([value is None for value in values], dtype=bool)
    present = [0 if value is None else value for value in values]
    whole = all(isinstance(value, int) for value in present)
    array = np.array(present, dtype=np.int64 if whole else np.float64)
    return NumberColumn(array, missing if missing.any() else None)
