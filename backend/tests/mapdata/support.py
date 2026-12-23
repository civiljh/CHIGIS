"""지도 자료 시험용 인공 자료.

모든 좌표와 값은 시험을 위해 지어낸 것이며 실제 분석 결과가 아니다. 위치만 경주 시내
부근(EPSG:5179 E1155000, N1760000)에 둬서 좌표 범위 검사를 통과하게 한다. 유산 코드는 실제
번호와 겹치지 않는 9로 시작하는 관리번호를 쓰고 이름에 "시험용"을 넣는다.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, cast

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray
from shapely.geometry import LineString, Polygon, box

from chigis.geo.grid import GridSpec
from chigis.geo.vectors import read_boundary
from chigis.risk.analysis import analysis_id
from chigis.risk.heritage_types import TYPE_ORDER
from chigis.risk.inputs import analysis_hashes
from chigis.risk.levels import CONFIDENCE, RISK, UNCERTAINTY, levels_of
from chigis.risk.sites import load_heritage
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn

E0: Final = geo_syn.E0
N0: Final = geo_syn.N0
CELL: Final = 100
CODES: Final = tuple(risk_syn.fake_code("11", serial) for serial in range(1, 6))
SCORE_COLUMNS: Final = (
    "risk_score",
    "prediction_uncertainty",
    "environment_score",
    *(f"score_{kind.value}" for kind in TYPE_ORDER),
)


def corners(
    columns: Sequence[int], rows: Sequence[int]
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """(열, 행) 번호의 모든 조합을 왼쪽 아래 모서리 좌표로. 북쪽부터, 서쪽부터."""
    pairs = [(col, row) for row in sorted(rows, reverse=True) for col in sorted(columns)]
    easting = np.array([E0 + CELL * col for col, _ in pairs], dtype=np.int64)
    northing = np.array([N0 + CELL * row for _, row in pairs], dtype=np.int64)
    return easting, northing


def cell_ids(easting: NDArray[np.int64], northing: NDArray[np.int64]) -> list[str]:
    return GridSpec(CELL).cell_ids(easting, northing)


def random_scores(count: int, seed: int = 5) -> dict[str, NDArray[np.float32]]:
    """0.1점 단위의 지어낸 점수."""
    generator = np.random.default_rng(seed)
    return {
        name: (generator.integers(0, 1001, size=count) / 10).astype(np.float32)
        for name in SCORE_COLUMNS
    }


def risk_table(
    easting: NDArray[np.int64],
    northing: NDArray[np.int64],
    scores: Mapping[str, NDArray[np.float32]] | None = None,
) -> pa.Table:
    """`chigis.risk.outputs.check_risk_table`을 통과하는 지어낸 결과 표."""
    count = easting.size
    values = dict(random_scores(count))
    values.update(scores or {})
    tree = (np.arange(count) % 7) * 15  # 0.1점 단위의 정수
    built = (np.arange(count) % 5) * 8
    distance = (np.arange(count) % 4) * 23
    confidence = ((1000 - 300 - tree - built - distance) / 10).astype(np.float32)

    def floats(items: Any) -> pa.Array:
        return pa.array(np.asarray(items, dtype=np.float32), pa.float32())

    def levels(items: NDArray[np.float32], bounds: tuple[float, ...]) -> pa.Array:
        return pa.array(levels_of(items, bounds), pa.int8())

    columns: dict[str, pa.Array] = {"cell_id": pa.array(cell_ids(easting, northing), pa.string())}
    for name in SCORE_COLUMNS:
        columns[name] = floats(values[name])
    columns["data_confidence"] = floats(confidence)
    columns["deduct_tree"] = floats(tree / 10)
    columns["deduct_built"] = floats(built / 10)
    columns["deduct_distance"] = floats(distance / 10)
    columns["risk_level"] = levels(values["risk_score"], RISK.bounds)
    columns["confidence_level"] = levels(confidence, CONFIDENCE.bounds)
    columns["uncertainty_level"] = levels(values["prediction_uncertainty"], UNCERTAINTY.bounds)
    columns["environment_level"] = levels(values["environment_score"], RISK.bounds)
    for number, kind in enumerate(TYPE_ORDER):
        columns[f"nearest_{kind.value}_m"] = floats(np.full(count, 500.0 + 10 * number))
    columns["nearest_site_m"] = floats(np.full(count, 500.0))
    return pa.table(columns)


def default_zones() -> list[risk_syn.Zone]:
    """지정+보호(고분), 보호만(불교), 자연유산, 작은 면."""
    core = box(E0 + 120, N0 + 120, E0 + 180, N0 + 180)
    ring = cast(Polygon, box(E0 + 80, N0 + 80, E0 + 220, N0 + 220).difference(core))
    return [
        risk_syn.Zone(CODES[0], "designated", core, "사적", "시험용 고분"),
        risk_syn.Zone(CODES[0], "protection", ring, "사적", "시험용 고분"),
        risk_syn.Zone(
            CODES[1], "protection", box(E0 + 500, N0 + 100, E0 + 540, N0 + 140), "보물", "시험용 탑"
        ),
        risk_syn.Zone(
            CODES[2],
            "designated",
            box(E0 + 700, N0 + 500, E0 + 720, N0 + 520),
            "천연기념물",
            "시험용 나무",
        ),
        risk_syn.Zone(
            CODES[3],
            "designated",
            box(E0 + 900, N0 + 900, E0 + 900.6, N0 + 900.6),
            "문화유산자료",
            "시험용 비석",
        ),
    ]


def default_types() -> dict[str, str | None]:
    return {CODES[0]: "tomb", CODES[1]: "buddhist", CODES[2]: None, CODES[3]: "living"}


def default_attributes() -> dict[str, dict[str, Any]]:
    zones = {zone.code: zone for zone in default_zones()}
    attributes = {
        code: risk_syn.attribute(name=zone.name, designation=zone.designation_name)
        for code, zone in zones.items()
    }
    attributes[CODES[1]]["era"] = None
    attributes[CODES[2]] = risk_syn.attribute(
        name="시험용 나무", designation="천연기념물", major="자연유산", mid=None, minor=None, era=""
    )
    return attributes


def default_lines() -> list[tuple[str, LineString]]:
    return [
        ("river", LineString([(E0 - 500, N0 - 300), (E0 + 3000, N0 - 300)])),
        ("stream", LineString([(E0 + 200, N0 + 100), (E0 + 200, N0 + 900)])),
        ("stream", LineString([(E0 + 8000, N0), (E0 + 8000, N0 + 900)])),  # 경계에서 먼 하천
    ]


@dataclass
class World:
    """`write_world`가 만드는 자료. 만들기 전에 값을 고쳐 여러 상황을 만든다."""

    columns: Sequence[int] = tuple(range(8))
    rows: Sequence[int] = tuple(range(6))
    water: Sequence[tuple[int, int]] = ((8, 0), (8, 1), (9, 0))
    zones: Sequence[risk_syn.Zone] = field(default_factory=default_zones)
    types: Mapping[str, str | None] = field(default_factory=default_types)
    attributes: Mapping[str, Mapping[str, Any]] = field(default_factory=default_attributes)
    lines: Sequence[tuple[str, LineString]] = field(default_factory=default_lines)
    scores: Mapping[str, NDArray[np.float32]] | None = None
    validate: bool = False

    def corners(self) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
        return corners(self.columns, self.rows)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def raw_files(data_dir: Path) -> dict[str, Path]:
    raw = data_dir / "raw"
    return {
        "osm_gyeongju/boundary.gpkg": raw / "osm_gyeongju" / "boundary.gpkg",
        "osm_gyeongju/waterways.gpkg": raw / "osm_gyeongju" / "waterways.gpkg",
        "khs_designated_boundary/boundary.gpkg": raw / "khs_designated_boundary" / "boundary.gpkg",
        "khs_heritage_attributes/attributes.json": (
            raw / "khs_heritage_attributes" / "attributes.json"
        ),
    }


def _write_raw(data_dir: Path, world: World) -> None:
    files = raw_files(data_dir)
    geo_syn.write_boundary(files["osm_gyeongju/boundary.gpkg"])
    geo_syn.write_waterways(files["osm_gyeongju/waterways.gpkg"], world.lines)
    risk_syn.write_boundary(files["khs_designated_boundary/boundary.gpkg"], world.zones)
    risk_syn.write_attributes(files["khs_heritage_attributes/attributes.json"], world.attributes)


def _write_grid(build: Path, world: World) -> None:
    easting, northing = world.corners()
    pq.write_table(
        pa.table(
            {
                "cell_id": pa.array(cell_ids(easting, northing), pa.string()),
                "easting": pa.array(easting.astype(np.int32)),
                "northing": pa.array(northing.astype(np.int32)),
            }
        ),
        build / "features.parquet",
    )
    water_e = np.array([E0 + CELL * col for col, _ in world.water], dtype=np.int64)
    water_n = np.array([N0 + CELL * row for _, row in world.water], dtype=np.int64)
    pq.write_table(
        pa.table(
            {
                "cell_id": pa.array(cell_ids(water_e, water_n), pa.string()),
                "easting": pa.array(water_e.astype(np.int32)),
                "northing": pa.array(water_n.astype(np.int32)),
                "reason": pa.array(["water"] * len(world.water), pa.string()),
            }
        ),
        build / "excluded_cells.parquet",
    )
    outputs = {
        key: {"file": name, "rows": rows, "sha256": sha256(build / name)}
        for key, name, rows in (
            ("features", "features.parquet", easting.size),
            ("excluded_cells", "excluded_cells.parquet", len(world.water)),
        )
    }
    write_json(build / "features.json", {"feature_set_version": "features-1.0", "outputs": outputs})


def model_document(data_dir: Path, world: World) -> dict[str, Any]:
    """지금 디스크에 있는 입력으로 만든 `risk_model.json`(분석 ID 규칙은 분석 단계와 같다)."""
    build = data_dir / "build"
    files = raw_files(data_dir)
    parameters = {"validation": {"enabled": world.validate}, "note": "시험용"}
    hashes = analysis_hashes(
        sha256(build / "features.parquet"),
        sha256(build / "excluded_cells.parquet"),
        load_heritage(
            files["khs_designated_boundary/boundary.gpkg"],
            files["khs_heritage_attributes/attributes.json"],
        ),
        read_boundary(files["osm_gyeongju/boundary.gpkg"]),
    )
    inputs: dict[str, dict[str, Any]] = {}
    for key, path in files.items():
        dataset, name = key.split("/")
        inputs.setdefault(dataset, {"retrieved_at": None, "files": {}})["files"][name] = sha256(
            path
        )
    easting, _ = world.corners()
    return {
        "analysis_id": analysis_id(hashes, parameters),
        "model_version": "risk-1.0",
        "feature_set_version": "features-1.0",
        "data_status": "simulated",
        "grid": {"cell_size_m": CELL, "crs": "EPSG:5179", "cell_count": int(easting.size)},
        "sites": [{"code": code, "type": kind} for code, kind in world.types.items()],
        "limitations": ["시험용 한계"],
        "inputs": inputs,
        "parameters": parameters,
    }


def write_world(data_dir: Path, world: World | None = None) -> World:
    """`data_dir/raw`와 `data_dir/build`(격자·위험도 결과)를 만든다. manifest는 만들지 않는다."""
    world = world or World()
    build = data_dir / "build"
    build.mkdir(parents=True, exist_ok=True)
    _write_raw(data_dir, world)
    _write_grid(build, world)
    easting, northing = world.corners()
    pq.write_table(risk_table(easting, northing, world.scores), build / "risk.parquet")
    model = model_document(data_dir, world)
    write_json(build / "risk_model.json", model)
    if world.validate:
        write_json(build / "validation.json", {"analysis_id": model["analysis_id"]})
    return world
