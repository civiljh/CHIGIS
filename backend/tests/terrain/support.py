"""3D 지형 시험의 인공 표고. 높이는 시험을 위해 지어낸 평면이며 실제 지형이 아니다."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.transform import from_origin

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest
from chigis.catalog.store import catalog_path, raw_dir
from chigis.ingest.files import describe_output_file, write_manifest
from tests.data_support import FIXED_NOW

DEM_ID = "cop_dem_glo30"
TITLE = "시험용 표고"
ATTRIBUTION = ["produced for tests", "not real elevation"]
WEST, NORTH, STEP = 129.2, 35.9, 0.001
WIDTH, HEIGHT = 80, 60  # 0.08° × 0.06°


def plane(lon: NDArray[np.float64], lat: NDArray[np.float64]) -> NDArray[np.float64]:
    """높이(m). 양선형으로 읽으면 화소 중심 사이 어디서나 정확히 이 값이다."""
    return np.asarray(40.0 + 3000.0 * (lon - WEST) - 1500.0 * (NORTH - lat))


def pixel_centres() -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    lon = WEST + (np.arange(WIDTH) + 0.5) * STEP
    lat = NORTH - (np.arange(HEIGHT) + 0.5) * STEP
    return np.asarray(lon, dtype=np.float64), np.asarray(lat, dtype=np.float64)


def dem_values() -> NDArray[np.float32]:
    lon, lat = pixel_centres()
    return np.asarray(plane(lon[None, :], lat[:, None]), dtype=np.float32)


def write_dem(
    path: Path,
    values: NDArray[np.floating],
    *,
    west: float = WEST,
    north: float = NORTH,
    step: float = STEP,
    crs: str = "EPSG:4326",
    nodata: float | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    height, width = values.shape
    profile: dict[str, Any] = {
        "driver": "GTiff",
        "width": width,
        "height": height,
        "count": 1,
        "dtype": values.dtype.name,
        "crs": crs,
        "transform": from_origin(west, north, step, step),
        "compress": "deflate",
    }
    if nodata is not None:
        profile["nodata"] = nodata
    with rasterio.open(path, "w", **profile) as dataset:
        dataset.write(values, 1)
    return path


def record_raw(data_dir: Path, dataset_id: str, name: str) -> None:
    """받은 파일의 받은 기록(manifest.json)."""
    folder = raw_dir(data_dir, dataset_id)
    write_manifest(
        folder / MANIFEST_FILENAME,
        Manifest(
            manifest_version=1,
            dataset_id=dataset_id,
            retrieved_at=FIXED_NOW,
            record_count=1,
            counts={},
            files=[describe_output_file(folder, name)],
            inputs={},
            quality=[],
            notes=[],
            details={},
            tool_version="0.0-test",
        ),
    )


def catalog_record(dataset_id: str, title: str, attribution: Sequence[str]) -> dict[str, Any]:
    """자료 목록의 항목. 이 시험에서 쓰는 것은 번호, 이름, 출처 표기뿐이다."""
    return {
        "dataset_id": dataset_id,
        "title": title,
        "source_org": "시험용 기관",
        "source_url": None,
        "license": "시험용",
        "license_status": "confirmed",
        "attribution": list(attribution),
        "valid_time": None,
        "crs": "EPSG:4326",
        "geometry_type": "Raster",
        "record_unit": "화소",
        "spatial_resolution": None,
        "data_status": "simulated",
        "sensitive_level": "public",
        "spatial_extent": "시험용",
        "processing_crs": None,
        "processing": "시험용",
        "position_error": None,
        "in_analysis": False,
        "purpose": "시험용",
        "exclusion_reason": "시험용",
        "notes": None,
    }


def write_catalog(data_dir: Path, records: Sequence[dict[str, Any]]) -> None:
    path = catalog_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": 1, "datasets": list(records)}
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def make_data_dir(data_dir: Path) -> Path:
    """표고와 받은 기록, 자료 목록만 있는 자료 폴더."""
    write_dem(raw_dir(data_dir, DEM_ID) / "dem.tif", dem_values())
    record_raw(data_dir, DEM_ID, "dem.tif")
    write_catalog(data_dir, [catalog_record(DEM_ID, TITLE, ATTRIBUTION)])
    return data_dir
