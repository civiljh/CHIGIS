"""`python -m chigis.address`: `data/raw/`의 세 자료와 경주시 경계로 `data/address/`를 만든다.

자리를 만드는 방법은 `locate`(ADR-0013)이고, 여기서는 입력을 확인하고 범위·공식 좌표·확인 결과를
합쳐 표와 요약을 쓴다. 인터넷에 요청하지 않는다. 같은 입력이면 만든 날짜만 다르다.
"""

import hashlib
import uuid
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from shapely.geometry.base import BaseGeometry

from chigis.address import snapshot_files as files
from chigis.address.areas import Area, AreaError, town_areas
from chigis.address.calibration import band
from chigis.address.checks import building_checks, juso_checks, road_checks
from chigis.address.entrances import EntranceError, Entrances, read_entrances
from chigis.address.independent import Given, GivenSource, Group, compare_houses
from chigis.address.locate import LocateInput, LocateResult, locate
from chigis.address.places import Spot, area_spot, point_spot, to_places
from chigis.address.records import AddressRow, BuildingRow, HouseRow, Key, LotRow, Names, RoadLine
from chigis.address.result import (
    DIRNAME,
    DOCUMENT_NAME,
    TABLE_NAMES,
    AddressDocument,
    Checks,
    HiddenBand,
    HiddenCheck,
    IndependentCheck,
    IndependentGroup,
    OfficialUse,
    PlaceShare,
    SourceRecord,
    TableFile,
    address_table_bytes,
    lot_table_bytes,
)
from chigis.address.search import Address, Basis, Place, RelatedLot, Source
from chigis.address.settings import BANDS_M, BUILDING_WITHIN_M, ENTRANCE_BOX_M
from chigis.address.texts import NOTES, OFFICIAL_NOTE
from chigis.catalog.manifest import MANIFEST_FILENAME, ManifestError, changed_files, read_manifest
from chigis.catalog.quality import has_failure
from chigis.catalog.store import CatalogError, catalog_path, load_catalog, raw_dir
from chigis.geo.errors import InputDataError
from chigis.geo.vectors import read_boundary
from chigis.ingest.osm_gyeongju import BOUNDARY_OUTPUT
from chigis.ingest.osm_model import OSM_ID

FETCH_GUIDE: Final = "backend 폴더에서 uv run chigis fetch 명령을 먼저 실행하세요."
SOURCE_IDS: Final = (files.JUSO_ID, files.SBIZ_ID, files.ROADS_ID, OSM_ID)
# 근거와 거리마다의 건수를 적는 차례
_SHARES: Final[tuple[tuple[Source, int | None], ...]] = (
    ("official", None),
    ("building", BUILDING_WITHIN_M),
    *(("estimate", limit) for limit in BANDS_M),
    ("area", None),
)
_BASIS: Final[dict[str, Basis]] = {
    "same": "same_number",
    "shape": "road_shape",
    "shape0": "road_shape",
    "between": "neighbours",
    "beyond": "neighbours",
    "lot": "lots",
}

Report = Callable[[str], None]


class AddressBuildError(Exception):
    """자리를 만들 수 없다. 메시지는 사용자에게 보여 줄 수 있는 한국어다. 이전 결과는 그대로다."""


@dataclass(frozen=True)
class _Inputs:
    addresses: list[AddressRow]
    lots: list[LotRow]
    names: Names
    buildings: list[BuildingRow]
    roads: list[RoadLine]
    houses: list[HouseRow]
    city: BaseGeometry


def _verified(data_dir: Path, dataset_id: str) -> Path:
    """수집 기록과 파일이 같은 데이터셋 폴더."""
    folder = raw_dir(data_dir, dataset_id)
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as exc:
        raise AddressBuildError(f"{dataset_id}의 수집 기록을 읽을 수 없습니다: {exc}") from exc
    if manifest is None:
        raise AddressBuildError(f"{dataset_id} 자료가 없습니다. {FETCH_GUIDE}")
    changed = changed_files(manifest, folder)
    if changed:
        raise AddressBuildError(
            f"{dataset_id}의 파일이 수집 기록과 다릅니다({', '.join(changed)}). {FETCH_GUIDE}"
        )
    return folder


def _read_inputs(data_dir: Path) -> _Inputs:
    juso, sbiz, roads, boundary = (_verified(data_dir, dataset_id) for dataset_id in SOURCE_IDS)
    try:
        addresses = sorted(files.read_addresses(juso), key=lambda row: row.key)
        inputs = _Inputs(
            addresses=addresses,
            lots=files.read_lots(juso),
            names=files.read_names(juso),
            buildings=sorted(files.read_buildings(sbiz), key=lambda row: row.key),
            roads=files.read_road_lines(roads),
            houses=files.read_houses(roads),
            city=read_boundary(boundary / BOUNDARY_OUTPUT),
        )
    except (files.AddressFileError, InputDataError) as exc:
        raise AddressBuildError(str(exc)) from exc
    _check_consistency(inputs)
    return inputs


def _check_consistency(inputs: _Inputs) -> None:
    """수집의 검사 가운데 `fail`이 있으면 자리를 만들 수 없다."""
    keys = {row.key for row in inputs.addresses}
    checks = [
        *juso_checks(inputs.addresses, inputs.lots, inputs.names, None),
        *building_checks(inputs.buildings, keys, inputs.city, None),
        *road_checks(
            inputs.roads, inputs.houses, set(inputs.names.roads.values()), inputs.city, None
        ),
    ]
    if has_failure(checks):
        reasons = " ".join(check.message for check in checks if check.status == "fail")
        raise AddressBuildError(f"자료가 서로 맞지 않습니다. {reasons} {FETCH_GUIDE}")


def _estimated_positions(located: LocateResult, within: int) -> dict[Key, object]:
    return {
        key: estimate.xy
        for key, estimate in located.estimates.items()
        if band(estimate.expected) == within
    }


def _areas(inputs: _Inputs, located: LocateResult) -> dict[str, Area]:
    """건물과 가장 확실한(150m) 어림의 자리를 둘러싼 동·리의 범위."""
    positions = dict(located.building_xy)
    positions.update(_estimated_positions(located, BANDS_M[0]))  # type: ignore[arg-type]
    town_of = {row.key: row.town_code for row in inputs.addresses}
    try:
        return town_areas(positions, town_of, inputs.names.towns)
    except AreaError as exc:
        raise AddressBuildError(str(exc)) from exc


def _spot(row: AddressRow, located: LocateResult, areas: Mapping[str, Area]) -> Spot:
    """공개 자료로 만든 자리."""
    xy = located.building_xy.get(row.key)
    if xy is not None:
        return point_spot("building", "shops", xy, BUILDING_WITHIN_M, BUILDING_WITHIN_M)
    estimate = located.estimates[row.key]
    within = band(estimate.expected)
    if within is None or estimate.xy is None:
        return area_spot(areas[row.town_code])
    return point_spot("estimate", _BASIS[estimate.method], estimate.xy, within, within)


def _official_spot(
    row: AddressRow, spot: Spot, official: Entrances, areas: Mapping[str, Area]
) -> Spot:
    """공식 자료에 있는 주소는 그 좌표, 좌표를 공개하지 않으면 범위만. 나머지는 그대로."""
    xy = official.positions.get(row.key)
    if xy is not None:
        return point_spot("official", "entrance", xy, None, ENTRANCE_BOX_M)
    if row.key in official.withheld:
        return area_spot(areas[row.town_code], "withheld")
    return spot


def _addresses(inputs: _Inputs, places: Sequence[Place]) -> list[Address]:
    addresses = []
    for row, place in zip(inputs.addresses, places, strict=True):
        district, ri = inputs.names.towns[row.town_code]
        addresses.append(
            Address(
                road_code=row.road_code,
                underground=row.underground,
                main=row.main,
                sub=row.sub,
                road=inputs.names.roads[row.road_code],
                district=district,
                ri=ri,
                mountain=row.mountain,
                lot_main=row.lot_main,
                lot_sub=row.lot_sub,
                postal_code=row.postal_code,
                building_name=row.building_name,
                place=place,
            )
        )
    return addresses


def _related(inputs: _Inputs) -> list[RelatedLot]:
    number = {row.key: index for index, row in enumerate(inputs.addresses)}
    related = []
    for lot in inputs.lots:
        district, ri = inputs.names.towns[lot.town_code]
        related.append(
            RelatedLot(number[lot.key], district, ri, lot.mountain, lot.lot_main, lot.lot_sub)
        )
    return related


def _given(inputs: _Inputs, spots: Sequence[Spot]) -> dict[Key, Given]:
    """공개 자료로 자리를 준 주소(확인에 쓴다). 공식 좌표를 덮어쓰기 전의 것이다."""
    given = {}
    for row, spot in zip(inputs.addresses, spots, strict=True):
        if spot.xy is not None and spot.within_m is not None and spot.source != "official":
            source: GivenSource = "building" if spot.source == "building" else "estimate"
            given[row.key] = Given(source, spot.within_m, spot.xy)
    return given


def _shares(places: Sequence[Place]) -> list[PlaceShare]:
    counts = Counter((place.source, place.within_m) for place in places)
    total = len(places)
    return [
        PlaceShare(
            source=source,
            within_m=within,
            count=counts[source, within],
            percent=round(100 * counts[source, within] / total, 1) if total else 0.0,
        )
        for source, within in _SHARES
    ]


def _checks(located: LocateResult, groups: Sequence[Group]) -> Checks:
    return Checks(
        hidden=HiddenCheck(
            trials=located.trials,
            bands=[
                HiddenBand(within_m=b.within_m, count=b.size, inside_percent=b.inside_percent)
                for b in located.bands
            ],
        ),
        independent=IndependentCheck(
            count=sum(group.size for group in groups),
            groups=[
                IndependentGroup(
                    source=g.source,
                    within_m=g.within_m,
                    count=g.size,
                    inside_count=g.inside_count,
                    median_m=g.median_m,
                )
                for g in groups
            ],
        ),
    )


def _sources(data_dir: Path) -> list[SourceRecord]:
    try:
        catalog = {r.dataset_id: r for r in load_catalog(catalog_path(data_dir))}
    except CatalogError as exc:
        raise AddressBuildError(str(exc)) from exc
    sources = []
    for dataset_id in SOURCE_IDS:
        record = catalog.get(dataset_id)
        if record is None or record.license is None or record.attribution is None:
            raise AddressBuildError(
                f"data/catalog/datasets.json에 {dataset_id}의 출처와 이용 조건이 없습니다."
            )
        sources.append(
            SourceRecord(
                dataset_id=record.dataset_id,
                title=record.title,
                source_org=record.source_org,
                license=record.license,
                valid_time=record.valid_time,
                attribution=record.attribution,
            )
        )
    return sources


def _replace_outputs(folder: Path, contents: Mapping[str, bytes], document: bytes) -> None:
    """임시 이름으로 모두 쓴 뒤, 옛 요약을 먼저 지우고 표를 바꾸고 요약을 마지막에 놓는다.

    중간에 끊기면 '아직 만들지 않음'이 되며, 새 표와 옛 요약이 섞이지 않는다.
    """
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    parts = {name: folder / f".{name}.{token}.part" for name in (*contents, DOCUMENT_NAME)}
    try:
        for name, content in contents.items():
            parts[name].write_bytes(content)
        parts[DOCUMENT_NAME].write_bytes(document)
        (folder / DOCUMENT_NAME).unlink(missing_ok=True)
        for name in (*contents, DOCUMENT_NAME):
            parts[name].replace(folder / name)
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)


def _read_official(path: Path | None, inputs: _Inputs, report: Report) -> Entrances | None:
    if path is None:
        return None
    try:
        official = read_entrances(path, inputs.city)
    except EntranceError as exc:
        raise AddressBuildError(f"공식 출입구 파일: {exc}") from exc
    report(
        f"공식 출입구 파일에서 경주시 {official.rows:,}줄을 읽었습니다. "
        "이 기능은 지어낸 표본으로만 시험했고 실제 파일로 확인하지 못했습니다. 결과를 살펴보세요."
    )
    if official.outside:
        report(f"좌표가 경주시 범위 밖인 주소 {official.outside:,}건은 쓰지 않았습니다.")
    return official


def _official_use(inputs: _Inputs, official: Entrances | None) -> OfficialUse | None:
    if official is None:
        return None
    ours = {row.key for row in inputs.addresses}
    listed = official.positions.keys() | official.withheld
    return OfficialUse(
        matched=len(ours & official.positions.keys()),
        withheld=len(ours & official.withheld),
        unmatched=len(listed - ours),
        sha256=official.sha256,
    )


def build_address(
    data_dir: Path, *, entrances: Path | None = None, report: Report = lambda _: None
) -> AddressDocument:
    """`data/address/`를 만든다. 만들 수 없으면 `AddressBuildError`이고 이전 결과는 그대로다."""
    inputs = _read_inputs(data_dir)
    sources = _sources(data_dir)
    # 오래 걸리는 계산 전에 파일부터 확인한다.
    official = _read_official(entrances, inputs, report)
    located = locate(
        LocateInput(inputs.addresses, inputs.buildings, inputs.names, inputs.roads, inputs.city),
        report,
    )
    areas = _areas(inputs, located)
    public = [_spot(row, located, areas) for row in inputs.addresses]
    spots = public
    if official is not None:
        spots = [
            _official_spot(row, spot, official, areas)
            for row, spot in zip(inputs.addresses, public, strict=True)
        ]
    places = to_places(spots)
    groups = compare_houses(
        inputs.houses,
        {row.key: row for row in inputs.addresses},
        _given(inputs, public),
        inputs.city,
    )
    addresses = _addresses(inputs, places)
    contents = dict(
        zip(
            TABLE_NAMES,
            (address_table_bytes(addresses), lot_table_bytes(_related(inputs))),
            strict=True,
        )
    )
    use = _official_use(inputs, official)
    document = AddressDocument(
        schema_version=1,
        created_at=datetime.now(UTC).date(),
        address_count=len(addresses),
        places=_shares(places),
        checks=_checks(located, groups),
        official=use,
        sources=sources,
        notes=[*NOTES, *([OFFICIAL_NOTE] if use else [])],
        files=[
            TableFile(name=name, sha256=hashlib.sha256(content).hexdigest())
            for name, content in contents.items()
        ],
    )
    body = (document.model_dump_json(indent=2) + "\n").encode("utf-8")
    _replace_outputs(data_dir / DIRNAME, contents, body)
    return document
