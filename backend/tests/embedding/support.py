"""임베딩 시험의 인공 자료. 값은 모두 시험을 위해 지어낸 것이며 실제 위성 임베딩이 아니다."""

from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.transform import Affine

from chigis.ingest import aef


def random_bands(height: int, width: int, seed: int = 7) -> NDArray[np.int8]:
    """-127..127의 무작위 값. -128(자료 없음)은 넣지 않는다."""
    generator = np.random.default_rng(seed)
    values = generator.integers(-127, 128, size=(aef.BAND_COUNT, height, width))
    return values.astype(np.int8)


def write_raster(
    path: Path,
    data: NDArray[np.int8],
    *,
    west: float,
    north: float,
    crs: str = aef.EMBEDDING_CRS,
    bottom_up: bool = False,
    names: tuple[str, ...] = aef.BAND_NAMES,
) -> Path:
    """수집기가 만드는 형식(북쪽이 위, 10m, int8 64밴드)의 작은 파일."""
    _, height, width = data.shape
    transform = (
        Affine(10, 0, west, 0, 10, north - height * 10)
        if bottom_up
        else Affine(10, 0, west, 0, -10, north)
    )
    profile: dict[str, Any] = {
        "driver": "GTiff",
        "width": width,
        "height": height,
        "count": data.shape[0],
        "dtype": "int8",
        "crs": crs,
        "transform": transform,
        "nodata": aef.NODATA,
        "tiled": True,
        "blockxsize": 64,
        "blockysize": 64,
        "interleave": "band",
        "compress": "zstd",
    }
    with rasterio.open(path, "w", **profile) as dataset:
        dataset.write(data)
        for index, name in enumerate(names[: data.shape[0]]):
            dataset.set_band_description(index + 1, name)
    return path
