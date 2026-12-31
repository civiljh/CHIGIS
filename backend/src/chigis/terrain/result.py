"""`data/terrain/terrain.json`의 형식(3D 지형, ADR-0020)과 그것이 가리키는 타일의 이름.

서버가 가져오는 모듈이라 타일을 만드는 큰 라이브러리는 가져오지 않는다.
"""

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from chigis.results_tiles import ResultTiles, TiledDocument

DIRNAME: Final = "terrain"
DOCUMENT_NAME: Final = "terrain.json"
TILES_NAME: Final = "terrain.pmtiles"
TILE_SIZE: Final = 256


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class TerrainSource(_Model):
    dataset_id: str
    title: str
    attribution: list[str]
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TerrainTiles(ResultTiles):
    min_zoom: int = Field(ge=0)
    max_zoom: int = Field(ge=0)
    count: int = Field(gt=0)
    """타일 수."""
    bounds: tuple[float, float, float, float]
    """(west, south, east, north), EPSG:4326."""


class TerrainDocument(TiledDocument):
    """`terrain.json`. 타일의 색은 Terrarium 방식이다: 높이 = R·256 + G + B/256 − 32768 (m)."""

    encoding: Literal["terrarium"]
    tile_size: Literal[256]
    vertical_step_m: float = Field(gt=0)
    elevation_range_m: tuple[float, float]
    """(최소, 최대). 자료가 덮은 화소의 값."""
    coverage: tuple[float, float, float, float]
    """(west, south, east, north), EPSG:4326. 밖은 0m다."""
    source: TerrainSource
    notes: list[str]
    tiles: TerrainTiles
