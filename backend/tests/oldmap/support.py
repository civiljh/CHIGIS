"""옛 지도 읽기 시험용 가짜 도엽·신경망·분류기·라벨·자료 폴더. 실제 지도와 자료는 쓰지 않는다.

가짜 신경망은 진한 점(4×4화소 칸 하나 안)을 논 기호로 찾도록 손으로 정한 가중치다.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray
from shapely.geometry import MultiPolygon, Polygon

from chigis.catalog.models import CatalogFile, DatasetRecord
from chigis.geo.crs import analysis_to_lonlat_array, lonlat_to_analysis_array
from chigis.geo.grid import GridSpec
from chigis.georef import corners
from chigis.histmap.sheets import Sheet
from chigis.oldmap.assets import Assets, CellLabel, Classifier, Labels, Mark, Weights, Window
from chigis.oldmap.build import SOURCE_IDS
from chigis.oldmap.codes import CLASSES
from chigis.oldmap.display import Display
from chigis.oldmap.reading import ReadSettings
from tests.georef.support import MARGIN, make_sheet
from tests.histmap.support import jpeg_bytes, write_originals

SHEET_PX = 640
SIDE = SHEET_PX + 2 * MARGIN
PAPER, DARK = 210, 30
SETTINGS = ReadSettings(tile=512, margin=96)
_CELL = 100
GEOREF_SAMPLE = Path(__file__).parents[1] / "api" / "extension_samples" / "georef.json"


def _block(value: int) -> int:
    """4화소 칸의 시작. 3×3 점이 칸 하나에 들어간다."""
    return value // 4 * 4


def dot_pixels(sheet_number: int) -> list[tuple[int, int]]:
    """점의 왼쪽 위 화소. 도곽 안에 격자로 두고, 여백에도 하나 둔다."""
    inside = [
        (_block(x), _block(y))
        for x in range(MARGIN + 40 + 8 * sheet_number, MARGIN + SHEET_PX - 40, 80)
        for y in range(MARGIN + 40, MARGIN + SHEET_PX - 40, 80)
    ]
    return [*inside, (_block(40), _block(400))]


def dot_image(dots: list[tuple[int, int]]) -> NDArray[np.uint8]:
    image = np.full((SIDE, SIDE), PAPER, dtype=np.uint8)
    for x, y in dots:
        image[y : y + 3, x : x + 3] = DARK
    return image


def sheets() -> tuple[Sheet, Sheet]:
    west = make_sheet("aa000aa0001", SHEET_PX, SHEET_PX)
    east = make_sheet("aa000aa0002", SHEET_PX, SHEET_PX, west=west.east)
    return west, east


def city_of(pair: tuple[Sheet, Sheet]) -> Polygon:
    """두 도엽에 걸친 시 경계(EPSG:5179 상자). 도곽의 위·아래·바깥쪽 일부는 시 밖이다."""
    west, east = pair
    first = corners.to_ground(west, np.array([[MARGIN + 160.0, MARGIN + 560.0]]))[0]
    second = corners.to_ground(east, np.array([[MARGIN + 480.0, MARGIN + 80.0]]))[0]
    low = np.minimum(first, second) // _CELL * _CELL
    high = -(-np.maximum(first, second) // _CELL) * _CELL
    return Polygon([(low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1])])


def dots_in_city(pair: tuple[Sheet, Sheet]) -> int:
    """도곽 안이면서 시 경계 안인 점의 수(지금 방식의 자리로 센다)."""
    city = city_of(pair)
    min_e, min_n, max_e, max_n = city.bounds
    count = 0
    for number, sheet in enumerate(pair):
        inner = [(x + 1.0, y + 1.0) for x, y in dot_pixels(number)[:-1]]
        ground = corners.to_ground(sheet, np.array(inner))
        east, north = ground[:, 0], ground[:, 1]
        count += int(((east > min_e) & (east < max_e) & (north > min_n) & (north < max_n)).sum())
    return count


def _weights() -> Weights:
    """채널 1의 신경망. u는 c의 채널을 그대로 받고, 첫 출력(논)만 그 값을 크게 한다."""
    keep = np.zeros((1, 1, 3, 3), dtype=np.float32)
    keep[0, 0, 1, 1] = 1
    zero = np.zeros(1, dtype=np.float32)
    weights: Weights = {}
    for block in "abcd":
        for layer in "01":
            weights[f"{block}{layer}_w"], weights[f"{block}{layer}_b"] = keep, zero
    take = np.zeros((1, 2, 3, 3), dtype=np.float32)
    take[0, 1, 1, 1] = 1
    weights["u0_w"], weights["u0_b"] = take, zero
    weights["u1_w"], weights["u1_b"] = keep, zero
    out = np.zeros((6, 1), dtype=np.float32)
    out[0, 0] = 12
    weights["o_w"], weights["o_b"] = out, np.full(6, -6, dtype=np.float32)
    return weights


FEATURES = 4 + 25 + 4 + 6


def _classifier() -> Classifier:
    rng = np.random.default_rng(3)
    coef = rng.normal(0, 0.4, (6, FEATURES)).astype(np.float32)
    return Classifier(
        coef=coef,
        intercept=np.zeros(6),
        mean=np.zeros(FEATURES, dtype=np.float32),
        std=np.full(FEATURES, 5, dtype=np.float32),
        weight=np.ones(FEATURES, dtype=np.float32),
        prior=np.full(6, 1 / 6),
        prior_power=0.5,
        neighbour=0.3,
        levels=(0.5, 0.7),
    )


@dataclass(frozen=True, eq=False)
class World:
    data_dir: Path
    sheets: tuple[Sheet, Sheet]
    assets: Assets
    cells: int
    """육지 격자 수."""


def _write_area(data_dir: Path, city: Polygon) -> tuple[list[str], int]:
    boundary = data_dir / "raw" / "osm_gyeongju" / "boundary.gpkg"
    boundary.parent.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame(
        {"name": ["시험용 경계"]}, geometry=[MultiPolygon([city])], crs="EPSG:5179"
    )
    frame.to_file(boundary, layer="boundary", driver="GPKG")

    min_e, min_n, max_e, max_n = (int(v) for v in city.bounds)
    columns, rows = np.meshgrid(np.arange(min_e, max_e, _CELL), np.arange(min_n, max_n, _CELL))
    easting = columns.ravel().astype(np.int64)
    northing = rows.ravel().astype(np.int64)
    center = np.column_stack([easting, northing]).astype(np.float64) + _CELL / 2
    lon, lat = analysis_to_lonlat_array(center[:, 0], center[:, 1])
    ids = GridSpec(_CELL).cell_ids(easting, northing)
    rng = np.random.default_rng(5)
    count = len(easting)
    values = {
        "elevation_m": rng.uniform(0, 500, count),
        "slope_deg": rng.uniform(0, 30, count),
        "relief_500m": rng.uniform(0, 200, count),
        "tpi_500m": rng.uniform(-20, 20, count),
        "dist_water_m": rng.uniform(0, 2000, count),
        "dist_river_m": rng.uniform(0, 3000, count),
        "tree_fraction": rng.uniform(0, 0.5, count),
        "crop_fraction": rng.uniform(0, 0.3, count),
        "built_fraction": rng.uniform(0, 0.2, count),
        "water_fraction": np.zeros(count),
    }
    build = data_dir / "build"
    build.mkdir(parents=True, exist_ok=True)
    table = {
        "cell_id": pa.array(ids, pa.string()),
        "easting": pa.array(easting.astype(np.int32)),
        "northing": pa.array(northing.astype(np.int32)),
        "lon": pa.array(lon),
        "lat": pa.array(lat),
    } | {name: pa.array(column.astype(np.float32)) for name, column in values.items()}
    pq.write_table(pa.table(table), build / "features.parquet")
    empty = pa.array(np.empty(0, dtype=np.int32))
    pq.write_table(
        pa.table({"cell_id": pa.array([], pa.string()), "easting": empty, "northing": empty}),
        build / "excluded_cells.parquet",
    )
    outputs = {
        key: {
            "file": name,
            "rows": rows_count,
            "sha256": hashlib.sha256((build / name).read_bytes()).hexdigest(),
        }
        for key, name, rows_count in (
            ("features", "features.parquet", count),
            ("excluded_cells", "excluded_cells.parquet", 0),
        )
    }
    (build / "features.json").write_text(json.dumps({"outputs": outputs}), encoding="utf-8")
    return list(ids), count


def write_georef(data_dir: Path, pair: tuple[Sheet, ...]) -> None:
    """지금 방식과 같은 자리를 기준점으로 한 자동 위치 맞춤 결과(아핀 시험판)."""
    document = json.loads(GEOREF_SAMPLE.read_text(encoding="utf-8"))
    points = []
    for number, sheet in enumerate(pair):
        pixels = np.array(
            [
                (MARGIN + x, MARGIN + y)
                for x in (40.0, SHEET_PX / 2, SHEET_PX - 40.0)
                for y in (40.0, SHEET_PX / 2, SHEET_PX - 40.0)
            ]
        )
        lonlat = corners.to_lonlat(sheet, pixels)
        for i, (pixel, place) in enumerate(zip(pixels.tolist(), lonlat.tolist(), strict=True)):
            points.append(
                document["points"][0]
                | {"id": f"{number}-{i}", "sheet": sheet.sheet_id, "pixel": pixel}
                | {"old": place, "target": place, "used": True, "reason": None}
            )
    document["sheets"] = [document["sheets"][0] | {"id": sheet.sheet_id} for sheet in pair]
    document["points"] = points
    document["trial"] = {"transform": "affine", "name": "아핀"}
    folder = data_dir / "georef"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "georef.json").write_text(json.dumps(document), encoding="utf-8")


def write_catalog(data_dir: Path) -> None:
    records = [
        DatasetRecord(
            dataset_id=dataset_id,
            title=f"시험 자료 {dataset_id}",
            source_org="시험",
            source_url=None,
            license="시험용",
            license_status="confirmed",
            attribution=[f"시험 출처 {dataset_id}"],
            valid_time=None,
            crs=None,
            geometry_type=None,
            record_unit="건",
            spatial_resolution=None,
            data_status="simulated",
            sensitive_level="public",
            spatial_extent="시험용 범위",
            processing_crs=None,
            processing="시험용 처리 과정",
            position_error=None,
            in_analysis=True,
            purpose="시험용 쓰임",
            exclusion_reason=None,
            notes=None,
        )
        for dataset_id in SOURCE_IDS
    ]
    path = data_dir / "catalog" / "datasets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        CatalogFile(schema_version=1, datasets=records).model_dump_json(), encoding="utf-8"
    )


def _labels(ids: list[str], pair: tuple[Sheet, ...]) -> Labels:
    rng = np.random.default_rng(11)
    chosen = [ids[i] for i in rng.choice(len(ids), 80, replace=False)]

    def cell(number: int, cell_id: str, test: bool) -> CellLabel:
        unknown = number % 10 == 0
        return CellLabel(
            cell_id,
            None if unknown else CLASSES[number % 6],
            not unknown and number % 3 != 0,
            CLASSES[(number + 1) % 6] if test else None,
        )

    windows = tuple(
        Window(
            sheet.sheet_id,
            MARGIN + 200,
            MARGIN + 200,
            (Mark(1, 1, "paddy", False), Mark(3, 3, "waste", False), Mark(5, 5, None, True)),
        )
        for sheet in pair
    )
    return Labels(
        training_cells=80,
        window_half_px=120,
        windows=windows,
        test_cells=tuple(cell(i, c, True) for i, c in enumerate(chosen[:40])),
        train_cells=tuple(cell(i, c, False) for i, c in enumerate(chosen[40:])),
    )


def write_world(data_dir: Path) -> World:
    pair = sheets()
    images = {
        sheet.sheet_id: jpeg_bytes(dot_image(dot_pixels(number)), quality=100)
        for number, sheet in enumerate(pair)
    }
    write_originals(data_dir, images, pair)
    ids, count = _write_area(data_dir, city_of(pair))
    write_georef(data_dir, pair)
    write_catalog(data_dir)
    assets = Assets(
        weights=_weights(),
        weights_sha256="a" * 64,
        classifier=_classifier(),
        classifier_sha256="b" * 64,
        labels=_labels(ids, pair),
    )
    return World(data_dir, pair, assets, count)


def everything_shown(*_: object) -> Display:
    """가짜 분류기는 보일 것의 규칙을 넘지 못하므로, 만들기 시험에서는 규칙만 바꿔 끼운다."""
    return Display(
        map_shown=True,
        levels_shown=True,
        low_readable=True,
        few_tests=frozenset({"dry"}),
        often_wrong=(),
        shown_symbols=frozenset({"paddy"}),
    )


def city_in_lonlat(pair: tuple[Sheet, Sheet], lonlat: NDArray[np.float64]) -> NDArray[np.bool_]:
    """WGS84 점이 시 경계 상자 안인지."""
    easting, northing = lonlat_to_analysis_array(lonlat[:, 0], lonlat[:, 1])
    min_e, min_n, max_e, max_n = city_of(pair).bounds
    return np.asarray(
        (easting >= min_e) & (easting <= max_e) & (northing >= min_n) & (northing <= max_n)
    )
