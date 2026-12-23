"""서버가 쓰는 `context.gpkg`: 레이어, 열, 좌표계, 원본 정밀도(시험용 인공 도형)."""

from pathlib import Path
from typing import cast

import geopandas as gpd
import pandas as pd
import pyogrio
import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

from chigis.mapdata import context
from chigis.mapdata.models import HeritageShape
from chigis.risk.errors import OutputCheckError

E0 = 1_155_000
N0 = 1_760_000
CITY = MultiPolygon([box(E0, N0, E0 + 2000.123456, N0 + 1000)])


def shapes() -> list[HeritageShape]:
    return [
        HeritageShape(
            "S2",
            "protection",
            box(E0 + 500, N0, E0 + 540, N0 + 40),
            "시험용 탑",
            "보물",
            "buddhist",
            None,
        ),
        HeritageShape(
            "S1",
            "protection",
            box(E0, N0, E0 + 9, N0 + 9),
            "시험용 고분",
            "사적",
            None,
            "시험 시대",
        ),
        HeritageShape(
            "S1",
            "designated",
            box(E0 + 1.2345678, N0 + 1, E0 + 5, N0 + 5),
            "시험용 고분",
            "사적",
            None,
            "시험 시대",
        ),
    ]


def written(tmp_path: Path) -> Path:
    path = tmp_path / "context.gpkg"
    context.write_context(path, CITY, "시험용 경주시", shapes())
    return path


def missing(value: object) -> bool:
    return value is None or bool(pd.isna(value))


def test_the_boundary_layer_is_one_multipolygon_with_a_name(tmp_path: Path) -> None:
    frame = gpd.read_file(written(tmp_path), layer="boundary")

    assert frame.columns.tolist() == ["name", "geometry"]
    assert frame.crs.to_epsg() == 5179
    assert frame.geom_type.tolist() == ["MultiPolygon"]
    assert frame["name"].tolist() == ["시험용 경주시"]
    assert shapely.equals_exact(frame.geometry.iloc[0], CITY, tolerance=0)  # 반올림하지 않는다


def test_the_heritage_layer_has_one_row_per_shape(tmp_path: Path) -> None:
    frame = gpd.read_file(written(tmp_path), layer="heritage")

    assert frame.columns.tolist() == [
        "heritage_code",
        "name",
        "designation_name",
        "zone_kind",
        "type",
        "era",
        "geometry",
    ]
    assert frame.crs.to_epsg() == 5179
    assert frame.geom_type.tolist() == ["MultiPolygon"] * 3
    assert frame.heritage_code.tolist() == ["S1", "S1", "S2"]
    assert frame.zone_kind.tolist() == ["designated", "protection", "protection"]
    assert frame.name.tolist() == ["시험용 고분", "시험용 고분", "시험용 탑"]
    # frame.type은 도형 종류를 돌려주므로 열은 이름으로 꺼낸다.
    assert [missing(v) for v in frame["type"]] == [True, True, False]
    assert [missing(v) for v in frame["era"]] == [False, False, True]
    expected = MultiPolygon([cast(Polygon, shapes()[2].geometry)])
    assert shapely.equals_exact(frame.geometry.iloc[0], expected, tolerance=0)


def test_empty_values_are_stored_as_null_not_as_text(tmp_path: Path) -> None:
    path = written(tmp_path)

    info = pyogrio.read_info(path, layer="heritage")
    assert set(info["ogr_types"]) == {"OFTString"}
    raw = pyogrio.read_dataframe(
        path, sql="SELECT type FROM heritage WHERE type IS NULL", read_geometry=False
    )
    assert len(raw) == 2


def test_a_shape_list_without_any_type_still_writes(tmp_path: Path) -> None:
    path = tmp_path / "context.gpkg"
    only = [
        HeritageShape("S9", "designated", box(E0, N0, E0 + 9, N0 + 9), "시험용", "명승", None, None)
    ]

    context.write_context(path, CITY, "시험용 경주시", only)
    context.verify_context(path, CITY, "시험용 경주시", only)


def test_verification_accepts_what_was_written(tmp_path: Path) -> None:
    context.verify_context(written(tmp_path), CITY, "시험용 경주시", shapes())


@pytest.mark.parametrize(
    ("city", "name", "change"),
    [
        (CITY, "다른 이름", None),
        (MultiPolygon([box(E0, N0, E0 + 2000, N0 + 1000)]), "시험용 경주시", None),
        (CITY, "시험용 경주시", "fewer"),
        (CITY, "시험용 경주시", "other type"),
    ],
)
def test_verification_notices_differences(
    tmp_path: Path, city: MultiPolygon, name: str, change: str | None
) -> None:
    path = written(tmp_path)
    expected = shapes()
    if change == "fewer":
        expected = expected[1:]
    elif change == "other type":
        expected[0] = HeritageShape(
            "S2", "protection", expected[0].geometry, "시험용 탑", "보물", "tomb", None
        )

    with pytest.raises(OutputCheckError, match=r"context\.gpkg"):
        context.verify_context(path, city, name, expected)


def test_an_unreadable_file_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "context.gpkg"
    path.write_bytes(b"not a geopackage")

    with pytest.raises(OutputCheckError, match=r"context\.gpkg"):
        context.verify_context(path, CITY, "시험용 경주시", shapes())
