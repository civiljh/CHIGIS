"""지도 자료 단계 전체: 만든 파일, 재현성, 실패할 때 남는 것(시험용 인공 자료)."""

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pytest
import shapely

from chigis.mapdata import build
from chigis.risk.errors import OutputCheckError, RiskInputError
from tests.mapdata import support

OLD_MANIFEST = b'{"analysis_id": "old"}\n'


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    support.write_world(tmp_path)
    (tmp_path / "build" / "manifest.json").write_bytes(OLD_MANIFEST)
    return tmp_path


def run(data_dir: Path, messages: list[str] | None = None) -> tuple[str, ...]:
    report = (messages if messages is not None else []).append
    return build.build_map_data(data_dir / "raw", data_dir / "build", report)


def snapshot(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_all_map_files_are_made_and_the_old_manifest_is_removed(data_dir: Path) -> None:
    messages: list[str] = []
    before = snapshot(data_dir / "build")

    outputs = run(data_dir, messages)

    after = snapshot(data_dir / "build")
    assert outputs == build.MAP_OUTPUTS
    assert set(after) == (set(before) - {"manifest.json"}) | set(build.MAP_OUTPUTS)
    assert {name: after[name] for name in before if name != "manifest.json"} == {
        name: data for name, data in before.items() if name != "manifest.json"
    }  # 분석 산출물은 바꾸지 않는다.
    assert len(messages) == 2
    assert "지정·보호구역 5건(유산 4건)" in messages[0]
    assert "48칸" in messages[1]


def test_the_reference_layers_hold_only_what_the_document_lists(data_dir: Path) -> None:
    run(data_dir)

    def features(name: str) -> list[dict[str, Any]]:
        payload = json.loads((data_dir / "build" / "tiles" / name).read_text(encoding="utf-8"))
        assert payload["type"] == "FeatureCollection"
        return payload["features"]  # type: ignore[no-any-return]

    assert len(features("boundary.geojson")) == 1
    assert [f["properties"] for f in features("excluded.geojson")] == [{"reason": "water"}]
    assert len(features("waterways.geojson")) == 2  # 경계에서 먼 하천은 빠진다.
    heritage = features("heritage.geojson")
    assert len(heritage) == 5
    assert set(heritage[0]["properties"]) == {"code", "name", "designation", "zone", "type"}
    assert len(features("heritage_points.geojson")) == 4
    assert "NaN" not in "".join(
        (data_dir / "build" / name).read_text(encoding="utf-8")
        for name in build.MAP_OUTPUTS
        if name.endswith(".geojson")
    )


def test_building_again_gives_the_same_files(data_dir: Path) -> None:
    run(data_dir)
    first = snapshot(data_dir / "build")
    run(data_dir)
    second = snapshot(data_dir / "build")

    changed = {name for name in first if first[name] != second[name]}
    assert changed <= {"context.gpkg"}  # 저장 시각만 다를 수 있다.
    path = data_dir / "build" / "context.gpkg"
    for layer in ("boundary", "heritage"):
        frame = gpd.read_file(path, layer=layer)
        old = data_dir / "first.gpkg"
        old.write_bytes(first["context.gpkg"])
        expected = gpd.read_file(old, layer=layer)
        assert frame.drop(columns="geometry").equals(expected.drop(columns="geometry"))
        assert shapely.equals_exact(frame.geometry, expected.geometry, tolerance=0).all()


@pytest.mark.parametrize(
    "target",
    ["_reference_layers", "_context_bytes", "_tile_bytes", "write_files"],
)
def test_a_failure_leaves_the_folder_as_it_was(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    run(data_dir)
    (data_dir / "build" / "manifest.json").write_bytes(OLD_MANIFEST)
    before = snapshot(data_dir / "build")

    def fail(*args: object, **kwargs: object) -> None:
        raise OutputCheckError(f"{target} 실패")

    monkeypatch.setattr(build, target, fail)

    with pytest.raises(OutputCheckError, match=target):
        run(data_dir)

    after = snapshot(data_dir / "build")
    if target == "write_files":  # 파일을 바꾸기 직전에 manifest를 지운다.
        assert after == {name: data for name, data in before.items() if name != "manifest.json"}
    else:
        assert after == before


def test_a_failure_in_the_first_build_leaves_no_map_files(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = snapshot(data_dir / "build")
    monkeypatch.setattr(build, "verify_grid_tiles", _refuse)

    with pytest.raises(OutputCheckError, match="거부"):
        run(data_dir)

    assert snapshot(data_dir / "build") == before


def _refuse(*args: object) -> None:
    raise OutputCheckError("거부")


def test_scratch_files_are_removed(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))

    run(data_dir)
    monkeypatch.setattr(build, "verify_grid_tiles", _refuse)
    with pytest.raises(OutputCheckError):
        run(data_dir)

    assert list(scratch.iterdir()) == []


def test_stale_inputs_stop_before_anything_changes(data_dir: Path) -> None:
    path = support.raw_files(data_dir)["khs_heritage_attributes/attributes.json"]
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    before = snapshot(data_dir / "build")

    with pytest.raises(RiskInputError, match="바뀌었습니다"):
        run(data_dir)

    assert snapshot(data_dir / "build") == before
