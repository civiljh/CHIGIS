"""과거 지도 시험용 가짜 도엽과 가짜 그림 서버. 실제 지도 그림은 쓰지 않는다."""

import hashlib
import json
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile
from shapely.geometry import MultiPolygon, Polygon

from chigis.geo.crs import analysis_to_lonlat_array, lonlat_to_analysis_array
from chigis.geo.grid import GridSpec
from chigis.histmap.fetch import fetch_history, image_name
from chigis.histmap.georef import pixel_to_tokyo, tokyo_to_wgs84
from chigis.histmap.sheets import Atlas, Checkpoint, Extension, Inset, Sheet
from chigis.histmap.texts import DATASET_ID
from chigis.ingest.context import FetchContext
from chigis.ingest.http import PoliteClient
from tests.data_support import FIXED_NOW, FakeClock, RecordingReporter

# 시험용 도엽 두 장은 경주 근처의 0.01° 칸 두 개를 차지한다(도쿄 측지계).
WEST, MIDDLE, EAST = 129.20, 129.21, 129.22
SOUTH, NORTH = 35.80, 35.81
# 그림 300×260 안의 (40, 30)–(240, 230)이 도곽이다. 여백은 검정이라 새어 나오면 눈에 띈다.
IMAGE_SIZE = (300, 260)
LEFT, TOP, FRAME = 40, 30, 200
MARGIN_GRAY, LINE_GRAY = 0, 20
# 서쪽·동쪽 도엽의 바둑판 밝기. 서로 겹치지 않는다.
WEST_GRAYS, EAST_GRAYS = (110, 140), (170, 200)
BLOCK = 25


def fake_image(grays: tuple[int, int], *, east_strip: int = 0) -> NDArray[np.uint8]:
    """여백 검정, 1화소 도곽선, 안쪽은 `BLOCK` 화소 바둑판. `east_strip`만큼 선 밖으로 잇는다."""
    width, height = IMAGE_SIZE
    image = np.full((height, width), MARGIN_GRAY, dtype=np.uint8)
    right, bottom = LEFT + FRAME, TOP + FRAME
    columns, rows = np.meshgrid(np.arange(width), np.arange(height))
    checker = ((columns - LEFT) // BLOCK + (rows - TOP) // BLOCK) % 2
    inside = (columns >= LEFT) & (columns <= right + east_strip) & (rows >= TOP) & (rows <= bottom)
    image[inside] = np.where(checker == 0, grays[0], grays[1]).astype(np.uint8)[inside]
    image[TOP, LEFT : right + 1] = LINE_GRAY
    image[bottom, LEFT : right + 1] = LINE_GRAY
    image[TOP : bottom + 1, LEFT] = LINE_GRAY
    if not east_strip:
        image[TOP : bottom + 1, right] = LINE_GRAY
    return image


def jpeg_bytes(image: NDArray[np.uint8], *, quality: int = 95) -> bytes:
    """원본처럼 세 밴드 JPEG."""
    height, width = image.shape
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile() as memory:
            with memory.open(
                driver="JPEG", width=width, height=height, count=3, dtype="uint8", QUALITY=quality
            ) as target:
                target.write(np.stack([image] * 3))
            return bytes(memory.read())


def make_sheet(sheet_id: str, west: float, east: float, **changes: object) -> Sheet:
    base = Sheet(
        sheet_id=sheet_id,
        name="試",
        name_ko=f"시험{sheet_id[-1]}",
        size=IMAGE_SIZE,
        surveyed=1915,
        revised=1936,
        west=west,
        south=SOUTH,
        east=east,
        north=NORTH,
        top_left=(LEFT, TOP),
        top_right=(LEFT + FRAME, TOP),
        bottom_left=(LEFT, TOP + FRAME),
        bottom_right=(LEFT + FRAME, TOP + FRAME),
        inset=Inset(left=2, top=2, right=2, bottom=2),
        reference_sha256="0" * 64,
    )
    return replace(base, **changes)  # type: ignore[arg-type]


WEST_SHEET = make_sheet("aa000aa0001", WEST, MIDDLE)
EAST_SHEET = make_sheet("aa000aa0002", MIDDLE, EAST)
# 동쪽 도엽이 도곽선 밖 30px까지 이어진 경우. y<150인 줄만 밖으로 쓴다.
EXTENDED_EAST_SHEET = replace(
    EAST_SHEET, extension=Extension(max_px=30, steps=((150, float("inf")),))
)


def fake_images() -> dict[str, bytes]:
    return {
        WEST_SHEET.sheet_id: jpeg_bytes(fake_image(WEST_GRAYS)),
        EAST_SHEET.sheet_id: jpeg_bytes(fake_image(EAST_GRAYS)),
    }


@dataclass(frozen=True)
class Request:
    url: str
    start: float
    end: float
    user_agent: str | None


@dataclass
class FakeImageServer:
    """도엽 ID별 그림을 돌려주는 가짜 IIIF 서버."""

    clock: FakeClock
    images: dict[str, bytes]
    requests: list[Request] = field(default_factory=list)
    refuse_from: int | None = None
    refusal_status: int = 403
    response: Callable[[str], httpx.Response | None] | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        start = self.clock.now
        self.clock.now += 0.5
        url = str(request.url)
        self.requests.append(Request(url, start, self.clock.now, request.headers.get("user-agent")))
        if self.refuse_from is not None and len(self.requests) >= self.refuse_from:
            return httpx.Response(self.refusal_status)
        sheet_id = request.url.raw_path.decode("ascii").split("/")[3].split("%2F")[0]
        if self.response is not None:
            made = self.response(sheet_id)
            if made is not None:
                return made
        return httpx.Response(200, content=self.images[sheet_id])


@dataclass
class FetchRig:
    clock: FakeClock
    server: FakeImageServer
    data_dir: Path
    reporter: RecordingReporter = field(default_factory=RecordingReporter)
    clients: list[PoliteClient] = field(default_factory=list)

    def new_run(self, *, force: bool = False) -> FetchContext:
        client = PoliteClient(
            transport=httpx.MockTransport(self.server),
            clock=self.clock.monotonic,
            sleep=self.clock.sleep,
            now=lambda: FIXED_NOW,
        )
        self.clients.append(client)
        return FetchContext(
            data_dir=self.data_dir,
            client=client,
            reporter=self.reporter,
            tool_version="0.0-test",
            force=force,
        )

    def close(self) -> None:
        for client in self.clients:
            client.close()


def make_fetch_rig(data_dir: Path, images: dict[str, bytes] | None = None) -> FetchRig:
    clock = FakeClock()
    server = FakeImageServer(clock, fake_images() if images is None else images)
    return FetchRig(clock=clock, server=server, data_dir=data_dir)


def read_bands(data: bytes) -> NDArray[np.uint8]:
    """WebP·JPEG 바이트를 (밴드, 행, 열)로 읽는다."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile(data) as memory, memory.open() as source:
            return np.asarray(source.read(), dtype=np.uint8)


# --- 타일 만들기 시험용 자료 ----------------------------------------------------------------------

# WGS84 상자. 서쪽 끝은 가짜 도엽(129.1978–129.2178)보다 넓고, 동쪽 SEA_WEST부터는 바다다.
CITY_WEST, CITY_SOUTH, CITY_EAST, CITY_NORTH = 129.196, 35.8035, 129.216, 35.8115
SEA_WEST = 129.210
RESERVOIR = (129.2030, 35.8080)
_CELL = 100


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _box_5179(west: float, south: float, east: float, north: float) -> tuple[int, ...]:
    """WGS84 상자를 덮는 100m 격자에 맞춘 5179 범위."""
    lon = np.array([west, east, west, east])
    lat = np.array([south, south, north, north])
    easting, northing = lonlat_to_analysis_array(lon, lat)
    return (
        int(easting.min() // _CELL * _CELL),
        int(northing.min() // _CELL * _CELL),
        int(-(-easting.max() // _CELL) * _CELL),
        int(-(-northing.max() // _CELL) * _CELL),
    )


def city_polygon() -> Polygon:
    lon = [CITY_WEST, CITY_EAST, CITY_EAST, CITY_WEST]
    lat = [CITY_SOUTH, CITY_SOUTH, CITY_NORTH, CITY_NORTH]
    easting, northing = lonlat_to_analysis_array(np.array(lon), np.array(lat))
    return Polygon(zip(easting, northing, strict=True))


def grid_cells() -> tuple[dict[str, NDArray[Any]], dict[str, NDArray[np.int64]]]:
    """(육지 격자, 제외 격자)의 왼쪽 아래 좌표와 중심 경위도."""
    west, south, east, north = _box_5179(CITY_WEST, CITY_SOUTH, CITY_EAST, CITY_NORTH)
    columns, rows = np.meshgrid(np.arange(west, east, _CELL), np.arange(south, north, _CELL))
    easting = columns.ravel().astype(np.int64)
    northing = rows.ravel().astype(np.int64)
    center_e = np.asarray(easting + _CELL / 2, dtype=np.float64)
    center_n = np.asarray(northing + _CELL / 2, dtype=np.float64)
    lon, lat = analysis_to_lonlat_array(center_e, center_n)
    reservoir_e, reservoir_n = lonlat_to_analysis_array(
        np.array([RESERVOIR[0]]), np.array([RESERVOIR[1]])
    )
    water = (lon >= SEA_WEST) | (
        (np.abs(center_e - reservoir_e[0]) <= _CELL) & (np.abs(center_n - reservoir_n[0]) <= _CELL)
    )
    land: dict[str, NDArray[Any]] = {"easting": easting[~water], "northing": northing[~water]}
    land |= {"lon": lon[~water], "lat": lat[~water]}
    return land, {"easting": easting[water], "northing": northing[water]}


def write_build(data_dir: Path) -> None:
    build = data_dir / "build"
    build.mkdir(parents=True, exist_ok=True)
    grid = GridSpec(_CELL)
    land, excluded = grid_cells()
    land_table = {
        "cell_id": pa.array(grid.cell_ids(land["easting"], land["northing"]), pa.string()),
        "easting": pa.array(land["easting"].astype(np.int32)),
        "northing": pa.array(land["northing"].astype(np.int32)),
        "lon": pa.array(land["lon"]),
        "lat": pa.array(land["lat"]),
    }
    excluded_table = {
        "cell_id": pa.array(grid.cell_ids(excluded["easting"], excluded["northing"]), pa.string()),
        "easting": pa.array(excluded["easting"].astype(np.int32)),
        "northing": pa.array(excluded["northing"].astype(np.int32)),
    }
    outputs = {}
    for key, name, table in (
        ("features", "features.parquet", land_table),
        ("excluded_cells", "excluded_cells.parquet", excluded_table),
    ):
        pq.write_table(pa.table(table), build / name)
        rows = len(table["easting"])
        outputs[key] = {"file": name, "rows": rows, "sha256": _sha256(build / name)}
    (build / "features.json").write_text(json.dumps({"outputs": outputs}), encoding="utf-8")


def write_boundary(data_dir: Path) -> None:
    path = data_dir / "raw" / "osm_gyeongju" / "boundary.gpkg"
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame(
        {"name": ["시험용 경계"]}, geometry=[MultiPolygon([city_polygon()])], crs="EPSG:5179"
    )
    frame.to_file(path, layer="boundary", driver="GPKG")


def write_originals(data_dir: Path, images: dict[str, bytes], sheets: tuple[Sheet, ...]) -> None:
    """원본을 저장 폴더에 놓고 수집 도구로 기록한다(파일이 있으므로 요청하지 않는다)."""
    folder = data_dir / "raw" / DATASET_ID
    folder.mkdir(parents=True, exist_ok=True)
    for sheet in sheets:
        (folder / image_name(sheet)).write_bytes(images[sheet.sheet_id])
    rig = make_fetch_rig(data_dir, images)
    fetch_history(rig.new_run(), sheets)
    rig.close()
    assert rig.server.requests == []


def _checkpoint(sheet: Sheet, pixel: tuple[float, float], offset: float) -> Checkpoint:
    """지도 위치보다 서쪽으로 `offset`m 떨어진 곳을 '실제 봉우리'로 둔다."""
    x, y = np.array([pixel[0]]), np.array([pixel[1]])
    easting, northing = lonlat_to_analysis_array(*tokyo_to_wgs84(*pixel_to_tokyo(sheet, x, y)))
    target = (float(easting[0]) - offset, float(northing[0]))
    return Checkpoint(sheet.sheet_id, pixel, target)


def fake_atlas(*, expected: float = 30.0) -> Atlas:
    sheets = (WEST_SHEET, EAST_SHEET)
    points = tuple(_checkpoint(sheet, (LEFT + 50, TOP + 90), 30.0) for sheet in sheets)
    return Atlas(sheets, points, expected_median_m=expected, expected_max_m=expected)


def write_world(data_dir: Path) -> None:
    write_originals(data_dir, fake_images(), (WEST_SHEET, EAST_SHEET))
    write_boundary(data_dir)
    write_build(data_dir)
