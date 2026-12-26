"""구역 분석 시험용 도우미. 인공 자료만 쓰며 실제 자료처럼 보이는 값은 만들지 않는다."""

import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import analysis_to_lonlat_array
from chigis.i18n.language import Language
from chigis.zone.analyze import analyze_shape
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import ZoneShape
from chigis.zone.models import (
    HERITAGE_TYPE_KEYS,
    AnalysisInfo,
    ClassDefinition,
    DevelopmentConditions,
    PolygonGeometry,
    ZoneAnalysis,
)

REPO_ROOT: Final = Path(__file__).resolve().parents[3]
API_DOC: Final = REPO_ROOT / "docs" / "API.md"

_JSON_BLOCK: Final = re.compile(r"```json\n(.*?)```", re.DOTALL)


def api_section(number: int) -> str:
    """docs/API.md에서 `## {number}.`로 시작하는 장의 본문."""
    text = API_DOC.read_text(encoding="utf-8")
    start = text.index(f"\n## {number}. ")
    following = re.search(r"\n## \d+\. ", text[start + 1 :])
    end = start + 1 + following.start() if following else len(text)
    return text[start:end]


def api_json_blocks(number: int) -> list[Any]:
    """장 안의 ```json 블록을 순서대로 읽는다."""
    return [json.loads(block) for block in _JSON_BLOCK.findall(api_section(number))]


# 허가·안전·부재를 단정하는 말. "불확실성"처럼 "확실"이 들어간 낱말은 걸리지 않게 한다.
_ASSERTIVE: Final = re.compile(r"허가됨|허가받|안전|유적이 없|적합|(?<!불)확실|문제 ?없")


def assert_no_assertions(text: str) -> None:
    """문구가 허가, 안전, 유적 부재를 단정하지 않는지 확인한다."""
    found = _ASSERTIVE.search(text)
    assert found is None, f"단정하는 말 {found.group(0)!r}이(가) 있습니다: {text!r}"


# --- 도형 만들기 -----------------------------------------------------------------------------
# 격자가 EPSG:5179의 100m 배수라서 손으로 계산하는 시험은 5179 좌표로 구역을 정하고, 경위도로
# 바꿔 요청을 만든다. 경위도 직사각형은 격자와 어긋나 손계산이 되지 않는다.

BASE_E: Final = 1_155_000  # 경주 시내 부근. chigis.geo.crs가 받는 범위 안이어야 한다.
BASE_N: Final = 1_761_000

Point5179 = tuple[float, float]


def rectangle(west: float, south: float, east: float, north: float) -> list[Point5179]:
    """닫힌 직사각형 고리(반시계). 좌표는 EPSG:5179의 미터."""
    return [(west, south), (east, south), (east, north), (west, north), (west, south)]


def circle(cx: float, cy: float, radius: float, vertices: int) -> list[Point5179]:
    """꼭짓점이 `vertices`개인 닫힌 원 모양 고리(점은 vertices + 1개)."""
    angles = np.linspace(0.0, 2 * np.pi, vertices, endpoint=False)
    ring = [(cx + radius * float(np.cos(a)), cy + radius * float(np.sin(a))) for a in angles]
    return [*ring, ring[0]]


def to_lonlat(ring: Sequence[Point5179]) -> list[tuple[float, float]]:
    """EPSG:5179 고리를 소수 10자리의 경위도 고리로 바꾼다."""
    easting = np.array([p[0] for p in ring], dtype=np.float64)
    northing = np.array([p[1] for p in ring], dtype=np.float64)
    lon, lat = analysis_to_lonlat_array(easting, northing)
    return [(round(float(a), 10), round(float(b), 10)) for a, b in zip(lon, lat, strict=True)]


def polygon_geometry(shell: Sequence[Point5179], *holes: Sequence[Point5179]) -> PolygonGeometry:
    """EPSG:5179 고리들로 요청의 `geometry`를 만든다."""
    rings = [to_lonlat(shell), *[to_lonlat(hole) for hole in holes]]
    return PolygonGeometry(type="Polygon", coordinates=rings)


# --- 인공 격자와 유산 ------------------------------------------------------------------------
# 모두 손으로 계산하려고 만든 값이며 실제 분석 결과가 아니다(data_status="simulated").

CELL: Final = 100
LABELS: Final = ("매우 낮음", "낮음", "보통", "높음", "매우 높음")
BOUNDS: Final[Mapping[str, tuple[float, float, float, float]]] = {
    "risk": (35.0, 65.0, 85.0, 95.0),
    "confidence": (20.0, 40.0, 60.0, 80.0),
    "uncertainty": (5.0, 10.0, 20.0, 30.0),
}
ANALYSIS: Final = AnalysisInfo(
    analysis_id="R1-test000000",
    created_at=datetime(2026, 12, 20, 3, 0, tzinfo=UTC),
    model_version="risk-1.0",
    feature_set_version="features-1.0",
    data_status="simulated",
)
_SCORE_COLUMNS: Final = (
    "risk_score",
    "data_confidence",
    "prediction_uncertainty",
    "environment_score",
    *(f"score_{key}" for key in HERITAGE_TYPE_KEYS),
)
_LEVEL_OF: Final = {
    "risk_level": ("risk", "risk_score"),
    "confidence_level": ("confidence", "data_confidence"),
    "uncertainty_level": ("uncertainty", "prediction_uncertainty"),
    "environment_level": ("risk", "environment_score"),
}


def make_classes() -> dict[str, list[ClassDefinition]]:
    classes = {}
    for key, bounds in BOUNDS.items():
        edges = (0.0, *bounds, 100.0)
        classes[key] = [
            ClassDefinition(level=i + 1, label=LABELS[i], min=edges[i], max=edges[i + 1])
            for i in range(5)
        ]
    return classes


def level_of(metric: str, score: float) -> int:
    return 1 + sum(1 for bound in BOUNDS[metric] if float(np.float32(score)) >= bound)


def cell_corner(col: int, row: int) -> tuple[int, int]:
    """(col, row)번째 격자의 왼쪽 아래 모서리. (0, 0)은 BASE_E, BASE_N이다."""
    return BASE_E + CELL * col, BASE_N + CELL * row


def cell_id(col: int, row: int) -> str:
    easting, northing = cell_corner(col, row)
    return f"100m_E{easting}_N{northing}"


def cell(col: int, row: int, **values: float) -> dict[str, Any]:
    """분석 격자 한 칸. 주지 않은 값은 고정값이고, 등급은 주지 않으면 점수에서 정한다."""
    easting, northing = cell_corner(col, row)
    record: dict[str, Any] = {
        "cell_id": cell_id(col, row),
        "easting": easting,
        "northing": northing,
        "elevation_m": 50.0,
        "slope_deg": 5.0,
        "dist_water_m": 200.0,
        **dict.fromkeys(_SCORE_COLUMNS, 50.0),
        "data_confidence": 60.0,
        "prediction_uncertainty": 8.0,
    }
    record.update(values)
    for level_column, (metric, score_column) in _LEVEL_OF.items():
        record.setdefault(level_column, level_of(metric, record[score_column]))
    return record


def cells_frame(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """실제 산출물과 같은 형식(좌표 int32, 점수 float32, 등급 int8)의 표."""
    frame = pd.DataFrame(list(records))
    return frame.astype(
        {
            "easting": "int32",
            "northing": "int32",
            "elevation_m": "float32",
            "slope_deg": "float32",
            "dist_water_m": "float32",
            **dict.fromkeys(_SCORE_COLUMNS, "float32"),
            **dict.fromkeys(_LEVEL_OF, "int8"),
        }
    )


def water(col: int, row: int, reason: str = "water") -> dict[str, Any]:
    easting, northing = cell_corner(col, row)
    return {
        "cell_id": cell_id(col, row),
        "easting": easting,
        "northing": northing,
        "reason": reason,
    }


def excluded_frame(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    frame = pd.DataFrame(list(records), columns=["cell_id", "easting", "northing", "reason"])
    return frame.astype({"easting": "int32", "northing": "int32"})


def site(
    code: str,
    geometry: BaseGeometry,
    *,
    zone_kind: str = "designated",
    name: str | None = None,
    designation: str = "사적",
    heritage_type: str | None = None,
    era: str | None = None,
) -> dict[str, Any]:
    """유산 도형 한 행(EPSG:5179). 이름에 "시험용"을 넣어 실제 유산과 섞이지 않게 한다."""
    return {
        "heritage_code": code,
        "name": name or f"시험용 유산 {code}",
        "designation_name": designation,
        "zone_kind": zone_kind,
        "type": heritage_type,
        "era": era,
        "geometry": geometry,
    }


def heritage_frame(rows: Sequence[Mapping[str, Any]]) -> gpd.GeoDataFrame:
    columns = [
        "heritage_code",
        "name",
        "designation_name",
        "zone_kind",
        "type",
        "era",
        "geometry",
    ]
    return gpd.GeoDataFrame(list(rows), columns=columns, geometry="geometry", crs="EPSG:5179")


def flat_grid(cols: int, rows: int, **values: float) -> list[dict[str, Any]]:
    """(0, 0)에서 시작하는 cols × rows 격자. 모든 칸의 값이 같다."""
    return [cell(col, row, **values) for row in range(rows) for col in range(cols)]


def make_context(
    cells: Sequence[Mapping[str, Any]] | None = None,
    *,
    excluded: Sequence[Mapping[str, Any]] = (),
    heritage: Sequence[Mapping[str, Any]] = (),
    limitations: Sequence[str] = ("시험용 자료의 한계 문장이다.",),
    source_ids: Sequence[str] = ("test_source",),
) -> ZoneContext:
    return ZoneContext(
        cells=cells_frame(flat_grid(10, 10) if cells is None else cells),
        excluded=excluded_frame(excluded),
        heritage=heritage_frame(heritage),
        classes=make_classes(),
        analysis=ANALYSIS,
        limitations=limitations,
        source_ids=source_ids,
    )


# --- 도형으로 바로 분석하기 -------------------------------------------------------------------


def analyze_polygon(context: ZoneContext, polygon: Polygon, **conditions: Any) -> ZoneAnalysis:
    """EPSG:5179 다각형을 경위도로 바꾸지 않고 분석한다. 면적이 정확해야 하는 시험에 쓴다."""
    return analyze_polygon_in("ko", context, polygon, **conditions)


def analyze_polygon_in(
    language: Language, context: ZoneContext, polygon: Polygon, /, **conditions: Any
) -> ZoneAnalysis:
    """`analyze_polygon`과 같고 문장의 언어를 고른다."""
    shape = ZoneShape(
        polygon=polygon,
        area_m2=float(polygon.area),
        perimeter_m=float(polygon.length),
        center=(129.2, 35.8),
        bounds=(129.19, 35.79, 129.21, 35.81),
    )
    return analyze_shape(
        shape,
        name="시험 구역",
        buffer_m=500,
        conditions=DevelopmentConditions.model_validate(
            {"development_type": "housing", **conditions}
        ),
        context=context,
        now=datetime(2026, 12, 26, 3, 0, tzinfo=UTC),
        language=language,
    )
