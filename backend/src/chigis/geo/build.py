"""도시의 100m 격자와 공간 피처를 산출한다.

    uv run python -m chigis.geo.build --data-dir <자료 폴더>

`<자료 폴더>/raw`의 입력 자료를 읽어 `<자료 폴더>/build`에 세 파일을 쓴다.

- `features.parquet`: 분석에 쓰는 격자(격자 중심이 경계 안이고 수면이 절반 미만)와 피처
- `excluded_cells.parquet`: 경계 안이지만 수면이라 분석에서 뺀 격자
- `features.json`: 버전·격자 정의·피처 정의·입력 파일 SHA-256·피처 통계·위 두 표의 행 수와 SHA-256

세 파일은 함께 바뀐다. 임시 파일에 모두 쓰고 저장 전 검사를 통과해야만 이름을 바꾸며, 이름을
바꾸는 도중에 실패하면 이전 파일로 되돌린다. 입력이 같으면 두 표는 언제 실행해도 같다.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO, Final

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray

from chigis import region
from chigis.geo.crs import ANALYSIS_CRS, analysis_to_lonlat_array
from chigis.geo.errors import FeatureValidationError, GeoError, InputDataError
from chigis.geo.features import (
    AVAILABLE_FEATURES,
    DEM_DATASET,
    DEM_PIXEL_M,
    EXCLUSION_REASON_WATER,
    FEATURE_DEFINITIONS,
    FEATURE_SET_VERSION,
    FRACTION_CODES,
    LANDCOVER_DATASET,
    LANDCOVER_PIXEL_M,
    NEIGHBORHOOD_RADIUS_M,
    OSM_DATASET,
    WORK_MARGIN_M,
)
from chigis.geo.grid import DEFAULT_CELL_SIZE, CellSet, GridExtent, GridSpec, cells_with_center_in
from chigis.geo.rasters import (
    DEM_LABEL,
    LANDCOVER_LABEL,
    WARP_ERROR_TOLERANCE_PX,
    block_mean,
    landcover_counts,
    read_elevation,
    read_landcover,
    water_cells,
)
from chigis.geo.tables import excluded_table, features_table
from chigis.geo.terrain import horn_slope_deg, relief_tpi
from chigis.geo.validate import validate_tables
from chigis.geo.vectors import Waterways, nearest_distances, read_boundary, read_waterways

FEATURES_FILE: Final = "features.parquet"
EXCLUDED_FILE: Final = "excluded_cells.parquet"
METADATA_FILE: Final = "features.json"

IntArray = NDArray[np.int64]
FloatArray = NDArray[np.float64]
Float32Array = NDArray[np.float32]
CountArray = NDArray[np.int32]


@dataclass(frozen=True)
class FeatureBuild:
    """산출 결과 요약. 자세한 내용은 features.json에 있다."""

    features_path: Path
    excluded_path: Path
    metadata_path: Path
    feature_set_version: str
    created_at: str
    boundary_cell_count: int
    water_excluded_count: int
    cell_count: int
    land_area_km2: float


@dataclass(frozen=True)
class _Inputs:
    boundary: Path
    waterways: Path
    dem: Path
    landcover: Path

    def all(self) -> tuple[Path, ...]:
        return self.boundary, self.waterways, self.dem, self.landcover


def _inputs(raw_dir: Path) -> _Inputs:
    return _Inputs(
        boundary=raw_dir / OSM_DATASET / "boundary.gpkg",
        waterways=raw_dir / OSM_DATASET / "waterways.gpkg",
        dem=raw_dir / DEM_DATASET / "dem.tif",
        landcover=raw_dir / LANDCOVER_DATASET / "landcover.tif",
    )


def _require_files(inputs: _Inputs) -> None:
    missing = [path for path in inputs.all() if not path.is_file()]
    if missing:
        listing = "\n".join(f"- {path}" for path in missing)
        raise InputDataError(f"입력 파일이 없습니다:\n{listing}")


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _coverage_message(
    label: str,
    mask: NDArray[np.bool_],
    easting: IntArray,
    northing: IntArray,
    spec: GridSpec,
    detail: str,
) -> str:
    examples = spec.cell_ids(easting[mask][:3], northing[mask][:3])
    return (
        f"{label}: 격자 범위를 다 덮지 못합니다. 격자 {int(mask.sum())}개에서 {detail} "
        f"(예: {', '.join(examples)}). 빈 곳을 0이나 평균으로 채우지 않습니다. "
        "자료의 범위를 확인하세요."
    )


def _landcover_by_cell(
    path: Path, cells: CellSet
) -> tuple[dict[str, CountArray], NDArray[np.bool_], int]:
    """후보 격자마다 토지피복 화소 개수, 값이 없는 격자 표시, 격자당 화소 수."""
    codes = read_landcover(path, cells.extent)
    counts = landcover_counts(codes, cells.extent.pixels_per_cell(LANDCOVER_PIXEL_M))
    del codes
    rows, cols = cells.extent.row_col(cells.easting, cells.northing)
    unknown = counts.unknown_code[rows, cols] > 0
    if unknown.any():
        raise InputDataError(
            f"{LANDCOVER_LABEL}에 WorldCover 분류표에 없는 코드가 있는 격자가 "
            f"{int(unknown.sum())}개 있습니다. 자료 형식이 다른지 확인하세요: {path}"
        )
    selected = {name: array[rows, cols] for name, array in counts.by_fraction.items()}
    return selected, counts.no_data[rows, cols] > 0, counts.pixels_per_cell


def _terrain_by_cell(
    path: Path, extent: GridExtent, easting: IntArray, northing: IntArray
) -> dict[str, Float32Array]:
    """격자마다 표고·경사·relief·TPI. 원본이 덮지 못해 계산할 수 없으면 NaN이다."""
    work = extent.expanded(WORK_MARGIN_M)
    elevation = read_elevation(path, work).astype(np.float64)
    block = work.pixels_per_cell(DEM_PIXEL_M)
    pixel_values = {"elevation_m": elevation, "slope_deg": horn_slope_deg(elevation, DEM_PIXEL_M)}
    relief, tpi = relief_tpi(elevation, NEIGHBORHOOD_RADIUS_M, DEM_PIXEL_M)
    pixel_values["relief_500m"] = relief
    pixel_values["tpi_500m"] = tpi
    rows, cols = work.row_col(easting, northing)
    result: dict[str, Float32Array] = {}
    for name, grid in pixel_values.items():
        result[name] = block_mean(grid, block)[rows, cols].astype(np.float32)
    return result


def _fraction(counts: CountArray, pixels: int) -> Float32Array:
    return (counts / pixels).astype(np.float32)


def _round(value: float) -> float:
    return round(float(value), 6)


def _feature_stats(table: pa.Table) -> dict[str, dict[str, float]]:
    stats: dict[str, dict[str, float]] = {}
    for name in AVAILABLE_FEATURES:
        values = np.asarray(table.column(name).to_numpy())
        stats[name] = {
            "min": _round(values.min()),
            "median": _round(np.median(values)),
            "max": _round(values.max()),
        }
    return stats


def _metadata(
    spec: GridSpec,
    created_at: str,
    counts: tuple[int, int, int],
    input_hashes: dict[str, str],
    features: pa.Table,
    outputs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    boundary_count, excluded_count, cell_count = counts
    size = spec.cell_size
    return {
        "feature_set_version": FEATURE_SET_VERSION,
        "created_at": created_at,
        "grid": {
            "cell_size_m": size,
            "crs": ANALYSIS_CRS,
            "origin": f"{ANALYSIS_CRS} 좌표의 {size}m 배수",
            "cell_id_format": f"{size}m_E{{easting}}_N{{northing}} (왼쪽 아래 모서리, 미터)",
            "inclusion_rule": f"격자 중심이 {region.current().names.ko} 경계 안에 있고, "
            "격자 안 수면(WorldCover 코드 80) 화소가 절반 미만인 격자",
            "sort_order": "northing 내림차순, easting 오름차순",
        },
        "processing": {
            "elevation_resampling": f"bilinear, {ANALYSIS_CRS} {DEM_PIXEL_M}m",
            "landcover_resampling": f"nearest, {ANALYSIS_CRS} {LANDCOVER_PIXEL_M}m",
            "warp_error_tolerance_px": WARP_ERROR_TOLERANCE_PX,
            "neighborhood_radius_m": NEIGHBORHOOD_RADIUS_M,
            "neighborhood_rule": "화소 중심까지의 거리 ≤ 반경 (원 둘레 위의 화소 포함)",
            "work_margin_m": WORK_MARGIN_M,
        },
        "boundary_cell_count": boundary_count,
        "water_excluded_count": excluded_count,
        "cell_count": cell_count,
        "land_area_km2": round(cell_count * size * size / 1_000_000, 4),
        "features": [definition.as_dict() for definition in FEATURE_DEFINITIONS],
        "input_sha256": input_hashes,
        "feature_stats": _feature_stats(features),
        "outputs": outputs,
    }


def _stage(
    final: Path, token: str, staged: list[Path], write: Callable[[BinaryIO], object]
) -> Path:
    """최종 위치와 같은 폴더의 임시 파일에 쓴다. 이름 바꾸기가 한 파일시스템 안에서 일어난다."""
    temp = final.with_name(f".{final.name}.{token}.tmp")
    staged.append(temp)
    with temp.open("xb") as handle:
        write(handle)
        handle.flush()
        os.fsync(handle.fileno())
    return temp


def _replace_file(source: Path, destination: Path) -> None:
    os.replace(source, destination)


def _restore(replaced: list[Path], backups: dict[Path, Path]) -> list[Path]:
    """이미 바꾼 파일을 되돌린다. 되돌리지 못한 파일의 백업 경로를 돌려준다."""
    unrestored: list[Path] = []
    for final in reversed(replaced):
        try:
            if final in backups:
                _replace_file(backups[final], final)
            else:
                final.unlink(missing_ok=True)
        except OSError:
            if final in backups:
                unrestored.append(backups[final])
    return unrestored


def _commit(pairs: Sequence[tuple[Path, Path]], token: str) -> None:
    """(임시 파일, 최종 파일) 쌍을 차례로 바꾼다. 도중에 실패하면 모두 이전 상태로 되돌린다."""
    backups: dict[Path, Path] = {}
    replaced: list[Path] = []
    keep: list[Path] = []
    try:
        for _, final in pairs:
            if final.exists():
                backup = final.with_name(f".{final.name}.{token}.bak")
                shutil.copyfile(final, backup)
                backups[final] = backup
        for temp, final in pairs:
            _replace_file(temp, final)
            replaced.append(final)
    except BaseException as error:
        keep = _restore(replaced, backups)
        if keep:
            listing = ", ".join(str(path) for path in keep)
            raise GeoError(
                f"산출물을 바꾸다 실패했고 이전 파일도 되돌리지 못했습니다. 백업: {listing}"
            ) from error
        raise
    finally:
        for backup in backups.values():
            if backup not in keep:
                backup.unlink(missing_ok=True)


def _check_staged(path: Path, expected: pa.Table) -> None:
    """임시 파일을 다시 읽어, 검사를 통과한 표와 같은지 확인한다."""
    written = pq.read_table(path)
    if not written.equals(expected):
        raise FeatureValidationError(f"임시 파일을 다시 읽은 내용이 검사한 표와 다릅니다: {path}")


def _publish(
    build_dir: Path,
    spec: GridSpec,
    features: pa.Table,
    excluded: pa.Table,
    boundary_cell_count: int,
    input_hashes: dict[str, str],
    created_at: str,
) -> None:
    build_dir.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    staged: list[Path] = []
    try:
        features_temp = _stage(
            build_dir / FEATURES_FILE, token, staged, lambda f: pq.write_table(features, f)
        )
        excluded_temp = _stage(
            build_dir / EXCLUDED_FILE, token, staged, lambda f: pq.write_table(excluded, f)
        )
        _check_staged(features_temp, features)
        _check_staged(excluded_temp, excluded)
        outputs = {
            "features": {
                "file": FEATURES_FILE,
                "rows": features.num_rows,
                "sha256": _sha256(features_temp),
            },
            "excluded_cells": {
                "file": EXCLUDED_FILE,
                "rows": excluded.num_rows,
                "sha256": _sha256(excluded_temp),
            },
        }
        counts = (boundary_cell_count, excluded.num_rows, features.num_rows)
        metadata = _metadata(spec, created_at, counts, input_hashes, features, outputs)
        text = json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        metadata_temp = _stage(
            build_dir / METADATA_FILE, token, staged, lambda f: f.write(text.encode("utf-8"))
        )
        _commit(
            [
                (features_temp, build_dir / FEATURES_FILE),
                (excluded_temp, build_dir / EXCLUDED_FILE),
                (metadata_temp, build_dir / METADATA_FILE),
            ],
            token,
        )
    finally:
        for temp in staged:
            temp.unlink(missing_ok=True)


@dataclass(frozen=True, eq=False)
class _Tables:
    features: pa.Table
    excluded: pa.Table
    boundary_cell_count: int


def _check_coverage(
    spec: GridSpec,
    cells: CellSet,
    no_landcover: NDArray[np.bool_],
    kept_easting: IntArray,
    kept_northing: IntArray,
    terrain: dict[str, Float32Array],
) -> None:
    """입력 래스터가 격자 범위를 덮지 못하면 어느 자료가 모자라는지 알리고 멈춘다."""
    problems: list[str] = []
    if no_landcover.any():
        problems.append(
            _coverage_message(
                LANDCOVER_LABEL,
                no_landcover,
                cells.easting,
                cells.northing,
                spec,
                "화소에 값이 없어 수면 여부를 알 수 없습니다",
            )
        )
    unavailable = np.zeros(kept_easting.shape, dtype=np.bool_)
    for grid_values in terrain.values():
        unavailable |= ~np.isfinite(grid_values)
    if unavailable.any():
        reach = f"격자와 그 둘레 {NEIGHBORHOOD_RADIUS_M}m"
        problems.append(
            _coverage_message(
                DEM_LABEL,
                unavailable,
                kept_easting,
                kept_northing,
                spec,
                f"표고·경사·주변 고도 차이를 계산할 수 없습니다 ({reach}가 모두 필요합니다)",
            )
        )
    if problems:
        raise InputDataError("\n".join(problems))


def _features_table(
    spec: GridSpec,
    easting: IntArray,
    northing: IntArray,
    terrain: dict[str, Float32Array],
    fraction_counts: dict[str, CountArray],
    pixels: int,
    waterways: Waterways,
) -> pa.Table:
    center_easting = easting.astype(np.float64) + spec.cell_size / 2
    center_northing = northing.astype(np.float64) + spec.cell_size / 2
    lon, lat = analysis_to_lonlat_array(center_easting, center_northing)
    values: dict[str, Float32Array] = dict(terrain)
    for name, lines in (
        ("dist_water_m", waterways.river_or_stream),
        ("dist_river_m", waterways.river),
    ):
        values[name] = nearest_distances(lines, center_easting, center_northing).astype(np.float32)
    for name in FRACTION_CODES:
        values[name] = _fraction(fraction_counts[name], pixels)
    return features_table(spec.cell_ids(easting, northing), easting, northing, lon, lat, values)


def _compute_tables(inputs: _Inputs, spec: GridSpec) -> _Tables:
    boundary = read_boundary(inputs.boundary)
    waterways = read_waterways(inputs.waterways)
    cells = cells_with_center_in(boundary, spec)
    if len(cells) == 0:
        raise InputDataError("경계 안에 중심이 들어오는 격자가 하나도 없습니다.")

    counts, no_landcover, pixels = _landcover_by_cell(inputs.landcover, cells)
    water = water_cells(counts["water_fraction"], pixels)
    kept = ~water & ~no_landcover
    kept_easting, kept_northing = cells.easting[kept], cells.northing[kept]
    terrain = _terrain_by_cell(inputs.dem, cells.extent, kept_easting, kept_northing)
    _check_coverage(spec, cells, no_landcover, kept_easting, kept_northing, terrain)

    kept_counts = {name: array[kept] for name, array in counts.items()}
    features = _features_table(
        spec, kept_easting, kept_northing, terrain, kept_counts, pixels, waterways
    )
    dropped_easting, dropped_northing = cells.easting[water], cells.northing[water]
    excluded = excluded_table(
        spec.cell_ids(dropped_easting, dropped_northing),
        dropped_easting,
        dropped_northing,
        [EXCLUSION_REASON_WATER] * int(water.sum()),
        _fraction(counts["water_fraction"][water], pixels),
    )
    return _Tables(features, excluded, len(cells))


def build_features(raw_dir: Path, build_dir: Path) -> FeatureBuild:
    """raw_dir의 입력 자료로 격자 피처를 만들어 build_dir에 쓴다."""
    spec = GridSpec(DEFAULT_CELL_SIZE)
    inputs = _inputs(raw_dir)
    _require_files(inputs)
    tables = _compute_tables(inputs, spec)
    validate_tables(tables.features, tables.excluded, tables.boundary_cell_count, spec)

    created_at = datetime.now(UTC).isoformat(timespec="seconds")
    input_hashes = {path.relative_to(raw_dir).as_posix(): _sha256(path) for path in inputs.all()}
    _publish(
        build_dir,
        spec,
        tables.features,
        tables.excluded,
        tables.boundary_cell_count,
        input_hashes,
        created_at,
    )
    cell_count = tables.features.num_rows
    return FeatureBuild(
        features_path=build_dir / FEATURES_FILE,
        excluded_path=build_dir / EXCLUDED_FILE,
        metadata_path=build_dir / METADATA_FILE,
        feature_set_version=FEATURE_SET_VERSION,
        created_at=created_at,
        boundary_cell_count=tables.boundary_cell_count,
        water_excluded_count=tables.excluded.num_rows,
        cell_count=cell_count,
        land_area_km2=round(cell_count * spec.cell_size**2 / 1_000_000, 4),
    )


def verify_outputs(build_dir: Path) -> dict[str, Any]:
    """features.json이 적은 두 표의 행 수·SHA-256이 실제 파일과 같은지 확인하고 JSON을 돌려준다.

    세 파일은 함께 바뀌지만, 이름 바꾸기 도중에 프로세스가 강제로 끝나면 일부만 새것일 수 있다.
    그런 상태를 읽는 쪽이 알아챌 수 있게 한다.
    """
    metadata_path = build_dir / METADATA_FILE
    try:
        metadata: dict[str, Any] = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise FeatureValidationError(f"{METADATA_FILE}을 읽을 수 없습니다: {error}") from error
    outputs = metadata.get("outputs") if isinstance(metadata, dict) else None
    if not isinstance(outputs, dict):
        raise FeatureValidationError(
            f"{METADATA_FILE}에 두 표의 행 수·SHA-256 기록(outputs)이 없습니다. 다시 만드세요."
        )
    for key in ("features", "excluded_cells"):
        entry = outputs.get(key)
        if not isinstance(entry, dict) or not {"file", "rows", "sha256"} <= entry.keys():
            raise FeatureValidationError(
                f"{METADATA_FILE}의 outputs.{key} 기록이 올바르지 않습니다. 다시 만드세요."
            )
        path = build_dir / entry["file"]
        if not path.is_file():
            raise FeatureValidationError(f"{entry['file']}이 없습니다.")
        if (
            pq.ParquetFile(path).metadata.num_rows != entry["rows"]
            or _sha256(path) != entry["sha256"]
        ):
            raise FeatureValidationError(
                f"{entry['file']}이 {METADATA_FILE}의 기록과 다릅니다. 산출물이 일부만 갱신됐을 수 "
                "있으니 다시 만드세요."
            )
    return metadata


def main(argv: Sequence[str] | None = None) -> int:
    try:
        city = region.current().names.ko
    except region.RegionError as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(
        prog="python -m chigis.geo.build",
        description=f"{city} 100m 격자와 공간 피처를 산출한다.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        required=True,
        help="자료 폴더. raw/의 입력을 읽어 build/에 산출물을 쓴다.",
    )
    args = parser.parse_args(argv)
    data_dir: Path = args.data_dir
    started = time.perf_counter()
    try:
        result = build_features(data_dir / "raw", data_dir / "build")
    except GeoError as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"오류: 파일을 읽거나 쓰지 못했습니다. {error}", file=sys.stderr)
        return 1
    print(f"피처 산출을 마쳤습니다. ({time.perf_counter() - started:.1f}초)")
    print(f"- 경계 안 격자: {result.boundary_cell_count:,}개")
    print(f"- 수면으로 뺀 격자: {result.water_excluded_count:,}개")
    print(f"- 분석 격자: {result.cell_count:,}개 (육지 면적 {result.land_area_km2:,.2f}㎢)")
    print(f"- 피처 정의 버전: {result.feature_set_version}")
    for path in (result.features_path, result.excluded_path, result.metadata_path):
        print(f"- 산출물: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
