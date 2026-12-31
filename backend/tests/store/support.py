"""분석 결과 읽기·API 시험용 도우미. 모든 값은 손으로 정한 시험용 인공 값이며 실제 분석이 아니다.

`build_world`는 실제 `data/build`와 같은 파일 이름·열·형식으로 작은 결과(격자 수십 개, 유산 몇
개)를 만든다. 격자는 EPSG:5179의 (BASE_E, BASE_N)에서 시작하고 (col, row)로 센다.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import analysis_to_lonlat_array

CELL: Final = 100
BASE_E: Final = 1_155_000
BASE_N: Final = 1_761_000
COLUMNS: Final = tuple(range(0, 8))
ROWS: Final = tuple(range(0, 6))
WATER: Final = ((8, 0), (8, 1), (9, 0))
TYPES: Final = ("tomb", "buddhist", "fortress", "living")
DEFAULT_ID: Final = "R1-test000001"

RISK_BOUNDS: Final = (35.0, 65.0, 85.0, 95.0)
CONFIDENCE_BOUNDS: Final = (20.0, 40.0, 60.0, 80.0)
UNCERTAINTY_BOUNDS: Final = (5.0, 10.0, 20.0, 30.0)
LABELS: Final = ("매우 낮음", "낮음", "보통", "높음", "매우 높음")

ENVIRONMENT_FEATURES: Final = (
    ("elevation_m", "표고", "m", (50.0, 80.0, 120.0, 180.0, 250.0, 400.0), "cop_dem_glo30"),
    ("slope_deg", "경사", "°", (3.0, 6.0, 10.0, 15.0, 20.0, 25.0), "cop_dem_glo30"),
    (
        "relief_500m",
        "주변 저지대와의 높이 차",
        "m",
        (5.0, 15.0, 30.0, 60.0, 100.0, 150.0),
        "cop_dem_glo30",
    ),
    (
        "dist_water_m",
        "하천 거리",
        "m",
        (100.0, 200.0, 400.0, 700.0, 1100.0, 1600.0),
        "osm_gyeongju",
    ),
)
RULE_FEATURES: Final = (
    ("elevation_m", "표고", "m", (37.4, 77.0, 126.0, 193.9), (5, 4, 3, 2, 1)),
    ("slope_deg", "경사", "°", (5.75, 10.0, 15.6, 26.5), (4, 5, 3, 2, 1)),
    ("dist_water_m", "하천 거리", "m", (106.1, 286.3, 572.7, 1134.7), (5, 4, 3, 2, 1)),
)
TYPE_NAMES: Final = {
    "tomb": "고분·묘",
    "buddhist": "불교유산",
    "fortress": "성곽·관아",
    "living": "생활·생산·기타",
}
COMPONENTS: Final = {
    "tomb": ("environment", "proximity"),
    "buddhist": ("environment", "proximity"),
    "fortress": ("proximity",),
    "living": ("environment", "proximity", "rule"),
}
SITE_COUNTS: Final = {"tomb": 43, "buddhist": 94, "fortress": 12, "living": 83}
CITY_DEDUCTIONS: Final = (
    ("survey_history", "지표·발굴조사 이력 자료가 없다", 15.0),
    ("geology", "지질·토양 자료가 없다", 10.0),
    ("history_map", "과거 지도와 옛길을 계산에 반영하지 않았다", 5.0),
)
CELL_DEDUCTIONS: Final = (
    ("tree", "표고 자료가 나무 높이를 포함한다", "deduct_tree"),
    ("built", "표고 자료가 건물 높이를 포함하고 지형이 바뀌었을 수 있다", "deduct_built"),
    ("distance", "가까운 곳에 비교할 유산이 적다", "deduct_distance"),
)
SOURCE_IDS: Final = (
    "khs_designated_boundary",
    "khs_heritage_attributes",
    "osm_gyeongju",
    "cop_dem_glo30",
    "esa_worldcover_2021",
)
RETRIEVED: Final = {
    "khs_designated_boundary": "2026-12-20T07:03:49Z",
    "khs_heritage_attributes": "2026-12-20T07:07:01Z",
    "osm_gyeongju": None,
    "cop_dem_glo30": None,
    "esa_worldcover_2021": None,
}
LIMITATIONS: Final = ("시험용 한계 문장 하나.", "시험용 한계 문장 둘.")
MISSING_INPUTS: Final = (  # (키, 이름, 이유)
    ("geology", "지질", "시험용 이유: 지질 자료가 없다."),
    ("soil", "토양", "시험용 이유: 토양 자료가 없다."),
)
TILE_NAMES: Final = (
    "grid.pmtiles",
    "boundary.geojson",
    "excluded.geojson",
    "waterways.geojson",
    "heritage.geojson",
    "heritage_points.geojson",
)


def cell_id(col: int, row: int) -> str:
    return f"100m_E{BASE_E + CELL * col}_N{BASE_N + CELL * row}"


def cell_center(col: int, row: int) -> tuple[float, float]:
    """격자 중심(EPSG:5179)."""
    return BASE_E + CELL * col + CELL / 2, BASE_N + CELL * row + CELL / 2


def lonlat(easting: float, northing: float) -> tuple[float, float]:
    lon, lat = analysis_to_lonlat_array(np.array([easting]), np.array([northing]))
    return float(lon[0]), float(lat[0])


def level_of(score: float, bounds: Sequence[float]) -> int:
    value = float(np.float32(score))
    return 1 + sum(1 for bound in bounds if value >= bound)


@dataclass(frozen=True)
class Site:
    """시험용 지정·보호구역 도형 하나."""

    code: str
    name: str
    geometry: BaseGeometry
    designation: str = "사적"
    zone_kind: str = "designated"
    type: str | None = "tomb"
    era: str | None = None


def default_sites() -> list[Site]:
    """(1,1) 격자에 걸친 사적(지정+보호), 동쪽의 보물, 멀리 있는 자연유산."""
    east, north = BASE_E + CELL, BASE_N + CELL  # (1,1) 격자의 왼쪽 아래
    core = box(east + 10, north + 10, east + 90, north + 90)
    ring = box(east - 40, north - 40, east + 140, north + 140).difference(core)
    return [
        Site("S1", "시험용 사적 1", core, type="tomb", era="시험 시대"),
        Site("S1", "시험용 사적 1", ring, zone_kind="protection", type="tomb", era="시험 시대"),
        Site(
            "S2",
            "시험용 보물 2",
            box(BASE_E + 500, BASE_N + 100, BASE_E + 540, BASE_N + 140),
            designation="보물",
            type="buddhist",
        ),
        Site(
            "S3",
            "시험용 천연기념물 3",
            box(BASE_E + 700, BASE_N + 500, BASE_E + 720, BASE_N + 520),
            designation="천연기념물",
            type=None,
        ),
    ]


def cell_values(col: int, row: int) -> dict[str, Any]:
    """(col, row) 격자의 시험용 값. 점수·감점은 0.1의 배수다."""
    number = row * len(COLUMNS) + col
    scores = {
        "tomb": round(10 + 1.7 * number, 1),
        "buddhist": round(90 - 1.3 * number, 1),
        "fortress": round(3 + 1.1 * number, 1),
        "living": round(40 + 0.9 * number, 1),
    }
    tree = round((number % 7) * 1.5, 1)
    built = round((number % 5) * 0.8, 1)
    distance = round((number % 4) * 2.3, 1)
    elevation = 40.0 + 3.7 * number
    return {
        "elevation_m": elevation,
        "slope_deg": 1.0 + 0.6 * number,
        "relief_500m": 2.0 + 3.1 * number,
        "tpi_500m": -1.0,
        "dist_water_m": 60.0 + 37.0 * number,
        "dist_river_m": 500.0,
        "tree_fraction": 0.5,
        "crop_fraction": 0.2,
        "built_fraction": 0.1,
        "water_fraction": 0.0,
        "risk_score": round(5 + 1.9 * number, 1),
        "score": scores,
        "environment_score": round(8 + 1.8 * number, 1),
        "uncertainty_score": round(2 + 0.6 * number, 1),
        "tree": tree,
        "built": built,
        "distance": distance,
        "nearest": {
            "tomb": 100.0 + number,
            "buddhist": 200.0 + number,
            "fortress": 300.0 + number,
            "living": 400.0 + number,
        },
    }


@dataclass
class World:
    """`build_world`가 만드는 내용. 만들기 전에 값을 고쳐 여러 상황을 만든다."""

    analysis_id: str = DEFAULT_ID
    created_at: str = "2026-12-22T00:00:00Z"
    columns: Sequence[int] = COLUMNS
    rows: Sequence[int] = ROWS
    water: Sequence[tuple[int, int]] = WATER
    sites: Sequence[Site] = field(default_factory=default_sites)
    validate: bool = True
    overrides: Mapping[tuple[int, int], Mapping[str, Any]] = field(default_factory=dict)
    limitations: Sequence[str] = LIMITATIONS

    def cells(self) -> list[tuple[int, int]]:
        """features.parquet의 행 순서(북쪽부터, 서쪽부터)."""
        return [(col, row) for row in sorted(self.rows, reverse=True) for col in self.columns]

    def values(self, col: int, row: int) -> dict[str, Any]:
        return cell_values(col, row) | dict(self.overrides.get((col, row), {}))


def _corners(cells: Sequence[tuple[int, int]]) -> tuple[list[str], list[int], list[int]]:
    ids = [cell_id(col, row) for col, row in cells]
    easting = [BASE_E + CELL * col for col, _ in cells]
    northing = [BASE_N + CELL * row for _, row in cells]
    return ids, easting, northing


def _features_table(world: World) -> pa.Table:
    cells = world.cells()
    ids, easting, northing = _corners(cells)
    lon, lat = analysis_to_lonlat_array(
        np.array(easting, dtype=np.float64) + 50, np.array(northing, dtype=np.float64) + 50
    )
    columns: dict[str, pa.Array] = {
        "cell_id": pa.array(ids, pa.string()),
        "easting": pa.array(easting, pa.int32()),
        "northing": pa.array(northing, pa.int32()),
        "lon": pa.array(lon, pa.float64()),
        "lat": pa.array(lat, pa.float64()),
    }
    values = [world.values(col, row) for col, row in cells]
    for name in (
        "elevation_m",
        "slope_deg",
        "relief_500m",
        "tpi_500m",
        "dist_water_m",
        "dist_river_m",
        "tree_fraction",
        "crop_fraction",
        "built_fraction",
        "water_fraction",
    ):
        columns[name] = pa.array([v[name] for v in values], pa.float32())
    return pa.table(columns)


def _excluded_table(world: World) -> pa.Table:
    ids, easting, northing = _corners(world.water)
    return pa.table(
        {
            "cell_id": pa.array(ids, pa.string()),
            "easting": pa.array(easting, pa.int32()),
            "northing": pa.array(northing, pa.int32()),
            "reason": pa.array(["water"] * len(ids), pa.string()),
            "water_fraction": pa.array([0.9] * len(ids), pa.float32()),
        }
    )


def confidence_score(values: Mapping[str, Any]) -> float:
    """시험용 신뢰도 = 100 − 시 전체 감점 30 − 격자별 감점."""
    tenths = 1000 - 300 - sum(round(values[key] * 10) for key in ("tree", "built", "distance"))
    return float(tenths) / 10


def _dominant(scores: Mapping[str, float]) -> str:
    """점수가 가장 높은 유형. 같으면 TYPES에서 앞선 것."""
    return max(TYPES, key=lambda kind: (scores[kind], -TYPES.index(kind)))


def _risk_table(world: World) -> pa.Table:
    cells = world.cells()
    ids, _, _ = _corners(cells)
    values = [world.values(col, row) for col, row in cells]

    def floats(items: Sequence[float]) -> pa.Array:
        return pa.array(np.asarray(items, dtype=np.float32), pa.float32())

    def levels(scores: Sequence[float], bounds: Sequence[float]) -> pa.Array:
        return pa.array([level_of(s, bounds) for s in scores], pa.int8())

    dominant = [_dominant(v["score"]) for v in values]
    columns: dict[str, pa.Array] = {
        "cell_id": pa.array(ids, pa.string()),
        "risk_score": floats([v["risk_score"] for v in values]),
        "risk_level": levels([v["risk_score"] for v in values], RISK_BOUNDS),
        "dominant_type": pa.array(dominant, pa.string()),
    }
    for kind in TYPES:
        columns[f"score_{kind}"] = floats([v["score"][kind] for v in values])
    for prefix, component in (("env", "environment"), ("prox", "proximity"), ("rule", "rule")):
        for kind in TYPES:
            if component in COMPONENTS[kind]:
                base = {"env": 11.0, "prox": 33.0, "rule": 55.0}[prefix] + TYPES.index(kind)
                columns[f"{prefix}_{kind}"] = floats(
                    [base + 0.3 * (row * len(COLUMNS) + col) for col, row in cells]
                )
    confidence = [confidence_score(v) for v in values]
    columns["data_confidence"] = floats(confidence)
    columns["confidence_level"] = levels(confidence, CONFIDENCE_BOUNDS)
    for key, _, column in CELL_DEDUCTIONS:
        columns[column] = floats([v[key] for v in values])
    uncertainty = [v["uncertainty_score"] for v in values]
    columns["prediction_uncertainty"] = floats(uncertainty)
    columns["uncertainty_level"] = levels(uncertainty, UNCERTAINTY_BOUNDS)
    environment = [v["environment_score"] for v in values]
    columns["environment_score"] = floats(environment)
    columns["environment_level"] = levels(environment, RISK_BOUNDS)
    columns["in_designated"] = pa.array([False] * len(cells), pa.bool_())
    columns["in_protection"] = pa.array([False] * len(cells), pa.bool_())
    columns["nearest_site_m"] = floats([min(v["nearest"].values()) for v in values])
    columns["nearest_site_code"] = pa.array(["S1"] * len(cells), pa.string())
    for kind in TYPES:
        columns[f"nearest_{kind}_m"] = floats([v["nearest"][kind] for v in values])
    return pa.table(columns)


def _classes(bounds: Sequence[float]) -> list[dict[str, Any]]:
    edges = (0.0, *bounds, 100.0)
    return [
        {"level": i + 1, "label": LABELS[i], "min": edges[i], "max": edges[i + 1]} for i in range(5)
    ]


def factor_percents(kind: str, feature_index: int, bin_index: int) -> tuple[float, float]:
    """시험용 (area_percent, site_percent). 유형·피처·구간마다 다르고 소수 둘째 자리가 있다."""
    area = 3.0 + 10 * feature_index + bin_index + 0.24
    site = 4.0 + 20 * TYPES.index(kind) + 5 * feature_index + bin_index + 0.56
    return area, site


def _factors(kind: str) -> list[dict[str, Any]] | None:
    if "environment" not in COMPONENTS[kind]:
        return None
    result = []
    for number, (name, label, unit, edges, source) in enumerate(ENVIRONMENT_FEATURES):
        lows: list[float | None] = [None, *edges]
        highs: list[float | None] = [*edges, None]
        bins = []
        for index, (low, high) in enumerate(zip(lows, highs, strict=True)):
            area, site = factor_percents(kind, number, index)
            bins.append(
                {
                    "range_min": low,
                    "range_max": high,
                    "area_percent": area,
                    "site_percent": site,
                    "value": 0.5,
                }
            )
        result.append(
            {
                "feature": name,
                "name": label,
                "unit": unit,
                "source_id": source,
                "edges": list(edges),
                "boundary": "upper",
                "bins": bins,
            }
        )
    return result


def model_document(world: World) -> dict[str, Any]:
    count = len(world.cells())
    return {
        "analysis_id": world.analysis_id,
        "model_version": "risk-1.0",
        "feature_set_version": "features-1.0",
        "data_status": "simulated",
        "study_area": {
            "name": "시험용 범위",
            "bounds": [129.2, 35.82, 129.24, 35.86],
            "land_area_m2": count * CELL * CELL,
        },
        "grid": {"cell_size_m": 100, "crs": "EPSG:5179", "cell_count": count},
        "metrics": [
            {
                "key": key,
                "name": name,
                "description": f"시험용 {name} 설명",
                "column": column,
                "level_column": level,
                "classes": _classes(bounds),
            }
            for key, name, column, level, bounds in (
                ("risk", "종합 위험도", "risk_score", "risk_level", RISK_BOUNDS),
                (
                    "confidence",
                    "데이터 신뢰도",
                    "data_confidence",
                    "confidence_level",
                    CONFIDENCE_BOUNDS,
                ),
                (
                    "uncertainty",
                    "예측 불확실성",
                    "prediction_uncertainty",
                    "uncertainty_level",
                    UNCERTAINTY_BOUNDS,
                ),
            )
        ],
        "environment": {"key": "environment", "is_metric": False, "classes": _classes(RISK_BOUNDS)},
        "components": [
            {"key": key, "name": name, "description": f"시험용 {name} 설명"}
            for key, name in (
                ("environment", "환경 유사도"),
                ("proximity", "근접도"),
                ("rule", "입지 규칙"),
            )
        ],
        "heritage_types": [
            {
                "key": kind,
                "name": TYPE_NAMES[kind],
                "site_count": SITE_COUNTS[kind],
                "effective_site_count": SITE_COUNTS[kind] / 2,
                "weight": 0.25,
                "components": list(COMPONENTS[kind]),
                "small_sample": kind == "fortress",
                "decay_m": 2000.0,
                "environment_factors": _factors(kind),
            }
            for kind in TYPES
        ],
        "rule": {
            "types": ["living"],
            "description": "시험용 규칙 설명",
            "boundary": "upper",
            "features": [
                {
                    "feature": name,
                    "name": label,
                    "unit": unit,
                    "edges": list(edges),
                    "grades": list(grades),
                }
                for name, label, unit, edges, grades in RULE_FEATURES
            ],
            "source": {
                "title": "시험용 연구",
                "url": "https://example.invalid/rule.pdf",
                "citation": "시험용 인용",
            },
        },
        "confidence": {
            "start": 100.0,
            "note": "시험용",
            "city_deductions": [
                {"key": key, "label": label, "points": points, "scope": "city"}
                for key, label, points in CITY_DEDUCTIONS
            ],
            "cell_deductions": [
                {"key": key, "label": label, "scope": "cell", "column": column, "max_points": 20.0}
                for key, label, column in CELL_DEDUCTIONS
            ],
        },
        "terrain": [
            {"key": name, "name": label, "unit": unit, "source_id": source, "description": "시험용"}
            for name, label, unit, _, source in ENVIRONMENT_FEATURES
        ],
        "missing_inputs": [{"key": key, "name": name} for key, name, _ in MISSING_INPUTS],
        "sites": [],
        "limitations": list(world.limitations),
        "source_ids": list(SOURCE_IDS),
        "inputs": {},
        "parameters": {},
    }


def features_document() -> dict[str, Any]:
    """실제 features.json처럼 쓴 피처와 없는 입력이 한 목록에 있다."""

    def entry(
        name: str,
        status: str,
        unit: str | None,
        dataset: str | None,
        resolution_m: float | None,
        description: str,
    ) -> dict[str, Any]:
        return {
            "name": name,
            "status": status,
            "unit": unit,
            "source_dataset": dataset,
            "source_resolution_m": resolution_m,
            "description": description,
        }

    return {
        "feature_set_version": "features-1.0",
        "features": [
            entry("elevation_m", "available", "m", "cop_dem_glo30", 30.0, "시험용 표고 설명"),
            *(entry(key, "missing", None, None, None, why) for key, _, why in MISSING_INPUTS),
        ],
    }


def captured(seed: float) -> list[dict[str, Any]]:
    return [
        {"area_percent": area, "site_percent": seed + area, "low": seed, "high": seed + 2 * area}
        for area in (5, 15, 35, 65)
    ]


def validation_document(world: World) -> dict[str, Any]:
    """실제 validation.json처럼 API.md에 없는 키도 담는다(API가 빼야 한다)."""
    comparisons = [
        {
            "key": "random",
            "name": "무작위(면적 비율)",
            "captured": [
                {"area_percent": area, "site_percent": float(area), "low": None, "high": None}
                for area in (5, 15, 35, 65)
            ],
        },
        {"key": "proximity_only", "name": "근접도만 쓴 경우", "captured": captured(2.0)},
    ]

    def group(extra: Mapping[str, Any]) -> dict[str, Any]:
        return {
            **extra,
            "site_count": 9,
            "block_count": 3,
            "full": captured(1.0),
            "proximity_only": captured(2.0),
            "environment_only": captured(3.0),
        }

    return {
        "analysis_id": world.analysis_id,
        "method": "5km 블록을 하나씩 빼고 다시 계산",
        "block_size_m": 5000,
        "site_count": 232,
        "block_count": 36,
        "buffer_m": 1000,
        "representative_buffer_m": 1000,
        "interval_percent": 90,
        "bootstrap_runs": 2000,
        "seed": 1,
        "captured": captured(1.0),
        "comparisons": comparisons,
        "differences": [],
        "types": [],
        "other_buffers": [],
        "by_distance": [
            {
                "buffer_m": buffer,
                "full": captured(1.0),
                "proximity_only": captured(2.0),
                "environment_only": captured(3.0),
                "sites_left_min": 7,
            }
            for buffer in (0, 1000, 2000, 3000, 5000)
        ],
        "by_year": [
            {
                "known_until": year,
                "known_count": 100 + year % 100,
                "later": group({}),
                "later_apart": group({"min_distance_m": 1000}),
            }
            for year in (1975, 1985, 1995, 2005)
        ],
        "sites_without_designation_year": 0,
        "findings": ["시험용 해석 문장"],
        "caveats": ["시험용 주의 문장"],
        "rank_correlations": [],
        "rank_correlation_note": "시험용",
    }


def _multi(geometry: BaseGeometry) -> MultiPolygon:
    if isinstance(geometry, MultiPolygon):
        return geometry
    assert isinstance(geometry, Polygon)
    return MultiPolygon([geometry])


def _write_context(path: Path, world: World) -> None:
    boundary = gpd.GeoDataFrame(
        {"name": ["시험용 경주시"]},
        geometry=[_multi(box(BASE_E, BASE_N, BASE_E + 1000, BASE_N + 600))],
        crs="EPSG:5179",
    )
    boundary.to_file(path, layer="boundary", driver="GPKG")
    sites = list(world.sites)
    heritage = gpd.GeoDataFrame(
        {
            "heritage_code": [s.code for s in sites],
            "name": [s.name for s in sites],
            "designation_name": [s.designation for s in sites],
            "zone_kind": [s.zone_kind for s in sites],
            "type": [s.type for s in sites],
            "era": [s.era for s in sites],
        },
        geometry=[_multi(s.geometry) for s in sites],
        crs="EPSG:5179",
    )
    if not sites:
        heritage = heritage.astype(
            {c: "object" for c in heritage.columns if c != heritage.geometry.name}
        )
        heritage.to_file(path, layer="heritage", driver="GPKG", geometry_type="MultiPolygon")
    else:
        heritage.to_file(path, layer="heritage", driver="GPKG")


def tile_content(name: str) -> bytes:
    """시험용 지도 파일 내용. 진짜 타일이 아니며 구간 요청을 확인할 만큼 길고 위치마다 다르다."""
    if name == "grid.pmtiles":
        return b"PMTiles\x03" + bytes(i * 7 % 251 for i in range(4096))
    collection = {"type": "FeatureCollection", "name": f"시험용 {name}", "features": []}
    return (json.dumps(collection, ensure_ascii=False) + "\n").encode("utf-8")


def _catalog() -> dict[str, Any]:
    def entry(dataset_id: str, title: str, attribution: list[str] | None) -> dict[str, Any]:
        return {
            "dataset_id": dataset_id,
            "title": title,
            "source_org": "시험용 기관",
            "source_url": None,
            "license": None,
            "license_status": "unconfirmed",
            "attribution": attribution,
            "valid_time": None,
            "crs": None,
            "geometry_type": None,
            "record_unit": "건",
            "spatial_resolution": None,
            "data_status": "simulated",
            "sensitive_level": "public",
            "spatial_extent": "시험용 범위",
            "processing_crs": None,
            "processing": "시험용 한계 문장 하나.",
            "position_error": None,
            "in_analysis": True,
            "purpose": "시험용 연구",
            "exclusion_reason": None,
            "notes": None,
        }

    return {
        "schema_version": 1,
        "datasets": [
            entry("khs_designated_boundary", "시험용 경계", ["출처: 시험용 기관"]),
            entry("khs_heritage_attributes", "시험용 속성", None),
        ],
    }


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def outputs_of(data_dir: Path) -> list[str]:
    """build 폴더에 있는 산출물의 상대 경로."""
    build = data_dir / "build"
    return sorted(
        p.relative_to(build).as_posix()
        for p in build.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    )


def write_manifest(data_dir: Path, world: World, names: Sequence[str] | None = None) -> None:
    """지금 디스크에 있는 파일의 해시로 manifest를 쓴다. 시험에서 파일을 바꾼 뒤에도 쓴다."""
    build = data_dir / "build"
    entries = {}
    for name in names if names is not None else outputs_of(data_dir):
        data = (build / name).read_bytes()
        entries[name] = {"sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}
    manifest = {
        "analysis_id": world.analysis_id,
        "created_at": world.created_at,
        "model_version": "risk-1.0",
        "feature_set_version": "features-1.0",
        "data_status": "simulated",
        "cell_count": len(world.cells()),
        "inputs": {key: {"retrieved_at": value, "files": {}} for key, value in RETRIEVED.items()},
        "outputs": entries,
        "limitations": list(world.limitations),
    }
    (build / "manifest.json").write_bytes(_json_bytes(manifest))


def build_world(data_dir: Path, world: World | None = None) -> World:
    """`data_dir/build`와 `data_dir/catalog`를 만든다. 만든 내용(`World`)을 돌려준다."""
    world = world or World()
    build = data_dir / "build"
    tiles = build / "tiles"
    tiles.mkdir(parents=True, exist_ok=True)
    pq.write_table(_features_table(world), build / "features.parquet")
    pq.write_table(_excluded_table(world), build / "excluded_cells.parquet")
    pq.write_table(_risk_table(world), build / "risk.parquet")
    (build / "features.json").write_bytes(_json_bytes(features_document()))
    (build / "risk_model.json").write_bytes(_json_bytes(model_document(world)))
    validation = build / "validation.json"
    if world.validate:
        validation.write_bytes(_json_bytes(validation_document(world)))
    else:
        validation.unlink(missing_ok=True)
    (build / "context.gpkg").unlink(missing_ok=True)
    _write_context(build / "context.gpkg", world)
    for name in TILE_NAMES:
        (tiles / name).write_bytes(tile_content(name))
    catalog = data_dir / "catalog"
    catalog.mkdir(parents=True, exist_ok=True)
    (catalog / "datasets.json").write_bytes(_json_bytes(_catalog()))
    write_manifest(data_dir, world)
    return world


def read_json(data_dir: Path, name: str) -> Any:
    return json.loads((data_dir / "build" / name).read_bytes())


def cell_polygon_5179(col: int, row: int) -> Polygon:
    east, north = BASE_E + CELL * col, BASE_N + CELL * row
    return box(east, north, east + CELL, north + CELL)
