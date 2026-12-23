"""`chigis build`의 지도 자료 단계 (docs/API.md 2장, ADR-0002).

읽은 입력과 만든 내용을 모두 확인한 다음에야 파일을 바꾼다. 확인에 실패하면 이전 파일이 그대로
남는다. 바꾸기 직전에 manifest를 지우므로 중간에 멈춰도 서버는 섞인 결과를 쓰지 않는다. manifest는
호출한 쪽이 이 단계 다음에 쓴다.
"""

import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Final

from chigis.mapdata.checks import check_heritage_layers
from chigis.mapdata.context import verify_context, write_context
from chigis.mapdata.inputs import MapInputs, load_map_inputs
from chigis.mapdata.layers import (
    boundary_geojson,
    excluded_geojson,
    heritage_geojson,
    heritage_points_geojson,
    waterways_geojson,
)
from chigis.mapdata.tiles import grid_frame, tile_scores, verify_grid_tiles, write_grid_tiles
from chigis.risk.manifest import remove_manifest
from chigis.risk.outputs import write_files

TILES_FOLDER: Final = "tiles"
GRID_TILES: Final = f"{TILES_FOLDER}/grid.pmtiles"
HERITAGE_LAYER: Final = f"{TILES_FOLDER}/heritage.geojson"
HERITAGE_POINTS: Final = f"{TILES_FOLDER}/heritage_points.geojson"
CONTEXT_FILE: Final = "context.gpkg"
# manifest의 `outputs`에 적는 이름(build 폴더 기준 상대 경로)
MAP_OUTPUTS: Final = (
    GRID_TILES,
    f"{TILES_FOLDER}/boundary.geojson",
    f"{TILES_FOLDER}/excluded.geojson",
    f"{TILES_FOLDER}/waterways.geojson",
    HERITAGE_LAYER,
    HERITAGE_POINTS,
    CONTEXT_FILE,
)

Report = Callable[[str], None]


def _reference_layers(inputs: MapInputs) -> dict[str, bytes]:
    layers = {
        f"{TILES_FOLDER}/boundary.geojson": boundary_geojson(inputs.city),
        f"{TILES_FOLDER}/excluded.geojson": excluded_geojson(
            inputs.excluded_easting, inputs.excluded_northing, inputs.excluded_reasons
        ),
        f"{TILES_FOLDER}/waterways.geojson": waterways_geojson(inputs.waterways, inputs.city),
        HERITAGE_LAYER: heritage_geojson(inputs.shapes),
        HERITAGE_POINTS: heritage_points_geojson(inputs.shapes),
    }
    check_heritage_layers(layers[HERITAGE_LAYER], layers[HERITAGE_POINTS], inputs.shapes)
    return layers


def _context_bytes(inputs: MapInputs, scratch: Path) -> bytes:
    path = scratch / CONTEXT_FILE
    write_context(path, inputs.city, inputs.city_name, inputs.shapes)
    verify_context(path, inputs.city, inputs.city_name, inputs.shapes)
    return path.read_bytes()


def _tile_bytes(inputs: MapInputs, scratch: Path) -> bytes:
    scores = tile_scores(inputs.table)
    path = scratch / "grid.pmtiles"  # 파일 이름이 타일셋 이름이 되어 바이트에 들어간다.
    write_grid_tiles(grid_frame(inputs.easting, inputs.northing, scores), path)
    verify_grid_tiles(path, inputs.easting, inputs.northing)
    return path.read_bytes()


def build_map_data(raw_dir: Path, build_dir: Path, report: Report) -> tuple[str, ...]:
    """지도 타일, 참고 레이어, context.gpkg를 만들고 manifest에 적을 상대 경로를 돌려준다."""
    inputs = load_map_inputs(raw_dir, build_dir)
    # GDAL의 임시 파일은 작업 폴더에서 만들고, 완성한 내용만 build 폴더로 옮긴다.
    with tempfile.TemporaryDirectory(prefix="chigis-maps-") as folder:
        scratch = Path(folder)
        files = _reference_layers(inputs)
        files[CONTEXT_FILE] = _context_bytes(inputs, scratch)
        codes = len({shape.code for shape in inputs.shapes})
        report(
            f"참고 레이어 5개와 {CONTEXT_FILE}: 지정·보호구역 {len(inputs.shapes):,}건"
            f"(유산 {codes:,}건)"
        )
        files[GRID_TILES] = _tile_bytes(inputs, scratch)
        report(f"격자 타일 {inputs.table.num_rows:,}칸(줌 8–13)")
    (build_dir / TILES_FOLDER).mkdir(parents=True, exist_ok=True)
    remove_manifest(build_dir)
    write_files(build_dir, {name: files[name] for name in MAP_OUTPUTS})
    return MAP_OUTPUTS
