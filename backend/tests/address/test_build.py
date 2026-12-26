"""`data/address/` 만들기, 명령, 서버가 읽는 저장소. 모두 지어낸 자료다."""

import json
import shutil
from pathlib import Path

import pytest

from chigis.address import build
from chigis.address.__main__ import main
from chigis.address.areas import AreaError
from chigis.address.build import AddressBuildError, build_address
from chigis.address.result import (
    DIRNAME,
    DOCUMENT_NAME,
    AddressStore,
    read_index,
)
from chigis.address.search import Address, AddressIndex
from chigis.address.texts import NOTES, OFFICIAL_NOTE
from chigis.results import ResultUnavailableError
from tests.address import support


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("address") / "data"
    support.build_world(data_dir)
    build_address(data_dir)
    return data_dir


@pytest.fixture
def copied(world: Path, tmp_path: Path) -> Path:
    """만든 결과까지 있는 자료 폴더의 사본(시험에서 고친다)."""
    return Path(shutil.copytree(world, tmp_path / "data"))


def index_of(data_dir: Path) -> AddressIndex:
    index = AddressStore(data_dir).index()
    assert index is not None
    return index


def one(index: AddressIndex, road: str, main: int) -> Address:
    road_name = support.NAMES.roads[road]
    return index.addresses[index.numbers[road_name, main, 0][0]]


def output(data_dir: Path, name: str) -> Path:
    return data_dir / DIRNAME / name


def test_the_summary_counts_every_address_once(world: Path) -> None:
    document = AddressStore(world).current()

    assert document is not None
    assert document.address_count == len(support.ADDRESSES)
    assert [(p.source, p.within_m) for p in document.places] == [
        ("official", None),
        ("building", 100),
        ("estimate", 150),
        ("estimate", 300),
        ("estimate", 500),
        ("area", None),
    ]
    assert sum(p.count for p in document.places) == len(support.ADDRESSES)
    assert document.places[1].count == len(support.BUILDINGS)
    assert document.places[1].percent == round(100 * len(support.BUILDINGS) / 138, 1)
    assert document.checks.hidden.trials == 3 * len(support.BUILDINGS)
    assert [b.within_m for b in document.checks.hidden.bands] == [150, 300, 500]
    groups = document.checks.independent.groups
    assert [(g.source, g.within_m) for g in groups] == [
        ("building", 100),
        ("estimate", 150),
        ("estimate", 300),
        ("estimate", 500),
    ]
    assert document.checks.independent.count == sum(g.count for g in groups) == 3
    assert document.official is None
    assert document.notes == list(NOTES)
    assert [s.dataset_id for s in document.sources] == [
        "juso_addresses",
        "sbiz_building_points",
        "osm_roads",
        "osm_gyeongju",
    ]
    assert all(s.license and s.attribution for s in document.sources)
    assert "files" not in document.summary().model_dump()


def test_each_address_gets_the_best_kind_of_place(world: Path) -> None:
    index = index_of(world)

    building = one(index, support.A, 2).place
    estimate = one(index, support.A, 1).place
    town = one(index, support.C, 5).place
    district = one(index, support.C, 9).place

    assert (building.source, building.basis, building.within_m) == ("building", "shops", 100)
    assert (building.lon, building.lat) == support.on_a(20, 10)
    assert (estimate.source, estimate.basis, estimate.within_m) == ("estimate", "road_shape", 150)
    assert estimate.lon is not None
    assert estimate.lon == pytest.approx(support.on_a(10)[0], abs=2e-5)
    west, south, east, north = estimate.bounds
    assert east - west == pytest.approx(300 * support.METER_LON, rel=0.02)
    assert north - south == pytest.approx(300 * support.METER_LAT, rel=0.02)
    assert (town.source, town.basis, town.area_name) == ("area", "town", "가상동")
    assert (town.lon, town.lat, town.within_m) == (None, None, None)
    assert (district.source, district.basis, district.area_name) == ("area", "district", "가상읍")


def test_the_side_road_uses_lot_neighbours(world: Path) -> None:
    place = one(index_of(world), support.B, 5).place

    assert (place.source, place.basis, place.within_m) == ("estimate", "lots", 500)


def test_the_same_input_gives_the_same_tables(world: Path, copied: Path) -> None:
    before = output(world, "addresses.parquet").read_bytes()

    build_address(copied)

    assert output(copied, "addresses.parquet").read_bytes() == before
    assert not list((copied / DIRNAME).glob("*.part"))


def test_official_entrances_replace_only_their_addresses(
    world: Path, copied: Path, tmp_path: Path
) -> None:
    before = index_of(world)
    public = AddressStore(world).current()
    messages: list[str] = []

    document = build_address(
        copied, entrances=support.entrance_file(tmp_path), report=messages.append
    )

    index = index_of(copied)
    exact, withheld, serials = (one(index, support.A, n).place for n in (1, 2, 3))
    assert (exact.source, exact.basis, exact.within_m) == ("official", "entrance", None)
    assert (exact.lon, exact.lat) == pytest.approx(support.on_a(10, 30), abs=2e-6)
    west, _, east, _ = exact.bounds
    assert east - west == pytest.approx(200 * support.METER_LON, rel=0.02)
    assert (withheld.source, withheld.basis) == ("area", "withheld")
    assert (withheld.lon, withheld.area_name) == (None, "가상동")
    assert serials.source == "official"
    assert one(index, support.A, 5).place == one(before, support.A, 5).place
    assert document.official is not None
    assert (document.official.matched, document.official.withheld) == (2, 1)
    assert document.official.unmatched == 1000
    assert document.notes == [*NOTES, OFFICIAL_NOTE]
    assert public is not None
    assert document.checks == public.checks
    assert any("지어낸 표본" in message for message in messages)


def test_a_bad_entrance_file_keeps_the_previous_result(copied: Path, tmp_path: Path) -> None:
    before = output(copied, DOCUMENT_NAME).read_bytes()
    broken = tmp_path / "entrc_gyeongbuk.txt"
    broken.write_bytes(b"a|b")

    with pytest.raises(AddressBuildError, match="18개가 아닙니다"):
        build_address(copied, entrances=broken)

    assert output(copied, DOCUMENT_NAME).read_bytes() == before


@pytest.mark.parametrize(
    "dataset_id", ["juso_addresses", "sbiz_building_points", "osm_roads", "osm_gyeongju"]
)
def test_missing_data_explains_how_to_get_it(copied: Path, dataset_id: str) -> None:
    shutil.rmtree(copied / "raw" / dataset_id)

    with pytest.raises(AddressBuildError, match="uv run chigis fetch"):
        build_address(copied)


def test_a_changed_file_is_not_used(copied: Path) -> None:
    (copied / "raw" / "juso_addresses" / "names.json").write_bytes(b"{}")

    with pytest.raises(AddressBuildError, match="수집 기록과 다릅니다"):
        build_address(copied)


def test_a_catalog_without_the_source_is_refused(copied: Path) -> None:
    path = copied / "catalog" / "datasets.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    catalog["datasets"] = [d for d in catalog["datasets"] if d["dataset_id"] != "osm_roads"]
    path.write_text(json.dumps(catalog), encoding="utf-8")

    with pytest.raises(AddressBuildError, match="osm_roads"):
        build_address(copied)


def test_a_failure_while_writing_leaves_the_old_result(
    copied: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = {name: output(copied, name).read_bytes() for name in (DOCUMENT_NAME, "lots.parquet")}
    real = Path.write_bytes

    def fail_on_document(self: Path, data: bytes) -> int:
        if self.name.startswith(f".{DOCUMENT_NAME}"):
            raise OSError(28, "시험용 디스크 가득")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", fail_on_document)

    with pytest.raises(OSError, match="가득"):
        build_address(copied)

    assert {name: output(copied, name).read_bytes() for name in before} == before
    assert not list((copied / DIRNAME).glob("*.part"))


def test_a_failure_while_renaming_leaves_no_mixed_result(
    copied: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = Path.replace

    def fail_on_lots(self: Path, target: Path) -> Path:
        if Path(target).name == "lots.parquet":
            raise OSError(5, "시험용 오류")
        return real(self, target)

    monkeypatch.setattr(Path, "replace", fail_on_lots)

    with pytest.raises(OSError, match="시험용"):
        build_address(copied)

    # 요약을 먼저 지우므로 '만들지 않음'이 되고, 새 표와 옛 요약이 섞이지 않는다.
    assert AddressStore(copied).current() is None


def test_the_store_refuses_a_table_that_does_not_match(copied: Path) -> None:
    store = AddressStore(copied)
    assert store.index() is not None

    table = output(copied, "lots.parquet")
    table.write_bytes(table.read_bytes() + b"x")

    with pytest.raises(ResultUnavailableError, match="기록과 다릅니다"):
        store.index()
    with pytest.raises(ResultUnavailableError):
        store.index()
    table.unlink()
    with pytest.raises(ResultUnavailableError, match="읽을 수 없습니다"):
        store.index()


def test_the_store_reads_a_new_result(copied: Path, tmp_path: Path) -> None:
    store = AddressStore(copied)
    first = store.index()
    assert first is not None
    assert store.index() is first

    build_address(copied, entrances=support.entrance_file(tmp_path))

    second = store.index()
    assert second is not None
    assert one(second, support.A, 1).place.source == "official"


def test_nothing_built_means_no_index(tmp_path: Path) -> None:
    assert AddressStore(tmp_path).index() is None


def test_a_table_with_other_columns_is_refused(world: Path) -> None:
    lots = output(world, "lots.parquet").read_bytes()

    with pytest.raises(ValueError, match="열이 다릅니다"):
        read_index(lots, lots)


def test_the_command_reports_the_counts(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))

    assert main([]) == 0

    printed = capsys.readouterr().out
    assert "주소 138건의 자리를 만들었습니다" in printed
    assert "가게가 있는 건물의 좌표: 62건" in printed
    assert "어림 150m:" in printed
    assert "만든 파일: data 폴더의 address/" in printed


def test_the_command_fails_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "empty"))

    assert main([]) == 1

    errors = capsys.readouterr().err
    assert "uv run chigis fetch" in errors
    assert "쓸 수 있는 결과가 없습니다" in errors


def test_the_command_says_the_previous_result_is_kept(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))
    (copied / "raw" / "juso_addresses" / "names.json").write_bytes(b"{}")

    assert main([]) == 1

    errors = capsys.readouterr().err
    assert "수집 기록과 다릅니다" in errors
    assert "이전에 만든 결과는 그대로 둡니다" in errors


def test_the_command_does_not_claim_a_result_after_a_failed_swap(
    copied: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copied))
    real = Path.replace

    def fail_on_lots(self: Path, target: Path) -> Path:
        if Path(target).name == "lots.parquet":
            raise OSError(5, "시험용 오류")
        return real(self, target)

    monkeypatch.setattr(Path, "replace", fail_on_lots)

    assert main([]) == 1

    errors = capsys.readouterr().err
    assert "시험용 오류" in errors
    assert "그대로" not in errors
    assert "쓸 수 있는 결과가 없습니다" in errors


def test_the_command_help_is_korean(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--help"])

    assert stopped.value.code == 0
    printed = capsys.readouterr().out
    assert "--entrances" in printed
    assert "도움말을 표시하고 종료합니다" in printed


def test_the_areas_must_have_somewhere_to_point(
    copied: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def empty(*args: object) -> dict[str, object]:
        raise AreaError("시험용: 범위를 만들 수 없습니다.")

    monkeypatch.setattr(build, "town_areas", empty)

    with pytest.raises(AddressBuildError, match="범위를 만들 수 없습니다"):
        build_address(copied)
