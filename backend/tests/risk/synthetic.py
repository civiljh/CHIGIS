"""RISK-001 시험용 인공 자료. 모든 값은 시험을 위해 임의로 정한 것이며 실제 자료가 아니다.

위치만 경주 시내 부근(EPSG:5179 E1155000, N1760000)에 둬서 좌표 범위 검사를 통과하게 한다.
유산 코드는 실제 번호와 겹치지 않는 9로 시작하는 관리번호를 쓰고, 이름에는 "시험용"을 넣는다.
"""

import json
import warnings
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box

from chigis.risk.proximity import site_distance_matrix
from chigis.risk.score import ScoringData, prepare_scoring_data
from chigis.risk.sites import CellIndex, SiteSelection, SiteSet, load_heritage, select_sites

E0 = 1_155_000
N0 = 1_760_000
CELL = 100


def fake_code(kind: str, serial: int) -> str:
    """17자리 시험용 유산 코드(종목 2 + 관리번호 13 + 시도 2)."""
    return f"{kind}{9_000_000_000_000 + serial:013d}37"


def land_index(
    width: int = 20, height: int = 20, missing: Iterable[tuple[int, int]] = ()
) -> CellIndex:
    """E0, N0에서 시작하는 width × height 육지 격자. `missing`은 (열, 행) 번호로 뺄 격자(수면)."""
    skipped = set(missing)
    corners = [
        (E0 + col * CELL, N0 + row * CELL)
        for row in range(height - 1, -1, -1)
        for col in range(width)
        if (col, row) not in skipped
    ]
    easting = np.array([c[0] for c in corners], dtype=np.int64)
    northing = np.array([c[1] for c in corners], dtype=np.int64)
    return CellIndex(easting, northing)


def cell_box(col: int, row: int, cols: int = 1, rows: int = 1) -> Polygon:
    """(열, 행) 번호 기준으로 격자 칸에 딱 맞는 사각형."""
    return box(E0 + col * CELL, N0 + row * CELL, E0 + (col + cols) * CELL, N0 + (row + rows) * CELL)


def shifted_box(x: float, y: float, width: float, height: float) -> Polygon:
    """E0, N0에서 (x, y)만큼 떨어진 곳의 사각형(미터)."""
    return box(E0 + x, N0 + y, E0 + x + width, N0 + y + height)


@dataclass(frozen=True)
class Zone:
    code: str
    zone_kind: str
    geometry: Polygon | MultiPolygon
    designation_name: str = "사적"
    name: str = "시험용 유산"


def write_boundary(path: Path, zones: Sequence[Zone], crs: str | None = "EPSG:5179") -> Path:
    frame = gpd.GeoDataFrame(
        {
            "heritage_code": [z.code for z in zones],
            "designation_code": ["00"] * len(zones),
            "designation_name": [z.designation_name for z in zones],
            "name": [z.name for z in zones],
            "area_attr_m2": [0] * len(zones),
            "zone_kind": [z.zone_kind for z in zones],
            "source_layer": ["시험용"] * len(zones),
        },
        geometry=[_as_multipolygon(z.geometry) for z in zones],
        crs=crs,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with warnings.catch_warnings():
        if crs is None:  # 좌표계 없는 파일을 일부러 만든다. 라이브러리의 경고는 기대한 것이다.
            warnings.simplefilter("ignore", UserWarning)
        frame.to_file(path, driver="GPKG", layer="boundary")
    return path


def _as_multipolygon(geometry: Polygon | MultiPolygon) -> MultiPolygon:
    return geometry if isinstance(geometry, MultiPolygon) else MultiPolygon([geometry])


def attribute(
    name: str = "시험용 유산",
    designation: str = "사적",
    major: str | None = "유적건조물",
    mid: str | None = "주거생활",
    minor: str | None = "주거건축",
    era: str | None = "시험용 시대",
    relocated: bool = False,
    designated_on: str | None = "2000-01-01",
) -> dict[str, Any]:
    return {
        "name": name,
        "designation_name": designation,
        "category_major": major,
        "category_mid": mid,
        "category_minor": minor,
        "category_detail": None,
        "era": era,
        "address": "시험용 주소",
        "designated_on": designated_on,
        "relocated": relocated,
        "source_updated_at": None,
        "api_lon": None,
        "api_lat": None,
    }


def write_attributes(path: Path, attributes: Mapping[str, Mapping[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(attributes, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# --- 점수 계산용 인공 세계 -----------------------------------------------------------------------

# 유형 → (중분류, 소분류). 국가유산청 분류 이름을 그대로 쓴다.
KIND_CATEGORIES: dict[str, tuple[str, str]] = {
    "tomb": ("무덤", "왕릉"),
    "buddhist": ("불교조각", "석조"),
    "fortress": ("정치국방", "성"),
    "living": ("주거생활", "주거건축"),
}


@dataclass(frozen=True)
class World:
    """격자, 고른 유산, 피처, 점수 계산 자료. 모든 값은 시험용으로 지어낸 것이다."""

    index: CellIndex
    selection: SiteSelection
    features: dict[str, np.ndarray]
    data: ScoringData

    @property
    def sites(self) -> SiteSet:
        return self.selection.sites


def layout(
    counts: Mapping[str, int], width: int, height: int, seed: int = 1
) -> tuple[list[Zone], dict[str, dict[str, Any]]]:
    """유형별 건수만큼 유산을 흩어 놓는다. 유형마다 모이는 쪽이 조금 다르다."""
    generator = np.random.default_rng(seed)
    centers = {
        "tomb": (0.2, 0.4),
        "buddhist": (0.7, 0.6),
        "fortress": (0.5, 0.8),
        "living": (0.4, 0.3),
    }
    zones: list[Zone] = []
    attributes: dict[str, dict[str, Any]] = {}
    serial = 0
    for kind, count in counts.items():
        mid, minor = KIND_CATEGORIES[kind]
        center_x, center_y = centers[kind]
        for _ in range(count):
            serial += 1
            x = np.clip(generator.normal(center_x, 0.25), 0.0, 0.999)
            y = np.clip(generator.normal(center_y, 0.25), 0.0, 0.999)
            code = fake_code("11", 1000 + serial)
            zones.append(Zone(code, "designated", cell_box(int(x * width), int(y * height))))
            year = int(generator.integers(1962, 2021))
            attributes[code] = attribute(mid=mid, minor=minor, designated_on=f"{year}-06-01")
    return zones, attributes


def gradient_features(
    index: CellIndex, width: int, height: int, seed: int = 2
) -> dict[str, np.ndarray]:
    """서남쪽이 낮고 평평하며 하천에 가깝다. 구간마다 값이 있도록 잡음을 섞는다."""
    generator = np.random.default_rng(seed)
    column = (index.easting - E0) // CELL
    row = (index.northing - N0) // CELL
    slope_share = (column / width + row / height) / 2
    noise = generator.random(len(index))
    return {
        "elevation_m": (20.0 + 450.0 * slope_share + 40.0 * noise).astype(np.float32),
        "slope_deg": (30.0 * slope_share * (0.5 + noise)).astype(np.float32),
        "relief_500m": (200.0 * slope_share + 20.0 * noise).astype(np.float32),
        "dist_water_m": (2000.0 * (column / width) * (0.5 + noise)).astype(np.float32),
    }


def make_world(
    folder: Path,
    counts: Mapping[str, int],
    width: int,
    height: int,
    seed: int = 1,
) -> World:
    """인공 유산을 파일로 쓰고 다시 읽어, 점수 계산에 필요한 것을 모두 만든다."""
    zones, attributes = layout(counts, width, height, seed)
    boundary = write_boundary(folder / "boundary.gpkg", zones)
    attribute_path = write_attributes(folder / "attributes.json", attributes)
    index = land_index(width=width, height=height)
    selection = select_sites(load_heritage(boundary, attribute_path), index)
    features = gradient_features(index, width, height)
    distance = site_distance_matrix(
        selection.sites.geometries,
        np.asarray(index.easting + CELL / 2, dtype=np.float64),
        np.asarray(index.northing + CELL / 2, dtype=np.float64),
    )
    data = prepare_scoring_data(selection.sites, features, distance)
    return World(index, selection, features, data)
