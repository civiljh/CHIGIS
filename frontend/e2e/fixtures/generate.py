"""E2E용 가짜 분석 자료를 만든다. 실제 분석 결과가 아니며(data_status "simulated") 수치와 유산 이름은 지어낸 것이다.

실행(백엔드 가상환경의 geopandas·pyogrio를 쓴다):
    cd backend && uv run python ../frontend/e2e/fixtures/generate.py
결과는 이 폴더에 덮어쓴다. 전체 200KB 이하.
"""

import json
from pathlib import Path
from typing import Final

import geopandas as gpd
import pyogrio
import shapely

HERE: Final = Path(__file__).resolve().parent
# 격자는 실제(100m)보다 훨씬 큰 칸으로 만들어 시험에서 색을 읽기 쉽게 한다.
WEST, SOUTH, WIDTH, HEIGHT = 129.04, 35.72, 0.05, 0.04
COLUMNS, ROWS = 8, 6
EXCLUDED: Final = (5, 2)  # 수면: 격자가 없고 빗금만 있다
VERSION: Final = "e2e000000001"


def bounds(i: int, j: int) -> tuple[float, float, float, float]:
    west, south = WEST + i * WIDTH, SOUTH + j * HEIGHT
    return (round(west, 6), round(south, 6), round(west + WIDTH, 6), round(south + HEIGHT, 6))


def ring(west: float, south: float, east: float, north: float) -> list[list[float]]:
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


def values(i: int, j: int) -> dict[str, int]:
    pick = lambda items, k: items[k % len(items)]  # noqa: E731
    result = {
        "risk": pick((10, 45, 70, 90, 97), i + 2 * j),
        "confidence": pick((10, 30, 50, 70, 90), 2 * i + j),
        "uncertainty": pick((2, 7, 15, 25, 40), i + 3 * j),
        "environment": pick((10, 45, 70, 90, 97), 3 * i + j),
        "tomb": pick((97, 70, 45, 10), i + j),
        "buddhist": pick((10, 45, 70, 90), i + 3 * j),
        "fortress": pick((45, 10, 90, 70), 2 * i + j),
        "living": pick((70, 97, 10, 45), i + 2 * j),
    }
    # 화면 가운데 아래(화면 시험이 색을 읽는 곳): 지표마다 색이 달라야 한다.
    if (i, j) == (4, 2):
        result.update(risk=97, confidence=70, uncertainty=25, environment=70, tomb=45, buddhist=70, fortress=10, living=90)
    # 지도 가운데(Enter로 고르는 곳)
    if (i, j) == (4, 3):
        result.update(risk=70, confidence=50, uncertainty=15, environment=45, tomb=70, buddhist=45, fortress=10, living=45)
    return result


def cells() -> list[dict[str, object]]:
    return [
        {"cell_id": f"100m_E{(10000 + i) * 100}_N{(17000 + j) * 100}", "e": 10000 + i, "n": 17000 + j,
         "bounds": bounds(i, j), "values": values(i, j)}
        for j in range(ROWS)
        for i in range(COLUMNS)
        if (i, j) != EXCLUDED
    ]


def write_tiles(items: list[dict[str, object]]) -> None:
    frame = gpd.GeoDataFrame(
        [{"e": cell["e"], "n": cell["n"], **cell["values"]} for cell in items],
        geometry=[shapely.box(*cell["bounds"]) for cell in items],
        crs="EPSG:4326",
    )
    path = HERE / "grid.pmtiles"
    path.unlink(missing_ok=True)
    pyogrio.write_dataframe(frame, path, driver="PMTiles", layer="grid", MINZOOM=8, MAXZOOM=13)


def collection(features: list[dict[str, object]]) -> dict[str, object]:
    return {"type": "FeatureCollection", "features": features}


def feature(geometry_type: str, coordinates: object, **properties: object) -> dict[str, object]:
    return {"type": "Feature", "properties": properties, "geometry": {"type": geometry_type, "coordinates": coordinates}}


def heritage(code: str, name: str, designation: str, zone: str, kind: str | None) -> dict[str, object]:
    return {"code": code, "name": name, "designation": designation, "zone": zone, "type": kind}


def layers() -> dict[str, dict[str, object]]:
    west, south, east, north = bounds(2, 4)
    designated = ring(west + 0.015, south + 0.012, east - 0.015, north - 0.012)
    protection = ring(west + 0.008, south + 0.006, east - 0.008, north - 0.006)
    first_center = [(west + east) / 2, (south + north) / 2]
    other = bounds(6, 0)
    second_ring = ring(other[0] + 0.02, other[1] + 0.015, other[2] - 0.02, other[3] - 0.015)
    second_center = [(other[0] + other[2]) / 2, (other[1] + other[3]) / 2]
    first = heritage("00000000000000001", "시험용 유산 1", "사적", "designated", "tomb")
    second = heritage("00000000000000002", "시험용 유산 2", "보물", "designated", "buddhist")
    return {
        "boundary": collection([feature("LineString", ring(129.04, 35.72, 129.44, 35.96))]),
        "excluded": collection([feature("Polygon", [ring(*bounds(*EXCLUDED))], reason="water")]),
        "waterways": collection(
            [feature("LineString", [[129.05, 35.93], [129.09, 35.86], [129.11, 35.8], [129.16, 35.73]], kind="river", name="시험용 하천")]
        ),
        "heritage": collection(
            [
                feature("Polygon", [designated], **first),
                feature("Polygon", [protection], **{**first, "zone": "protection"}),
                feature("Polygon", [second_ring], **second),
            ]
        ),
        "heritage_points": collection([feature("Point", first_center, **first), feature("Point", second_center, **second)]),
    }


def classes(edges: tuple[int, int, int, int]) -> list[dict[str, object]]:
    labels = ("매우 낮음", "낮음", "보통", "높음", "매우 높음")
    limits = (0, *edges, 100)
    return [{"level": k + 1, "label": labels[k], "min": limits[k], "max": limits[k + 1]} for k in range(5)]


def meta() -> dict[str, object]:
    types = (("tomb", "고분·묘", 40, False), ("buddhist", "불교유산", 60, False),
             ("fortress", "성곽·관아", 8, True), ("living", "생활·생산·기타", 30, False))
    return {
        "analysis": {"analysis_id": "E2E-0000000001", "created_at": "2026-12-20T03:00:00Z",
                     "model_version": "risk-1.0", "feature_set_version": "features-1.0", "data_status": "simulated"},
        "study_area": {"name": "경주시", "bounds": [128.97, 35.63, 129.56, 36.08], "land_area_m2": 10_000_000},
        "grid": {"cell_size_m": 100, "crs": "EPSG:5179", "cell_count": COLUMNS * ROWS - 1},
        "layers": {
            "grid": {"url": f"/tiles/grid.pmtiles?v={VERSION}", "min_zoom": 8, "max_zoom": 13},
            **{name: {"url": f"/tiles/{name}.geojson?v={VERSION}"}
               for name in ("boundary", "excluded", "waterways", "heritage", "heritage_points")},
        },
        "metrics": [
            {"key": "risk", "name": "종합 위험도", "description": "시험용 설명", "classes": classes((35, 65, 85, 95))},
            {"key": "confidence", "name": "데이터 신뢰도", "description": "시험용 설명", "classes": classes((20, 40, 60, 80))},
            {"key": "uncertainty", "name": "예측 불확실성", "description": "시험용 설명", "classes": classes((5, 10, 20, 30))},
        ],
        "heritage_types": [
            {"key": key, "name": name, "site_count": count, "weight": 0.25,
             "components": ["proximity"] if small else ["environment", "proximity"], "small_sample": small}
            for key, name, count, small in types
        ],
        "validation": None,
        "limitations": ["시험용 한계 문장입니다."],
        "sources": [{"dataset_id": "e2e_fixture", "title": "시험용 자료", "attribution": ["시험용 출처 표기"], "retrieved_at": None}],
        "missing_inputs": [{"key": "geology", "name": "지질", "reason": "시험용 지질 자료가 없는 이유입니다."}],
        "model_comparison": None,
    }


def write_json(name: str, value: object) -> None:
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main() -> None:
    items = cells()
    write_tiles(items)
    for name, layer in layers().items():
        write_json(f"{name}.geojson", layer)
    write_json("meta.json", meta())
    write_json("cells.json", {"cells": items, "excluded": [bounds(*EXCLUDED)]})


if __name__ == "__main__":
    main()
