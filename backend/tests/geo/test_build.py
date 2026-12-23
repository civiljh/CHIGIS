"""build_features를 인공 자료로 끝까지 실행해 본다. 인공 자료는 tests/geo/synthetic.py가 만든다."""

import hashlib
import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyproj import Transformer
from shapely.geometry import LineString

from chigis.geo import build
from chigis.geo.build import FeatureBuild, build_features, main, verify_outputs
from chigis.geo.errors import FeatureValidationError, InputDataError
from chigis.geo.features import (
    AVAILABLE_FEATURES,
    FEATURE_DEFINITIONS,
    FEATURE_SET_VERSION,
    MISSING_FEATURES,
)
from tests.geo import synthetic as syn

OUTPUT_NAMES = ("excluded_cells.parquet", "features.json", "features.parquet")
SPEC_CELL = syn.CELL


@dataclass(frozen=True)
class Built:
    raw: syn.RawPaths
    build_dir: Path
    result: FeatureBuild


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> syn.RawPaths:
    return syn.make_raw_dir(tmp_path_factory.mktemp("raw"))


@pytest.fixture(scope="module")
def built(raw: syn.RawPaths, tmp_path_factory: pytest.TempPathFactory) -> Built:
    build_dir = tmp_path_factory.mktemp("build")
    return Built(raw, build_dir, build_features(raw.root, build_dir))


def read_tables(build_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    features = pq.read_table(build_dir / "features.parquet").to_pandas()
    excluded = pq.read_table(build_dir / "excluded_cells.parquet").to_pandas()
    return features, excluded


def copy_raw(source: syn.RawPaths, destination: Path) -> syn.RawPaths:
    shutil.copytree(source.root, destination)
    return syn.RawPaths(destination)


def snapshot(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(directory.iterdir())}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def centres(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    half = SPEC_CELL / 2
    return (
        frame["easting"].to_numpy(dtype=np.float64) + half,
        frame["northing"].to_numpy(dtype=np.float64) + half,
    )


# --- 격자와 제외 ---


def test_counts_match_an_independent_count(built: Built) -> None:
    # ㄱ자 경계: 20열×10행 + 10열×5행 = 250. 수면 조각 안에는 8열×4행 = 32개가 통째로 들어간다.
    assert len(syn.expected_candidate_corners()) == 250
    assert built.result.boundary_cell_count == 250
    assert built.result.water_excluded_count == 32
    assert built.result.cell_count == 218
    assert built.result.land_area_km2 == pytest.approx(2.18)
    assert built.result.feature_set_version == FEATURE_SET_VERSION


def test_cells_are_kept_by_centre_not_by_overlap(built: Built) -> None:
    features, excluded = read_tables(built.build_dir)

    found = {
        (int(e), int(n))
        for e, n in zip(
            pd.concat([features["easting"], excluded["easting"]]),
            pd.concat([features["northing"], excluded["northing"]]),
            strict=True,
        )
    }
    assert found == set(syn.expected_candidate_corners())


def test_excluded_cells_are_exactly_the_water_patch(built: Built) -> None:
    features, excluded = read_tables(built.build_dir)

    expected = {syn.cell_id(e, n) for e, n in syn.cells_inside(syn.WATER_PATCH)}
    assert set(excluded["cell_id"]) == expected
    assert (excluded["reason"] == "water").all()
    assert (excluded["water_fraction"] >= 0.5).all()
    assert features["water_fraction"].max() < 0.5
    assert set(features["cell_id"]).isdisjoint(excluded["cell_id"])
    assert len(features) + len(excluded) == built.result.boundary_cell_count


def test_water_patch_cells_get_no_features_at_all(built: Built) -> None:
    features, excluded = read_tables(built.build_dir)

    assert set(excluded.columns) == {"cell_id", "easting", "northing", "reason", "water_fraction"}
    assert not set(excluded["cell_id"]) & set(features["cell_id"])


def test_tables_have_the_documented_columns_and_types(built: Built) -> None:
    features = pq.read_table(built.build_dir / "features.parquet")
    excluded = pq.read_table(built.build_dir / "excluded_cells.parquet")

    assert features.column_names == [
        "cell_id",
        "easting",
        "northing",
        "lon",
        "lat",
        *AVAILABLE_FEATURES,
    ]
    assert features.schema.field("cell_id").type == pa.string()
    assert features.schema.field("easting").type == pa.int32()
    assert features.schema.field("northing").type == pa.int32()
    assert features.schema.field("lon").type == pa.float64()
    assert features.schema.field("lat").type == pa.float64()
    for name in AVAILABLE_FEATURES:
        assert features.schema.field(name).type == pa.float32(), name
    assert excluded.column_names == ["cell_id", "easting", "northing", "reason", "water_fraction"]
    assert excluded.schema.field("easting").type == pa.int32()
    assert excluded.schema.field("northing").type == pa.int32()
    assert excluded.schema.field("reason").type == pa.string()
    assert excluded.schema.field("water_fraction").type == pa.float32()


def test_missing_features_have_no_columns(built: Built) -> None:
    features = pq.read_table(built.build_dir / "features.parquet")

    assert set(features.column_names).isdisjoint(MISSING_FEATURES)


@pytest.mark.parametrize("name", ["features", "excluded"])
def test_rows_are_sorted_north_first_then_west_first(built: Built, name: str) -> None:
    table = read_tables(built.build_dir)[0 if name == "features" else 1]

    pairs = list(zip(table["northing"], table["easting"], strict=True))
    assert pairs == sorted(pairs, key=lambda pair: (-pair[0], pair[1]))
    assert table["cell_id"].is_unique


def test_cell_ids_corners_and_centres_agree(built: Built) -> None:
    features, _ = read_tables(built.build_dir)

    ids = [
        f"100m_E{e}_N{n}" for e, n in zip(features["easting"], features["northing"], strict=True)
    ]
    assert list(features["cell_id"]) == ids
    assert (features["easting"] % SPEC_CELL == 0).all()
    assert (features["northing"] % SPEC_CELL == 0).all()
    centre_e, centre_n = centres(features)
    lon, lat = Transformer.from_crs(5179, 4326, always_xy=True).transform(centre_e, centre_n)
    assert np.allclose(features["lon"], lon, atol=1e-10)
    assert np.allclose(features["lat"], lat, atol=1e-10)


# --- 피처 값 (정답을 아는 인공 지형) ---


def test_terrain_features_match_the_known_plane(built: Built) -> None:
    features, _ = read_tables(built.build_dir)
    centre_e, centre_n = centres(features)

    # 표고는 GDAL의 좌표 변환 근사 때문에 경사면에서 0.1m 안팎의 차이가 난다.
    np.testing.assert_allclose(features["elevation_m"], syn.plane(centre_e, centre_n), atol=0.3)
    np.testing.assert_allclose(features["slope_deg"], syn.EXPECTED_SLOPE_DEG, atol=0.1)
    np.testing.assert_allclose(features["relief_500m"], syn.expected_plane_relief(), atol=0.5)
    np.testing.assert_allclose(features["tpi_500m"], 0.0, atol=0.2)


def test_distances_are_measured_from_the_centre_to_the_straight_lines(built: Built) -> None:
    features, _ = read_tables(built.build_dir)
    centre_e, centre_n = centres(features)

    expected = np.array(
        [syn.expected_distances(e, n) for e, n in zip(centre_e, centre_n, strict=True)]
    )

    # 경계 한가운데 수로(canal)는 거리에서 빠지고, 경계 밖 하천은 반영된다.
    np.testing.assert_allclose(features["dist_water_m"], expected[:, 0], atol=0.01)
    np.testing.assert_allclose(features["dist_river_m"], expected[:, 1], atol=0.01)
    assert (features["dist_water_m"] <= features["dist_river_m"]).all()


def test_landcover_fractions_follow_the_patches(built: Built) -> None:
    features, _ = read_tables(built.build_dir)
    by_id = features.set_index("cell_id")

    def interior(patch: tuple[int, syn.Extent]) -> list[str]:
        west, south, east, north = patch[1]
        return [
            syn.cell_id(e, n)
            for e, n in syn.cells_inside(patch)
            if west + 100 <= e and e + 200 <= east and south + 100 <= n and n + 200 <= north
        ]

    crop, built_up = interior(syn.CROP_PATCH), interior(syn.BUILT_PATCH)
    assert crop
    assert built_up
    assert (by_id.loc[crop, "crop_fraction"] == 1.0).all()
    assert (by_id.loc[built_up, "built_fraction"] == 1.0).all()
    northern = features[
        (features["northing"] >= syn.N0 + 1000)
        & (features["cell_id"] != syn.cell_id(*syn.POND_CELL))
    ]
    assert len(northern) == 49
    assert (northern["tree_fraction"] == 1.0).all()
    # 인공 래스터에는 네 가지 코드만 있으므로 비율의 합이 1이다.
    total = features[["tree_fraction", "crop_fraction", "built_fraction", "water_fraction"]].sum(
        axis=1
    )
    np.testing.assert_allclose(total, 1.0, atol=1e-6)


def test_a_cell_with_a_small_pond_stays_in_the_analysis_with_its_water_share(
    built: Built,
) -> None:
    features, excluded = read_tables(built.build_dir)
    pond_id = syn.cell_id(*syn.POND_CELL)

    row = features[features["cell_id"] == pond_id]

    assert len(row) == 1
    assert pond_id not in set(excluded["cell_id"])
    assert 0.2 <= float(row["water_fraction"].iloc[0]) <= 0.4  # 못은 격자의 30%
    assert (features[features["water_fraction"] > 0]["water_fraction"] < 0.5).all()


# --- features.json ---


def test_metadata_describes_the_build(built: Built) -> None:
    metadata = json.loads((built.build_dir / "features.json").read_text(encoding="utf-8"))
    features, excluded = read_tables(built.build_dir)

    assert metadata["feature_set_version"] == "features-1.0"
    assert datetime.fromisoformat(metadata["created_at"]).tzinfo is not None
    assert metadata["created_at"] == built.result.created_at
    assert metadata["grid"]["cell_size_m"] == 100
    assert metadata["grid"]["crs"] == "EPSG:5179"
    assert metadata["processing"]["warp_error_tolerance_px"] == 0.0
    assert metadata["boundary_cell_count"] == 250
    assert metadata["water_excluded_count"] == len(excluded) == 32
    assert metadata["cell_count"] == len(features) == 218
    assert metadata["land_area_km2"] == pytest.approx(len(features) * 0.01)
    assert metadata["land_area_km2"] == built.result.land_area_km2


def test_metadata_lists_available_and_missing_feature_definitions(built: Built) -> None:
    metadata = json.loads((built.build_dir / "features.json").read_text(encoding="utf-8"))

    assert [item["name"] for item in metadata["features"]] == [d.name for d in FEATURE_DEFINITIONS]
    statuses = {item["name"]: item["status"] for item in metadata["features"]}
    assert all(statuses[name] == "available" for name in AVAILABLE_FEATURES)
    assert all(statuses[name] == "missing" for name in MISSING_FEATURES)
    for item in metadata["features"]:
        assert set(item) == {
            "name",
            "status",
            "unit",
            "source_dataset",
            "source_resolution_m",
            "description",
        }


def test_metadata_records_input_hashes_and_feature_statistics(built: Built) -> None:
    metadata = json.loads((built.build_dir / "features.json").read_text(encoding="utf-8"))
    features, _ = read_tables(built.build_dir)

    expected_hashes = {
        "osm_gyeongju/boundary.gpkg": sha256(built.raw.boundary),
        "osm_gyeongju/waterways.gpkg": sha256(built.raw.waterways),
        "cop_dem_glo30/dem.tif": sha256(built.raw.dem),
        "esa_worldcover_2021/landcover.tif": sha256(built.raw.landcover),
    }
    assert metadata["input_sha256"] == expected_hashes
    assert list(metadata["feature_stats"]) == list(AVAILABLE_FEATURES)
    for name in AVAILABLE_FEATURES:
        column = features[name].to_numpy()
        stats = metadata["feature_stats"][name]
        assert stats["min"] == pytest.approx(float(column.min()), abs=1e-5)
        assert stats["median"] == pytest.approx(float(np.median(column)), abs=1e-5)
        assert stats["max"] == pytest.approx(float(column.max()), abs=1e-5)


def test_metadata_names_both_tables_with_row_counts_and_hashes(built: Built) -> None:
    metadata = json.loads((built.build_dir / "features.json").read_text(encoding="utf-8"))
    features, excluded = read_tables(built.build_dir)

    assert metadata["outputs"] == {
        "features": {
            "file": "features.parquet",
            "rows": len(features),
            "sha256": sha256(built.build_dir / "features.parquet"),
        },
        "excluded_cells": {
            "file": "excluded_cells.parquet",
            "rows": len(excluded),
            "sha256": sha256(built.build_dir / "excluded_cells.parquet"),
        },
    }
    assert verify_outputs(built.build_dir) == metadata


def test_a_build_leaves_exactly_the_three_outputs(built: Built) -> None:
    assert tuple(sorted(path.name for path in built.build_dir.iterdir())) == OUTPUT_NAMES


# --- 재현성과 덮어쓰기 ---


def test_running_twice_gives_identical_tables(
    raw: syn.RawPaths, built: Built, tmp_path: Path
) -> None:
    again = build_features(raw.root, tmp_path / "nested" / "build")

    first, second = built.build_dir, again.features_path.parent
    for name in ("features.parquet", "excluded_cells.parquet"):
        assert pq.read_table(first / name).equals(pq.read_table(second / name))
        assert (first / name).read_bytes() == (second / name).read_bytes()
    one = json.loads((first / "features.json").read_text(encoding="utf-8"))
    two = json.loads((second / "features.json").read_text(encoding="utf-8"))
    one.pop("created_at")
    two.pop("created_at")
    assert one == two


def test_rebuilding_into_the_same_folder_replaces_all_three_files(
    raw: syn.RawPaths, tmp_path: Path
) -> None:
    first = build_features(raw.root, tmp_path)
    before = snapshot(tmp_path)

    second = build_features(raw.root, tmp_path)

    assert tuple(sorted(snapshot(tmp_path))) == OUTPUT_NAMES
    assert snapshot(tmp_path)["features.parquet"] == before["features.parquet"]
    assert second.created_at >= first.created_at
    verify_outputs(tmp_path)


# --- 입력 범위와 좌표계 ---


def test_dem_that_misses_the_outer_margin_still_gives_identical_values(
    raw: syn.RawPaths, built: Built, tmp_path: Path
) -> None:
    # 실제 자료처럼 3km 여유 중 바깥쪽을 덮지 못해도, 격자와 반경 500m 창을 덮으면 같은 결과다.
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_dem(variant.dem, syn.margin_extent(syn.CELLS_PLUS_WINDOW_MARGIN_M))

    build_features(variant.root, tmp_path / "build")

    expected, _ = read_tables(built.build_dir)
    actual, _ = read_tables(tmp_path / "build")
    pd.testing.assert_frame_equal(
        actual.drop(columns=["elevation_m", "slope_deg", "relief_500m", "tpi_500m"]),
        expected.drop(columns=["elevation_m", "slope_deg", "relief_500m", "tpi_500m"]),
    )
    for name in ("elevation_m", "slope_deg", "relief_500m", "tpi_500m"):
        np.testing.assert_allclose(actual[name], expected[name], atol=1e-3)


def test_dem_missing_part_of_the_cells_stops_and_names_the_dem(
    raw: syn.RawPaths, tmp_path: Path
) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    east_missing = (syn.E0 - 1000, syn.N0 - 1000, syn.E0 + 1000, syn.N0 + 2600)
    syn.write_dem(variant.dem, east_missing)

    with pytest.raises(
        InputDataError, match=r"표고 자료\(cop_dem_glo30\).*다 덮지 못합니다"
    ) as caught:
        build_features(variant.root, tmp_path / "build")

    assert "0이나 평균으로 채우지 않습니다" in str(caught.value)
    assert "토지피복" not in str(caught.value)
    assert not (tmp_path / "build").exists()


def test_dem_covering_less_than_the_500m_window_is_not_enough(
    raw: syn.RawPaths, tmp_path: Path
) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_dem(variant.dem, syn.margin_extent(300))

    with pytest.raises(InputDataError, match=r"표고 자료\(cop_dem_glo30\)"):
        build_features(variant.root, tmp_path / "build")


def test_landcover_missing_part_of_the_cells_stops_and_names_the_landcover(
    raw: syn.RawPaths, tmp_path: Path
) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_landcover(
        variant.landcover, (syn.E0 - 200, syn.N0 - 200, syn.E0 + 1000, syn.N0 + 1800)
    )

    with pytest.raises(
        InputDataError, match=r"토지피복 자료\(esa_worldcover_2021\).*다 덮지 못합니다"
    ):
        build_features(variant.root, tmp_path / "build")

    assert not (tmp_path / "build").exists()


def test_every_insufficient_dataset_is_reported_together(raw: syn.RawPaths, tmp_path: Path) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_dem(variant.dem, (syn.E0 - 1000, syn.N0 - 1000, syn.E0 + 1000, syn.N0 + 2600))
    syn.write_landcover(
        variant.landcover, (syn.E0 - 200, syn.N0 - 200, syn.E0 + 1000, syn.N0 + 1800)
    )

    with pytest.raises(InputDataError) as caught:
        build_features(variant.root, tmp_path / "build")

    assert "표고 자료(cop_dem_glo30)" in str(caught.value)
    assert "토지피복 자료(esa_worldcover_2021)" in str(caught.value)


def test_unknown_landcover_codes_stop_the_run(raw: syn.RawPaths, tmp_path: Path) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    odd = (77, (syn.E0 + 100, syn.N0 + 1000, syn.E0 + 300, syn.N0 + 1300))
    syn.write_landcover(variant.landcover, patches=(*syn.DEFAULT_PATCHES, odd))

    with pytest.raises(InputDataError, match="분류표에 없는 코드"):
        build_features(variant.root, tmp_path / "build")


def test_dem_without_a_crs_stops_the_run(raw: syn.RawPaths, tmp_path: Path) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_dem(variant.dem, crs=None)

    with pytest.raises(InputDataError, match="좌표계 정보가 없습니다"):
        build_features(variant.root, tmp_path / "build")


def test_dem_in_another_crs_stops_the_run(raw: syn.RawPaths, tmp_path: Path) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_dem(variant.dem, crs="EPSG:5179")

    with pytest.raises(InputDataError, match="기대와 다릅니다"):
        build_features(variant.root, tmp_path / "build")


def test_missing_input_files_are_all_listed(raw: syn.RawPaths, tmp_path: Path) -> None:
    variant = copy_raw(raw, tmp_path / "raw")
    variant.dem.unlink()
    variant.waterways.unlink()

    with pytest.raises(InputDataError) as caught:
        build_features(variant.root, tmp_path / "build")

    assert str(variant.dem) in str(caught.value)
    assert str(variant.waterways) in str(caught.value)


# --- 실패했을 때 이전 결과 보존 ---


def build_old_results(raw: syn.RawPaths, directory: Path) -> dict[str, bytes]:
    """이전 결과를 만든다. 세 파일 모두 새 결과와 달라지도록 수계를 바꾸고 수면 조각을 뺀다."""
    old = copy_raw(raw, directory.parent / "old-raw")
    no_water = tuple(patch for patch in syn.DEFAULT_PATCHES if patch is not syn.WATER_PATCH)
    syn.write_landcover(old.landcover, patches=no_water)
    syn.write_waterways(
        old.waterways,
        [("river", LineString([(syn.E0 - 100, syn.N0 - 50), (syn.E0 + 5000, syn.N0 - 50)]))],
    )
    build_features(old.root, directory)
    return snapshot(directory)


def test_input_error_keeps_the_previous_results(raw: syn.RawPaths, tmp_path: Path) -> None:
    build_dir = tmp_path / "build"
    before = build_old_results(raw, build_dir)
    variant = copy_raw(raw, tmp_path / "raw")
    syn.write_dem(variant.dem, crs=None)

    with pytest.raises(InputDataError):
        build_features(variant.root, build_dir)

    assert snapshot(build_dir) == before


def test_failed_pre_save_validation_keeps_the_previous_results(
    raw: syn.RawPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_dir = tmp_path / "build"
    before = build_old_results(raw, build_dir)

    def reject(*_: object) -> None:
        raise FeatureValidationError("시험용으로 검사를 실패시킵니다.")

    monkeypatch.setattr(build, "validate_tables", reject)

    with pytest.raises(FeatureValidationError, match="시험용"):
        build_features(raw.root, build_dir)

    assert snapshot(build_dir) == before


def failing_replace(call_number: int) -> Callable[[Path, Path], None]:
    """call_number번째 이름 바꾸기에서만 실패하는 대체 함수."""
    calls = {"count": 0}

    def replace(source: Path, destination: Path) -> None:
        calls["count"] += 1
        if calls["count"] == call_number:
            raise OSError("시험용으로 이름 바꾸기를 실패시킵니다.")
        os.replace(source, destination)

    return replace


@pytest.mark.parametrize("failing_call", [1, 2, 3])
def test_a_rename_failure_restores_all_three_previous_files(
    raw: syn.RawPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing_call: int
) -> None:
    build_dir = tmp_path / "build"
    before = build_old_results(raw, build_dir)
    monkeypatch.setattr(build, "_replace_file", failing_replace(failing_call))

    with pytest.raises(OSError, match="시험용"):
        build_features(raw.root, build_dir)

    # 하나만 새것인 상태가 남지 않는다. 세 파일 모두 이전 내용 그대로이고 임시·백업 파일도 없다.
    assert snapshot(build_dir) == before
    verify_outputs(build_dir)


@pytest.mark.parametrize("failing_call", [1, 2, 3])
def test_a_rename_failure_on_the_first_build_leaves_nothing(
    raw: syn.RawPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing_call: int
) -> None:
    build_dir = tmp_path / "build"
    monkeypatch.setattr(build, "_replace_file", failing_replace(failing_call))

    with pytest.raises(OSError, match="시험용"):
        build_features(raw.root, build_dir)

    assert list(build_dir.iterdir()) == []


def test_a_successful_rebuild_changes_all_three_files(raw: syn.RawPaths, tmp_path: Path) -> None:
    build_dir = tmp_path / "build"
    before = build_old_results(raw, build_dir)

    build_features(raw.root, build_dir)

    after = snapshot(build_dir)
    assert tuple(after) == OUTPUT_NAMES
    assert all(after[name] != before[name] for name in OUTPUT_NAMES)
    verify_outputs(build_dir)


# --- 일부만 갱신된 상태를 알아채기 ---


def test_verify_outputs_detects_a_table_from_another_build(
    raw: syn.RawPaths, built: Built, tmp_path: Path
) -> None:
    mixed = tmp_path / "mixed"
    shutil.copytree(built.build_dir, mixed)
    other = build_old_results(raw, tmp_path / "other")
    (mixed / "excluded_cells.parquet").write_bytes(other["excluded_cells.parquet"])

    with pytest.raises(FeatureValidationError, match="기록과 다릅니다"):
        verify_outputs(mixed)


def test_verify_outputs_detects_a_missing_file_and_unreadable_metadata(
    built: Built, tmp_path: Path
) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(built.build_dir, copy)
    (copy / "features.parquet").unlink()
    with pytest.raises(FeatureValidationError, match=r"features\.parquet이 없습니다"):
        verify_outputs(copy)

    (copy / "features.json").write_text("{", encoding="utf-8")
    with pytest.raises(FeatureValidationError, match="읽을 수 없습니다"):
        verify_outputs(copy)


def test_verify_outputs_rejects_metadata_without_output_records(
    built: Built, tmp_path: Path
) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(built.build_dir, copy)
    metadata = json.loads((copy / "features.json").read_text(encoding="utf-8"))
    del metadata["outputs"]
    (copy / "features.json").write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(FeatureValidationError, match="outputs"):
        verify_outputs(copy)

    metadata["outputs"] = {"features": {"file": "features.parquet"}, "excluded_cells": {}}
    (copy / "features.json").write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(FeatureValidationError, match=r"outputs\.features"):
        verify_outputs(copy)


# --- 명령줄 ---


def test_command_line_builds_into_data_build(
    raw: syn.RawPaths, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data_dir = tmp_path / "data"
    copy_raw(raw, data_dir / "raw")

    code = main(["--data-dir", str(data_dir)])

    assert code == 0
    output = capsys.readouterr().out
    assert "경계 안 격자: 250개" in output
    assert "수면으로 뺀 격자: 32개" in output
    assert "분석 격자: 218개" in output
    assert tuple(sorted(path.name for path in (data_dir / "build").iterdir())) == OUTPUT_NAMES


def test_command_line_reports_file_system_errors_in_korean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object) -> FeatureBuild:
        raise PermissionError("쓸 수 없는 폴더")

    monkeypatch.setattr(build, "build_features", fail)

    code = main(["--data-dir", str(tmp_path)])

    assert code == 1
    assert capsys.readouterr().err.startswith("오류: 파일을 읽거나 쓰지 못했습니다.")


def test_command_line_reports_errors_in_korean_and_exits_with_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["--data-dir", str(tmp_path / "empty")])

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("오류: 입력 파일이 없습니다")
