"""서버가 쓰는 공간 자료 `context.gpkg`: 시 경계(`boundary`)와 지정·보호구역(`heritage`).

서버가 `data/raw` 없이 `data/build`만으로 동작하도록, 원본 정밀도의 EPSG:5179 도형을 담는다.
GeoPackage는 저장 시각을 파일에 남기므로 다시 만들면 바이트는 달라질 수 있고 내용은 같다.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import geopandas as gpd
import pandas as pd
import pyogrio
import pyogrio.errors
import shapely
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import ANALYSIS_CRS, ANALYSIS_EPSG
from chigis.mapdata.layers import ordered_shapes
from chigis.mapdata.models import HeritageShape
from chigis.risk.errors import OutputCheckError

BOUNDARY_LAYER: Final = "boundary"
HERITAGE_LAYER: Final = "heritage"
HERITAGE_COLUMNS: Final = (
    "heritage_code",
    "name",
    "designation_name",
    "zone_kind",
    "type",
    "era",
)

_Rows = dict[str, list[str | None]]


def _multipolygon(geometry: BaseGeometry) -> BaseGeometry:
    return MultiPolygon([geometry]) if isinstance(geometry, Polygon) else geometry


def _layers(
    city: BaseGeometry, city_name: str, shapes: Sequence[HeritageShape]
) -> dict[str, tuple[_Rows, list[BaseGeometry]]]:
    """레이어 이름 → (열 값, 도형). 쓰기와 확인이 같은 것을 쓴다."""
    items = ordered_shapes(shapes)
    heritage: _Rows = {
        "heritage_code": [s.code for s in items],
        "name": [s.name for s in items],
        "designation_name": [s.designation for s in items],
        "zone_kind": [s.zone_kind for s in items],
        "type": [s.type for s in items],
        "era": [s.era for s in items],
    }
    return {
        BOUNDARY_LAYER: ({"name": [city_name]}, [_multipolygon(city)]),
        HERITAGE_LAYER: (heritage, [_multipolygon(s.geometry) for s in items]),
    }


def write_context(
    path: Path, city: BaseGeometry, city_name: str, shapes: Sequence[HeritageShape]
) -> None:
    for layer, (rows, geometries) in _layers(city, city_name, shapes).items():
        data = {name: pd.Series(values, dtype=object) for name, values in rows.items()}
        frame = gpd.GeoDataFrame(data, geometry=geometries, crs=ANALYSIS_CRS)
        try:
            pyogrio.write_dataframe(
                frame, path, layer=layer, driver="GPKG", geometry_type="MultiPolygon"
            )
        except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
            raise OutputCheckError(f"context.gpkg를 만들지 못했습니다: {error}") from error


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _check_layer(path: Path, layer: str, rows: _Rows, geometries: list[BaseGeometry]) -> None:
    try:
        frame = gpd.read_file(path, layer=layer)
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
        raise OutputCheckError(f"context.gpkg를 읽을 수 없습니다: {error}") from error
    problem = None
    if frame.crs is None or frame.crs.to_epsg() != ANALYSIS_EPSG:
        problem = "좌표계"
    elif frame.columns.tolist() != [*rows, "geometry"]:
        problem = "열"
    elif len(frame) != len(geometries):
        problem = "행 수"
    elif any([_text(v) for v in frame[name]] != values for name, values in rows.items()):
        problem = "값"
    elif not shapely.equals_exact(frame.geometry.to_numpy(), geometries, tolerance=0).all():
        problem = "도형"
    if problem:
        raise OutputCheckError(f"context.gpkg의 {layer} 레이어 {problem}이 쓰려던 내용과 다릅니다.")


def verify_context(
    path: Path, city: BaseGeometry, city_name: str, shapes: Sequence[HeritageShape]
) -> None:
    """다시 읽어 좌표계, 열, 값, 도형이 쓰려던 것과 같은지 확인한다."""
    for layer, (rows, geometries) in _layers(city, city_name, shapes).items():
        _check_layer(path, layer, rows, geometries)
