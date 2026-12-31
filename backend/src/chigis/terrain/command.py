"""`python -m chigis.terrain`의 실행.

받아 둔 Copernicus DEM(`cop_dem_glo30`)을 화면 좌표의 타일로 바꿔 `data/terrain/`에 `terrain.json`과
`terrain.pmtiles`를 만든다. 분석 결과(`data/build`)는 읽지도 바꾸지도 않는다. 원본이 받은 기록과
다르면 멈춘다. 같은 원본이면 `created_at`을 뺀 모든 바이트가 같다.
"""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, ManifestError, changed_files, read_manifest
from chigis.catalog.store import catalog_path, load_catalog, raw_dir
from chigis.geo.features import DEM_DATASET
from chigis.histmap.pmtiles import pack
from chigis.risk.outputs import json_bytes, write_files
from chigis.terrain.encoding import STEP_M
from chigis.terrain.errors import TerrainError
from chigis.terrain.render import MAX_ZOOM, MIN_ZOOM, read_elevation, render
from chigis.terrain.result import (
    DIRNAME,
    DOCUMENT_NAME,
    TILE_SIZE,
    TILES_NAME,
    TerrainDocument,
    TerrainSource,
    TerrainTiles,
)

DEM_OUTPUT: Final = "dem.tif"
SIZE_LIMIT_BYTES: Final = 15_000_000
"""타일 파일이 이보다 크면 알린다(줄이는 방법은 정해지지 않았다)."""
NOTES: Final = (
    "이 높이는 땅만이 아니라 나무와 건물의 높이를 포함한 표면입니다. "
    "산림과 도심에서 실제 지면보다 높게 보입니다.",
    "자료가 덮지 않은 곳({city}에서 약 5km 밖)은 0m로 평평하게 보입니다.",
)
_FETCH_HINT: Final = f"backend 폴더에서 `uv run chigis fetch --only {DEM_DATASET}`를 실행하세요."

Report = Callable[[str], None]


def read_source(data_dir: Path) -> tuple[Path, TerrainSource]:
    """받아 둔 표고 파일과 그 출처. 받은 기록(해시)이나 자료 목록이 없거나 다르면 멈춘다."""
    folder = raw_dir(data_dir, DEM_DATASET)
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as error:
        raise TerrainError(
            f"표고 자료의 받은 기록을 읽을 수 없습니다: {error} {_FETCH_HINT}"
        ) from error
    if manifest is None:
        raise TerrainError(f"받은 표고 자료가 없습니다. {_FETCH_HINT}")
    digests = {entry.path: entry.sha256 for entry in manifest.files}
    if DEM_OUTPUT not in digests or changed_files(manifest, folder):
        raise TerrainError(f"표고 파일이 받은 기록과 다릅니다. {_FETCH_HINT}")
    records = {record.dataset_id: record for record in load_catalog(catalog_path(data_dir))}
    record = records.get(DEM_DATASET)
    if record is None:
        raise TerrainError(f"자료 목록(datasets.json)에 {DEM_DATASET} 항목이 없습니다.")
    source = TerrainSource(
        dataset_id=DEM_DATASET,
        title=record.title,
        attribution=list(record.attribution or []),
        file_sha256=digests[DEM_OUTPUT],
    )
    return folder / DEM_OUTPUT, source


def run_terrain(data_dir: Path, report: Report) -> tuple[TerrainDocument, bytes]:
    """결과 문서와 타일 파일의 내용을 만든다. 아무 파일도 쓰지 않는다."""
    path, source = read_source(data_dir)
    elevation = read_elevation(path)
    rendered = render(elevation, report)
    west, south, east, north = (round(value, 7) for value in elevation.coverage)
    coverage = (west, south, east, north)
    content = pack(
        rendered.tiles,
        bounds=coverage,
        metadata={"name": source.title, "attribution": " ".join(source.attribution)},
    )
    city = region.current().names.ko
    document = TerrainDocument(
        schema_version=1,
        created_at=datetime.now(UTC).replace(microsecond=0),
        encoding="terrarium",
        tile_size=TILE_SIZE,
        vertical_step_m=STEP_M,
        elevation_range_m=(rendered.low, rendered.high),
        coverage=coverage,
        source=source,
        notes=[note.format(city=city) for note in NOTES],
        tiles=TerrainTiles(
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            min_zoom=MIN_ZOOM,
            max_zoom=MAX_ZOOM,
            count=len(rendered.tiles),
            bounds=coverage,
        ),
    )
    return document, content


def write_outputs(data_dir: Path, document: TerrainDocument, content: bytes) -> Path:
    """타일과 문서를 함께 바꾼다. 서버는 문서의 해시와 다른 타일을 내주지 않는다."""
    folder = data_dir / DIRNAME
    write_files(
        folder,
        {TILES_NAME: content, DOCUMENT_NAME: json_bytes(document.model_dump(mode="json"))},
    )
    return folder
