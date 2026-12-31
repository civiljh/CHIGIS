"""도시의 행정경계·하천(`osm_gyeongju`, OpenStreetMap).

기본 실행은 저장소의 스냅샷(`data/snapshots/osm_gyeongju/`)으로 `data/raw/osm_gyeongju/`의 두
GeoPackage를 만든다. 공개 지도 서버에 요청하지 않으므로 누구나 같은 결과를 얻는다. `--force`일
때만 Overpass API에서 새로 받고, 품질 검사를 통과한 새 자료만 스냅샷을 바꾼다. 서버가 실패하면
스냅샷으로 대신하고 알리며 기록한다. 서버가 거부하면(403·429) 대신하지 않고 즉시 멈춘다.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Literal

import geopandas as gpd
import numpy as np
import pyogrio.errors
import shapely
from numpy.typing import NDArray
from pydantic import JsonValue

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import QualityCheck, has_failure
from chigis.catalog.quality_osm import area_km2, length_inside_km, run_osm_checks
from chigis.geo.crs import ANALYSIS_EPSG, lonlat_to_analysis_array
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import (
    FetchError,
    InvalidDownloadError,
    QualityFailedError,
)
from chigis.ingest.files import (
    describe_output_file,
    part_gpkg_path,
    remove_part_files,
    write_manifest,
)
from chigis.ingest.khs_boundary import BOUNDARY_ID as KHS_BOUNDARY_ID
from chigis.ingest.khs_boundary import OUTPUT_LAYER as KHS_BOUNDARY_LAYER
from chigis.ingest.khs_boundary import OUTPUT_NAME as KHS_BOUNDARY_NAME
from chigis.ingest.osm_model import OSM_ID, WATERWAY_KINDS, OsmData, SourceStamp
from chigis.ingest.osm_overpass import (
    BOUNDARY_MAX_BYTES,
    OVERPASS_ENDPOINT,
    WATERWAYS_MAX_BYTES,
    boundary_query,
    parse_boundary,
    parse_waterways,
    query_url,
    waterways_query,
)
from chigis.ingest.osm_snapshot import (
    ATTRIBUTION,
    LICENSE,
    has_snapshot,
    read_snapshot,
    snapshot_digests,
    snapshot_folder,
    write_snapshot,
)

BOUNDARY_OUTPUT: Final = "boundary.gpkg"
BOUNDARY_LAYER: Final = "boundary"
WATERWAYS_OUTPUT: Final = "waterways.gpkg"
WATERWAYS_LAYER: Final = "waterways"

Origin = Literal["live", "snapshot"]


@dataclass(frozen=True)
class _Frames:
    boundary: gpd.GeoDataFrame
    waterways: gpd.GeoDataFrame


def _project(coordinates: NDArray[np.float64]) -> NDArray[np.float64]:
    easting, northing = lonlat_to_analysis_array(coordinates[:, 0], coordinates[:, 1])
    return np.column_stack((easting, northing))


def build_frames(data: OsmData) -> _Frames:
    """EPSG:4326 자료를 EPSG:5179 표로 바꾼다. 좌표 변환은 `chigis.geo.crs`만 쓴다."""
    boundary = gpd.GeoDataFrame(
        {"name": [data.boundary.name], "osm_id": [data.boundary.osm_id]},
        geometry=[shapely.transform(data.boundary.geometry, _project)],
        crs=ANALYSIS_EPSG,
    )
    items = data.waterways.items
    lines = [item.geometry for item in items]
    waterways = gpd.GeoDataFrame(
        {
            "osm_id": [item.osm_id for item in items],
            "kind": [item.kind for item in items],
            "name": [item.name for item in items],
        },
        geometry=list(shapely.transform(np.array(lines, dtype=object), _project)),
        crs=ANALYSIS_EPSG,
    )
    return _Frames(boundary, waterways)


def _read_heritage(ctx: FetchContext) -> gpd.GeoDataFrame | None:
    """겹침 검사에 쓰는 국가유산 지정·보호구역. 없거나 읽을 수 없으면 None(검사 생략을 남긴다)."""
    path = ctx.raw_dir(KHS_BOUNDARY_ID) / KHS_BOUNDARY_NAME
    if not path.is_file():
        return None
    try:
        frame = gpd.read_file(path, layer=KHS_BOUNDARY_LAYER)
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError, ValueError) as exc:
        ctx.reporter.warn(
            f"국가유산 경계를 읽지 못해 겹침 검사를 건너뜁니다({type(exc).__name__}): {path}"
        )
        return None
    columns = {"heritage_code", "name"}
    if frame.crs is None or frame.crs.to_epsg() != ANALYSIS_EPSG or not columns <= set(frame):
        ctx.reporter.warn(f"국가유산 경계의 형식이 달라 겹침 검사를 건너뜁니다: {path}")
        return None
    return frame


def _checks(ctx: FetchContext, frames: _Frames, previous: Manifest | None) -> list[QualityCheck]:
    return run_osm_checks(
        frames.boundary,
        frames.waterways,
        _read_heritage(ctx),
        previous.counts if previous is not None else None,
    )


def _write_outputs(folder: Path, frames: _Frames) -> None:
    """두 GeoPackage를 임시 이름으로 모두 쓴 뒤 차례로 바꾼다."""
    targets = (
        (folder / BOUNDARY_OUTPUT, frames.boundary, BOUNDARY_LAYER),
        (folder / WATERWAYS_OUTPUT, frames.waterways, WATERWAYS_LAYER),
    )
    parts = [part_gpkg_path(path) for path, _, _ in targets]
    try:
        for part, (_, frame, layer) in zip(parts, targets, strict=True):
            frame.to_file(part, driver="GPKG", layer=layer)
        for part, (path, _, _) in zip(parts, targets, strict=True):
            part.replace(path)
    finally:
        for part in parts:
            part.unlink(missing_ok=True)


def _time_text(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp_details(stamp: SourceStamp) -> dict[str, JsonValue]:
    return {
        "osm_base_timestamp": stamp.osm_base_timestamp,
        "retrieved_at": _time_text(stamp.retrieved_at),
        "query": stamp.query,
    }


def _notes() -> list[str]:
    profile = region.current()
    sea = "이며 바다를 포함한다" if profile.osm.boundary_includes_sea else "이다"
    return [
        f"경계는 {profile.names.ko} 행정경계(OSM relation){sea}. 격자 계산에서는 수면이 절반 "
        "이상인 격자를 따로 뺀다.",
        "OpenStreetMap은 기여자가 만든 자료라 빠진 하천이 있을 수 있다. 누락 정도는 확인하지 "
        "못했다.",
        f"라이선스 {LICENSE}, 표기 '{ATTRIBUTION}'. 이 자료를 고친 데이터베이스를 배포하면 ODbL의 "
        "조건을 따른다.",
        "유적·문화재 객체는 받지 않았다.",
    ]


def _manifest(
    ctx: FetchContext,
    data: OsmData,
    frames: _Frames,
    checks: list[QualityCheck],
    origin: Origin,
    fallback_reason: str | None,
) -> Manifest:
    folder = ctx.raw_dir(OSM_ID)
    kinds = Counter(item.kind for item in data.waterways.items)
    boundary_stamp, waterways_stamp = data.boundary.stamp, data.waterways.stamp
    details: dict[str, JsonValue] = {
        "origin": origin,
        "fallback_reason": fallback_reason,
        "endpoint": OVERPASS_ENDPOINT,
        "license": LICENSE,
        "attribution": ATTRIBUTION,
        "boundary": _stamp_details(boundary_stamp),
        "waterways": _stamp_details(waterways_stamp),
        "waterway_counts": {kind: kinds.get(kind, 0) for kind in WATERWAY_KINDS},
        "dropped_degenerate": data.waterways.dropped_degenerate,
        "boundary_area_km2": round(area_km2(frames.boundary), 2),
        "waterway_length_inside_km": round(length_inside_km(frames.boundary, frames.waterways), 1),
    }
    return Manifest(
        manifest_version=1,
        dataset_id=OSM_ID,
        # 만든 시각이 아니라 스냅샷이 기록한 받은 시각이다.
        retrieved_at=max(boundary_stamp.retrieved_at, waterways_stamp.retrieved_at),
        record_count=data.record_count,
        counts={"boundary": 1, "waterways": len(data.waterways.items)},
        files=[
            describe_output_file(folder, BOUNDARY_OUTPUT),
            describe_output_file(folder, WATERWAYS_OUTPUT),
        ],
        inputs=snapshot_digests(snapshot_folder(ctx.data_dir)),
        quality=checks,
        notes=_notes(),
        details=details,
        tool_version=ctx.tool_version,
    )


def _finish_from_snapshot(
    ctx: FetchContext,
    previous: Manifest | None,
    *,
    origin: Origin,
    fallback_reason: str | None = None,
    requests: int = 0,
) -> DatasetOutcome:
    """스냅샷을 읽어 결과를 만든다. 서버에서 받은 경로와 결과가 같도록 항상 스냅샷에서 만든다."""
    data = read_snapshot(snapshot_folder(ctx.data_dir))
    ctx.reporter.info(
        "OSM 스냅샷으로 만듭니다. 자료 시점: "
        f"경계 {data.boundary.stamp.osm_base_timestamp}, "
        f"하천 {data.waterways.stamp.osm_base_timestamp}."
    )
    frames = build_frames(data)
    checks = _checks(ctx, frames, previous)
    if has_failure(checks):
        raise QualityFailedError(OSM_ID, checks)
    folder = ctx.raw_dir(OSM_ID)
    folder.mkdir(parents=True, exist_ok=True)
    _write_outputs(folder, frames)
    manifest = _manifest(ctx, data, frames, checks, origin, fallback_reason)
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    state: Literal["fetched", "rebuilt"] = "fetched" if origin == "live" else "rebuilt"
    return make_outcome(OSM_ID, state, data.record_count, checks, requests=requests)


def _download_live(ctx: FetchContext) -> OsmData:
    """경계를 받아 확인한 다음에 하천을 받는다. 응답 원본은 남기지 않는다."""
    folder = ctx.raw_dir(OSM_ID)
    query = boundary_query()
    ctx.reporter.info("OpenStreetMap 경계를 Overpass API에서 받습니다(overpass-api.de).")
    with ctx.client.download(
        query_url(query), folder / "boundary.response.json", max_bytes=BOUNDARY_MAX_BYTES
    ) as pending:
        boundary = parse_boundary(pending.part.read_bytes(), query, pending.result.retrieved_at)
    query = waterways_query()
    ctx.reporter.info("하천을 받습니다. 서버가 혼잡하면 몇 분 걸릴 수 있습니다.")
    with ctx.client.download(
        query_url(query),
        folder / "waterways.response.json",
        max_bytes=WATERWAYS_MAX_BYTES,
    ) as pending:
        waterways = parse_waterways(pending.part.read_bytes(), query, pending.result.retrieved_at)
    return OsmData(boundary, waterways)


def _refresh_snapshot(ctx: FetchContext, previous: Manifest | None) -> None:
    """서버에서 받은 자료가 품질 검사를 통과해야만 스냅샷을 바꾼다."""
    data = _download_live(ctx)
    checks = _checks(ctx, build_frames(data), previous)
    if has_failure(checks):
        raise QualityFailedError(OSM_ID, checks)
    write_snapshot(snapshot_folder(ctx.data_dir), data)
    ctx.stats.saved_files += 2


def _fetch_forced(ctx: FetchContext, previous: Manifest | None) -> DatasetOutcome:
    requests_before = ctx.client.request_count
    try:
        _refresh_snapshot(ctx, previous)
    except (FetchError, InvalidDownloadError, QualityFailedError) as exc:
        # SourceRefusedError는 여기서 잡지 않는다. 거부당하면 즉시 멈춘다.
        if not has_snapshot(snapshot_folder(ctx.data_dir)):
            raise
        ctx.reporter.warn(f"서버에서 새로 받지 못해 저장소의 스냅샷을 대신 사용합니다. 사유: {exc}")
        return _finish_from_snapshot(
            ctx,
            previous,
            origin="snapshot",
            fallback_reason=str(exc),
            requests=ctx.client.request_count - requests_before,
        )
    return _finish_from_snapshot(
        ctx, previous, origin="live", requests=ctx.client.request_count - requests_before
    )


def fetch_osm(ctx: FetchContext) -> DatasetOutcome:
    folder = ctx.raw_dir(OSM_ID)
    snapshot = snapshot_folder(ctx.data_dir)
    previous = ctx.previous_manifest(OSM_ID)
    if (
        not ctx.force
        and previous is not None
        and has_snapshot(snapshot)
        and previous.inputs == snapshot_digests(snapshot)
        and not changed_files(previous, folder)
    ):
        ctx.reporter.info("이미 만든 자료입니다. 스냅샷이 바뀌지 않아 다시 만들지 않습니다.")
        return make_outcome(OSM_ID, "skipped", previous.record_count, previous.quality)
    if folder.is_dir():
        for leftover in remove_part_files(folder):
            ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    if ctx.force:
        return _fetch_forced(ctx, previous)
    return _finish_from_snapshot(ctx, previous, origin="snapshot")
