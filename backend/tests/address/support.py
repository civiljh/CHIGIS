"""주소 찾기 시험용 가짜 자료.

도로·동·리 이름과 번호, 좌표는 모두 지어낸 것이며 실제 주소와 관계가 없다. 좌표는 OSM 시험용
경계(사각형) 안의 직선이다. 시험로는 번호 1에 약 10m씩 동쪽으로 가고, 길 북쪽 10m에 건물이 있다.
"""

import shutil
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import httpx
import numpy as np
from shapely.geometry import Polygon, box

from chigis.address import snapshot_files as files
from chigis.address.records import (
    AddressRow,
    BuildingRow,
    HouseRow,
    LotRow,
    Names,
    RoadLine,
)
from chigis.catalog.manifest import Manifest
from chigis.config import REPO_ROOT
from chigis.geo.crs import lonlat_to_analysis, lonlat_to_analysis_array
from chigis.ingest.address_sources import fetch_buildings, fetch_juso, fetch_roads
from chigis.ingest.context import DatasetOutcome, FetchContext, SilentReporter
from chigis.ingest.files import describe_output_file, write_manifest
from chigis.ingest.http import PoliteClient
from tests.ingest import osm_support

A = "471300000001"  # 시험로
B = "471300000002"  # 시험로30번길(시험로 30번 자리에서 북쪽)
C = "471300000003"  # 가상길(도로 선이 없다)
D = "471300000004"  # 시험남로(시험로 남쪽 50m, 지번이 시험로와 섞여 있다)
DONG = "4713010100"  # 가상동
RI = "4713025001"  # 가상읍 가상리

RETRIEVED_AT = datetime(2026, 12, 20, 1, 2, 3, tzinfo=UTC)

LAT = 35.84
WEST_END = 129.2
METER_LON, METER_LAT = 1 / 90_300, 1 / 110_950


def on_a(meters: float, north: float = 0.0) -> tuple[float, float]:
    """시험로를 따라 `meters`m, 북쪽으로 `north`m."""
    return (round(WEST_END + meters * METER_LON, 6), round(LAT + north * METER_LAT, 6))


def on_b(meters: float, east: float = 0.0) -> tuple[float, float]:
    lon = WEST_END + (300 + east) * METER_LON
    return (round(lon, 6), round(LAT + meters * METER_LAT, 6))


def _address(
    road: str,
    main: int,
    sub: int,
    town: str,
    lot: tuple[int, int],
    name: str = "",
    mountain: int = 0,
) -> AddressRow:
    return AddressRow(road, 0, main, sub, town, mountain, lot[0], lot[1], "00000", name)


NAMED = {10: "시험 마을회관", 20: "(주)가상산업", 30: "가상초등학교"}

ADDRESSES = [
    *[_address(A, n, 0, DONG, (100 + n, 0), NAMED.get(n, "")) for n in range(1, 81)],
    _address(A, 10, 1, DONG, (110, 1)),
    *[_address(B, n, 0, DONG, (300 + n, 0)) for n in range(1, 11)],
    *[_address(C, n, 0, RI, (4 + n, 0)) for n in range(1, 4)],
    *[_address(D, n, 0, DONG, (100 + n, 2)) for n in range(1, 41)],
    # 산 지번이라 가까운 지번이 없고, 같은 도로의 건물(가상리)은 가상동에서 멀다 → 가상동의 범위
    _address(C, 5, 0, DONG, (500, 0), mountain=1),
    _address(C, 9, 0, RI, (12, 3), mountain=1),
    _address(C, 11, 0, RI, (20, 0)),
    _address(C, 12, 0, RI, (21, 0)),
]
ADDRESSES.sort(key=lambda row: row.key)

LOTS = [
    LotRow(A, 0, 4, 0, DONG, 0, 900, 1),
    LotRow(C, 0, 1, 0, RI, 1, 12, 5),
]

BUILDING_AT: dict[tuple[str, int], tuple[float, float]] = {
    **{(A, n): on_a(10 * n, 10) for n in range(2, 81, 2)},
    **{(D, n): on_a(10 * n, -40) for n in range(2, 41, 2)},
    (C, 11): (129.25, 35.86),
    (C, 12): (129.251, 35.861),
}
BUILDINGS = sorted(
    BuildingRow(road, 0, main, 0, lon, lat, 1) for (road, main), (lon, lat) in BUILDING_AT.items()
)

NAMES = Names(
    {A: "시험로", B: "시험로30번길", C: "가상길", D: "시험남로"},
    {DONG: ("가상동", ""), RI: ("가상읍", "가상리")},
)

# 시험로는 가운데 5m 틈이 있는 두 조각이다.
LINES = [
    RoadLine(1, "시험로", [on_a(0), on_a(450)]),
    RoadLine(2, "시험로", [on_a(455), on_a(900)]),
    RoadLine(3, "시험로30번길", [on_b(0), on_b(200)]),
    RoadLine(4, "시험남로", [on_a(0, -50), on_a(400, -50)]),
]

HOUSES = [
    HouseRow(A, 10, 0, *on_a(105, 10)),
    HouseRow(A, 11, 0, *on_a(110, 10)),
    HouseRow(B, 5, 0, *on_b(50, 10)),
]


def write_snapshot_files(data_dir: Path, dataset_id: str, contents: dict[str, bytes]) -> None:
    folder = files.snapshot_folder(data_dir, dataset_id)
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in contents.items():
        (folder / name).write_bytes(content)
    readme = f"# 시험용\n\n{files.retrieved_line(RETRIEVED_AT)}\n"
    (folder / files.README_NAME).write_text(readme, encoding="utf-8")


def write_snapshots(
    data_dir: Path,
    *,
    addresses: list[AddressRow] = ADDRESSES,
    lots: list[LotRow] = LOTS,
    names: Names = NAMES,
    buildings: list[BuildingRow] = BUILDINGS,
    lines: list[RoadLine] = LINES,
    houses: list[HouseRow] = HOUSES,
) -> None:
    write_snapshot_files(
        data_dir,
        files.JUSO_ID,
        {
            files.ADDRESSES_NAME: files.csv_gz(AddressRow._fields, addresses),
            files.LOTS_NAME: files.csv_gz(LotRow._fields, lots),
            files.NAMES_NAME: files.names_json(names),
        },
    )
    write_snapshot_files(
        data_dir,
        files.SBIZ_ID,
        {files.BUILDINGS_NAME: files.csv_gz(BuildingRow._fields, buildings)},
    )
    write_snapshot_files(
        data_dir,
        files.ROADS_ID,
        {
            files.ROADS_NAME: files.roads_geojson_gz(lines),
            files.HOUSES_NAME: files.csv_gz(HouseRow._fields, houses),
        },
    )


def write_catalog(data_dir: Path) -> None:
    """저장소의 카탈로그(설명만 있다)를 그대로 쓴다."""
    shutil.copytree(REPO_ROOT / "data" / "catalog", data_dir / "catalog", dirs_exist_ok=True)


def city_box() -> Polygon:
    """OSM 시험용 경계를 감싸는 네모(EPSG:5179)."""
    lon = np.array([osm_support.WEST, osm_support.EAST, osm_support.EAST, osm_support.WEST])
    lat = np.array([osm_support.SOUTH, osm_support.SOUTH, osm_support.NORTH, osm_support.NORTH])
    east, north = lonlat_to_analysis_array(lon, lat)
    return box(east.min(), north.min(), east.max(), north.max())


def write_boundary(data_dir: Path) -> None:
    """`chigis fetch`가 만드는 것과 같은 모양의 시 경계와 수집 기록."""
    folder = data_dir / "raw" / "osm_gyeongju"
    folder.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame({"name": ["시험 경계"]}, geometry=[city_box()], crs=5179)
    frame.to_file(folder / "boundary.gpkg", driver="GPKG", layer="boundary")
    manifest = Manifest(
        manifest_version=1,
        dataset_id="osm_gyeongju",
        retrieved_at=RETRIEVED_AT,
        record_count=1,
        counts={"boundary": 1},
        files=[describe_output_file(folder, "boundary.gpkg")],
        inputs={},
        quality=[],
        notes=["시험용"],
        details={},
        tool_version="0.0-test",
    )
    write_manifest(folder / "manifest.json", manifest)


def context(data_dir: Path, *, force: bool = False) -> FetchContext:
    refuse = httpx.MockTransport(lambda request: httpx.Response(500))
    return FetchContext(
        data_dir=data_dir,
        client=PoliteClient(transport=refuse),
        reporter=SilentReporter(),
        tool_version="0.0-test",
        force=force,
    )


def fetch_sources(data_dir: Path, *, force: bool = False) -> list[DatasetOutcome]:
    ctx = context(data_dir, force=force)
    with ctx.client:
        return [fetch_juso(ctx), fetch_buildings(ctx), fetch_roads(ctx)]


def build_world(data_dir: Path) -> None:
    """자리를 만들 수 있는 상태: 스냅샷, 카탈로그, 시 경계, 받아 둔 세 자료."""
    write_snapshots(data_dir)
    write_catalog(data_dir)
    write_boundary(data_dir)
    fetch_sources(data_dir)


def entrance_file(folder: Path) -> Path:
    """지어낸 공식 출입구 파일.

    시험로 1(좌표)·2(좌표 없음)·3(출입구 둘)과, 주소 목록에 없는 주소 1,000줄이다.
    """

    def line(main: int, xy: tuple[float, float] | None, serial: int = 1) -> str:
        x, y = ("", "") if xy is None else (f"{xy[0]:.2f}", f"{xy[1]:.2f}")
        cells = ["47130", str(serial), DONG, "경상북도", "경주시", "가상동", A, "시험로", "0",
                 str(main), "0", "", "00000", "", "0", "", x, y]  # fmt: skip
        return "|".join(cells)

    spot = lonlat_to_analysis(*on_a(10, 30))
    lines = [line(1, spot), line(2, None), line(3, spot, 9), line(3, spot, 2)]
    lines += [line(1000 + n, spot) for n in range(1000)]
    path = folder / "entrc_gyeongbuk.txt"
    path.write_bytes("\n".join(lines).encode("cp949"))
    return path
