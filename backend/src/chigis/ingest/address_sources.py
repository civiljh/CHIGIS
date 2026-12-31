"""주소 찾기에 쓰는 세 자료(`juso_addresses`, `sbiz_building_points`, `osm_roads`).

저장소의 스냅샷(`data/snapshots/<dataset_id>/`)을 검사해 `data/raw/<dataset_id>/`에 그대로 옮긴다.
원본은 자동으로 받지 않는다(손으로 받아 `python -m chigis.address.snapshot`으로 스냅샷을 만든다).
그래서 `--force`도 서버에 요청하지 않고 스냅샷에서 다시 만든다. 검사는 주소 목록과 도시 경계를
쓰므로 그 뒤에 실행하며, 없으면 해당 검사를 '하지 못함'으로 남긴다.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.address.checks import building_checks, juso_checks, road_checks
from chigis.address.records import Key
from chigis.address.snapshot_files import (
    FILES,
    JUSO_ID,
    ROADS_ID,
    SBIZ_ID,
    AddressFileError,
    has_snapshot,
    read_addresses,
    read_buildings,
    read_houses,
    read_lots,
    read_names,
    read_retrieved_at,
    read_road_lines,
    snapshot_digests,
    snapshot_folder,
)
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import QualityCheck, has_failure
from chigis.geo.errors import InputDataError
from chigis.geo.vectors import read_boundary
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import QualityFailedError, SnapshotError
from chigis.ingest.files import (
    describe_output_file,
    remove_part_files,
    write_bytes_atomic,
    write_manifest,
)
from chigis.ingest.osm_gyeongju import BOUNDARY_OUTPUT
from chigis.ingest.osm_model import OSM_ID

_NOTES: Final = (
    "원본은 자동으로 받지 않습니다. 저장소의 스냅샷을 그대로 옮긴 것입니다.",
    "새 자료는 원본을 내려받아 `uv run python -m chigis.address.snapshot`으로 다시 만듭니다.",
    "주소 찾기에만 쓰며 위험도·신뢰도·불확실성 계산에는 쓰지 않습니다.",
)


@dataclass(frozen=True)
class _Read:
    record_count: int
    counts: dict[str, int]
    checks: list[QualityCheck]


def _address_keys(ctx: FetchContext) -> tuple[set[Key], set[str]] | None:
    """앞서 옮긴 주소 목록의 (주소 키, 도로명). 없거나 읽을 수 없으면 None(검사 생략을 남긴다)."""
    folder = ctx.raw_dir(JUSO_ID)
    try:
        keys = {row.key for row in read_addresses(folder)}
        roads = set(read_names(folder).roads.values())
    except AddressFileError as exc:
        ctx.reporter.warn(f"주소 목록과 견주는 검사를 건너뜁니다: {exc}")
        return None
    return keys, roads


def _city(ctx: FetchContext) -> BaseGeometry | None:
    path = ctx.raw_dir(OSM_ID) / BOUNDARY_OUTPUT
    if not path.is_file():
        return None
    try:
        return read_boundary(path)
    except InputDataError as exc:
        city = region.current().names.ko
        ctx.reporter.warn(f"{city} 안인지 보는 검사를 건너뜁니다: {exc}")
        return None


def _read_juso(ctx: FetchContext, folder: Path, previous: Mapping[str, int] | None) -> _Read:
    addresses, lots, names = read_addresses(folder), read_lots(folder), read_names(folder)
    counts = {"addresses": len(addresses), "lots": len(lots)}
    return _Read(len(addresses), counts, juso_checks(addresses, lots, names, previous))


def _read_buildings(ctx: FetchContext, folder: Path, previous: Mapping[str, int] | None) -> _Read:
    buildings = read_buildings(folder)
    juso = _address_keys(ctx)
    keys = juso[0] if juso else None
    checks = building_checks(buildings, keys, _city(ctx), previous)
    return _Read(len(buildings), {"buildings": len(buildings)}, checks)


def _read_roads(ctx: FetchContext, folder: Path, previous: Mapping[str, int] | None) -> _Read:
    lines, houses = read_road_lines(folder), read_houses(folder)
    juso = _address_keys(ctx)
    checks = road_checks(lines, houses, juso[1] if juso else None, _city(ctx), previous)
    counts = {"roads": len(lines), "houses": len(houses)}
    return _Read(len(lines) + len(houses), counts, checks)


type _Reader = Callable[[FetchContext, Path, Mapping[str, int] | None], _Read]


def _write(ctx: FetchContext, dataset_id: str, read: _Read) -> None:
    snapshot = snapshot_folder(ctx.data_dir, dataset_id)
    folder = ctx.raw_dir(dataset_id)
    retrieved_at = read_retrieved_at(snapshot)
    for name in FILES[dataset_id]:
        write_bytes_atomic(folder / name, (snapshot / name).read_bytes())
    manifest = Manifest(
        manifest_version=1,
        dataset_id=dataset_id,
        # 만든 시각이 아니라 원본을 받은 시각(스냅샷의 README)이다.
        retrieved_at=retrieved_at,
        record_count=read.record_count,
        counts=read.counts,
        files=[describe_output_file(folder, name) for name in FILES[dataset_id]],
        inputs=snapshot_digests(ctx.data_dir, dataset_id),
        quality=read.checks,
        notes=list(_NOTES),
        details={"origin": "snapshot"},
        tool_version=ctx.tool_version,
    )
    write_manifest(folder / MANIFEST_FILENAME, manifest)


def _fetch(ctx: FetchContext, dataset_id: str, read: _Reader) -> DatasetOutcome:
    snapshot = snapshot_folder(ctx.data_dir, dataset_id)
    if not has_snapshot(snapshot, dataset_id):
        raise SnapshotError(
            f"저장소의 스냅샷이 없습니다: data/snapshots/{dataset_id}/. "
            "저장소를 온전히 받았는지 확인하세요."
        )
    folder = ctx.raw_dir(dataset_id)
    previous = ctx.previous_manifest(dataset_id)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == snapshot_digests(ctx.data_dir, dataset_id)
        and not changed_files(previous, folder)
    ):
        ctx.reporter.info("이미 만든 자료입니다. 스냅샷이 바뀌지 않아 다시 만들지 않습니다.")
        return make_outcome(dataset_id, "skipped", previous.record_count, previous.quality)
    if folder.is_dir():
        for leftover in remove_part_files(folder):
            ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    try:
        found = read(ctx, snapshot, previous.counts if previous else None)
        if has_failure(found.checks):
            raise QualityFailedError(dataset_id, found.checks)
        _write(ctx, dataset_id, found)
    except AddressFileError as exc:
        raise SnapshotError(f"data/snapshots/{dataset_id}/의 {exc}") from exc
    return make_outcome(dataset_id, "rebuilt", found.record_count, found.checks)


def fetch_juso(ctx: FetchContext) -> DatasetOutcome:
    return _fetch(ctx, JUSO_ID, _read_juso)


def fetch_buildings(ctx: FetchContext) -> DatasetOutcome:
    return _fetch(ctx, SBIZ_ID, _read_buildings)


def fetch_roads(ctx: FetchContext) -> DatasetOutcome:
    return _fetch(ctx, ROADS_ID, _read_roads)
