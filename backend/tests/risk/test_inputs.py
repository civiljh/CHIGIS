"""분석 ID가 파일 바이트가 아니라 분석에 쓰는 내용으로 정해지는지 확인한다. 자료는 모두 지어냈다."""

import json
import shutil
import sqlite3
from collections.abc import Callable
from dataclasses import fields, replace
from datetime import date
from pathlib import Path
from typing import Any

import geopandas as gpd
import pytest
from shapely.affinity import translate
from shapely.geometry import MultiPolygon, Polygon, box

from chigis.catalog.manifest import sha256_of
from chigis.geo.build import build_features
from chigis.geo.vectors import read_boundary
from chigis.risk.analysis import analysis_id
from chigis.risk.heritage_types import HeritageType
from chigis.risk.inputs import (
    ATTRIBUTES,
    CITY_BOUNDARY,
    HERITAGE_BOUNDARY,
    RAW_FILES,
    RiskInputs,
    analysis_hashes,
    load_inputs,
)
from chigis.risk.sites import (
    ExcludedReason,
    HeritageData,
    HeritageRecord,
    load_heritage,
)
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn

TOMB = risk_syn.fake_code("11", 1)
MANOR = risk_syn.fake_code("12", 2)
PAGODA = risk_syn.fake_code("11", 3)
PARAMETERS = {"note": "시험용"}


def zones() -> list[risk_syn.Zone]:
    """지정구역만, 지정·보호구역 둘 다, 보호구역만 있는 유산 하나씩."""
    return [
        risk_syn.Zone(TOMB, "designated", risk_syn.cell_box(1, 1)),
        risk_syn.Zone(MANOR, "designated", risk_syn.cell_box(5, 5)),
        risk_syn.Zone(MANOR, "protection", risk_syn.cell_box(4, 4, 3, 3)),
        risk_syn.Zone(PAGODA, "protection", risk_syn.cell_box(9, 9)),
    ]


def attributes() -> dict[str, dict[str, Any]]:
    return {
        TOMB: risk_syn.attribute(mid="무덤", minor="왕릉"),
        MANOR: risk_syn.attribute(),
        PAGODA: risk_syn.attribute(mid="불교조각", minor="석조"),
    }


def write_heritage(
    data_dir: Path,
    chosen: list[risk_syn.Zone] | None = None,
    attrs: dict[str, dict[str, Any]] | None = None,
) -> None:
    raw = data_dir / "raw"
    risk_syn.write_boundary(HERITAGE_BOUNDARY.path(raw), zones() if chosen is None else chosen)
    risk_syn.write_attributes(ATTRIBUTES.path(raw), attributes() if attrs is None else attrs)


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("content-id")
    geo_syn.make_raw_dir(data_dir / "raw")
    write_heritage(data_dir)
    build_features(data_dir / "raw", data_dir / "build")
    return data_dir


@pytest.fixture
def data_dir(template: Path, tmp_path: Path) -> Path:
    return Path(shutil.copytree(template, tmp_path / "data"))


def load(data_dir: Path) -> RiskInputs:
    return load_inputs(data_dir / "raw", data_dir / "build")


def current_id(data_dir: Path) -> str:
    return analysis_id(load(data_dir).hashes, PARAMETERS)


def file_hashes(data_dir: Path) -> dict[str, str]:
    return {item.key: sha256_of(item.path(data_dir / "raw")) for item in RAW_FILES}


def stamp_save_time(path: Path) -> None:
    """GeoPackage가 남기는 저장 시각만 바꾼다."""
    connection = sqlite3.connect(path)
    with connection:
        connection.execute("UPDATE gpkg_contents SET last_change = '2000-01-01T00:00:00.000Z'")
    connection.close()


def rebuild_features(data_dir: Path) -> None:
    """OSM 파일을 바꾸면 features.json의 기록과 달라지므로 격자 표를 다시 만든다."""
    build_features(data_dir / "raw", data_dir / "build")


# --- 무엇이 들어가는가 --------------------------------------------------------------------------


def test_the_id_uses_the_two_tables_and_two_content_hashes(data_dir: Path) -> None:
    inputs = load(data_dir)

    assert sorted(inputs.hashes) == [
        "city_boundary_content",
        "excluded_cells.parquet",
        "features.parquet",
        "heritage_content",
    ]
    for name in ("features.parquet", "excluded_cells.parquet"):
        assert inputs.hashes[name] == sha256_of(data_dir / "build" / name)


def test_the_hashes_can_be_recomputed_from_the_parts(data_dir: Path) -> None:
    """지도 단계처럼 분석 결과를 다시 확인하는 쪽이 같은 함수를 쓸 수 있어야 한다."""
    raw, build = data_dir / "raw", data_dir / "build"
    outputs = json.loads((build / "features.json").read_text(encoding="utf-8"))["outputs"]

    hashes = analysis_hashes(
        outputs["features"]["sha256"],
        outputs["excluded_cells"]["sha256"],
        load_heritage(HERITAGE_BOUNDARY.path(raw), ATTRIBUTES.path(raw)),
        read_boundary(CITY_BOUNDARY.path(raw)),
    )

    assert hashes == load(data_dir).hashes


def test_source_file_hashes_stay_in_the_datasets_record(data_dir: Path) -> None:
    inputs = load(data_dir)

    recorded = {
        f"{dataset_id}/{name}": digest
        for dataset_id, entry in inputs.datasets.items()
        for name, digest in entry["files"].items()
    }
    assert recorded == file_hashes(data_dir)


# --- 내용이 같으면 같은 ID ---------------------------------------------------------------------


def test_a_different_save_time_does_not_change_the_id(data_dir: Path) -> None:
    before_id, before_files = current_id(data_dir), file_hashes(data_dir)
    rewritten = [
        "khs_designated_boundary/boundary.gpkg",
        "osm_gyeongju/boundary.gpkg",
        "osm_gyeongju/waterways.gpkg",
    ]
    for key in rewritten:
        stamp_save_time(data_dir / "raw" / key)
    rebuild_features(data_dir)

    after_files = file_hashes(data_dir)
    assert [key for key in before_files if before_files[key] != after_files[key]] == rewritten
    assert current_id(data_dir) == before_id


def test_row_and_key_order_in_the_heritage_files_do_not_change_the_id(data_dir: Path) -> None:
    before_id, before_files = current_id(data_dir), file_hashes(data_dir)
    write_heritage(data_dir, list(reversed(zones())), dict(reversed(attributes().items())))

    after_files = file_hashes(data_dir)
    for item in (HERITAGE_BOUNDARY, ATTRIBUTES):
        assert after_files[item.key] != before_files[item.key]
    assert current_id(data_dir) == before_id


def test_values_the_analysis_does_not_read_do_not_change_the_id(data_dir: Path) -> None:
    before_id, before_files = current_id(data_dir), file_hashes(data_dir)
    changed = attributes()
    changed[MANOR] |= {
        "address": "시험용 다른 주소",
        "api_lon": 129.1,
        "api_lat": 35.8,
        "category_detail": "시험용 세부",
        "source_updated_at": "2026-12-22T00:00:00Z",
        "designated_on": "2000-12-31",  # 분석은 지정 연도만 읽는다
    }
    changed[risk_syn.fake_code("11", 99)] = risk_syn.attribute()  # 경계에 없는 유산
    write_heritage(data_dir, attrs=changed)
    boundary = HERITAGE_BOUNDARY.path(data_dir / "raw")
    frame = gpd.read_file(boundary, layer="boundary")
    frame["area_attr_m2"] = 12345
    frame["source_layer"] = "시험용 다른 층"
    frame.to_file(boundary, driver="GPKG", layer="boundary")

    after_files = file_hashes(data_dir)
    for item in (HERITAGE_BOUNDARY, ATTRIBUTES):
        assert after_files[item.key] != before_files[item.key]
    assert current_id(data_dir) == before_id


# --- 값이 다르면 다른 ID -----------------------------------------------------------------------


def moved_by_a_millimetre(zone: risk_syn.Zone) -> risk_syn.Zone:
    """도형의 첫 꼭짓점(닫는 점 포함) 하나만 동쪽으로 1mm 옮긴다."""
    assert isinstance(zone.geometry, Polygon)
    points = list(zone.geometry.exterior.coords)
    x, y = points[0]
    points[0] = points[-1] = (x + 0.001, y)
    return replace(zone, geometry=Polygon(points))


@pytest.mark.parametrize(
    ("code", "zone_kind"),
    [
        (TOMB, "designated"),  # 유산의 위치로 쓰는 도형
        (MANOR, "protection"),  # 지정·보호구역 표시에만 쓰는 도형
    ],
)
def test_moving_one_heritage_coordinate_by_a_millimetre_changes_the_id(
    data_dir: Path, code: str, zone_kind: str
) -> None:
    before = current_id(data_dir)
    moved = [
        moved_by_a_millimetre(z) if (z.code, z.zone_kind) == (code, zone_kind) else z
        for z in zones()
    ]
    write_heritage(data_dir, moved)

    assert current_id(data_dir) != before


def test_moving_the_city_boundary_by_a_millimetre_changes_the_id(data_dir: Path) -> None:
    before = load(data_dir).hashes
    boundary = CITY_BOUNDARY.path(data_dir / "raw")
    frame = gpd.read_file(boundary, layer="boundary")
    frame["geometry"] = frame.geometry.translate(xoff=0.001)
    frame.to_file(boundary, driver="GPKG", layer="boundary")
    rebuild_features(data_dir)

    after = load(data_dir).hashes
    # 격자 표는 그대로여도 경계 내용의 해시가 달라져 ID가 바뀐다.
    for name in ("features.parquet", "excluded_cells.parquet", "heritage_content"):
        assert after[name] == before[name]
    assert after["city_boundary_content"] != before["city_boundary_content"]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("category_mid", "불교조각"),
        ("category_minor", "시험용 소분류"),
        ("category_major", "시험용 대분류"),
        ("era", "시험용 다른 시대"),
        ("name", "시험용 다른 이름"),
        ("designation_name", "국보"),
        ("relocated", True),
        ("designated_on", "2001-01-01"),
    ],
)
def test_changed_classification_date_or_name_changes_the_id(
    data_dir: Path, name: str, value: object
) -> None:
    before = current_id(data_dir)
    changed = attributes()
    changed[TOMB] |= {name: value}
    write_heritage(data_dir, attrs=changed)

    assert current_id(data_dir) != before


# --- 유산 내용의 해시 ---------------------------------------------------------------------------


def sample_heritage(data_dir: Path) -> HeritageData:
    raw = data_dir / "raw"
    return load_heritage(HERITAGE_BOUNDARY.path(raw), ATTRIBUTES.path(raw))


def heritage_hash(data: HeritageData) -> str:
    return analysis_hashes("f", "e", data, box(0, 0, 1, 1))["heritage_content"]


def changed_value(record: HeritageRecord, name: str) -> object:
    """기록 항목의 값을 다른 값으로 바꾼다. 새 항목이 생기면 이 함수도 고쳐야 통과한다."""
    value = getattr(record, name)
    rules: dict[str, Callable[[], object]] = {
        "geometry": lambda: translate(value, xoff=0.001),
        "type": lambda: next(kind for kind in HeritageType if kind != value),
        "excluded_reason": lambda: next(r for r in ExcludedReason if r != value),
        "relocated": lambda: not value,
        "has_attributes": lambda: not value,
        "designated_year": lambda: (value or 0) + 1,
    }
    if name in rules:
        return rules[name]()
    assert value is None or isinstance(value, str), name
    return f"{value}-시험용"


@pytest.mark.parametrize("name", [field.name for field in fields(HeritageRecord)])
def test_every_record_field_reaches_the_content_hash(data_dir: Path, name: str) -> None:
    data = sample_heritage(data_dir)
    first = data.records[0]
    changes: dict[str, Any] = {name: changed_value(first, name)}
    edited = replace(first, **changes)

    changed = replace(data, records=(edited, *data.records[1:]))

    assert heritage_hash(changed) != heritage_hash(data)


def test_record_and_geometry_order_do_not_change_the_content_hash(data_dir: Path) -> None:
    data = sample_heritage(data_dir)
    shuffled = HeritageData(
        records=tuple(reversed(data.records)),
        designated_geometries=tuple(reversed(data.designated_geometries)),
        protection_geometries=tuple(reversed(data.protection_geometries)),
    )

    assert heritage_hash(shuffled) == heritage_hash(data)


def test_the_two_zone_kinds_are_hashed_apart(data_dir: Path) -> None:
    data = sample_heritage(data_dir)
    swapped = replace(
        data,
        designated_geometries=data.protection_geometries,
        protection_geometries=data.designated_geometries,
    )

    assert heritage_hash(swapped) != heritage_hash(data)


def test_height_values_are_not_part_of_the_geometry_content(data_dir: Path) -> None:
    data = sample_heritage(data_dir)
    first = data.records[0]
    assert isinstance(first.geometry, MultiPolygon)
    raised = Polygon([(x, y, 7.0) for x, y in first.geometry.geoms[0].exterior.coords])
    edited = replace(first, geometry=MultiPolygon([raised]))

    changed = replace(data, records=(edited, *data.records[1:]))

    assert heritage_hash(changed) == heritage_hash(data)


def test_a_value_of_an_unknown_kind_is_an_error_not_a_silent_omission(data_dir: Path) -> None:
    data = sample_heritage(data_dir)
    edited = replace(data.records[0], era=date(2000, 1, 1))  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="date"):
        heritage_hash(replace(data, records=(edited,)))
