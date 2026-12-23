"""지정·보호구역 레이어 확인: 유산 코드 수, 조각, 면적(시험용 인공 도형)."""

import json
from typing import Any

import pytest
from shapely.geometry import MultiPolygon, box

from chigis.mapdata import checks, layers
from chigis.mapdata.models import HeritageShape
from chigis.risk.errors import OutputCheckError

E0 = 1_155_000
N0 = 1_760_000


def shapes() -> list[HeritageShape]:
    two_parts = MultiPolygon([box(E0, N0, E0 + 80, N0 + 80), box(E0 + 200, N0, E0 + 230, N0 + 30)])
    return [
        HeritageShape("S1", "designated", two_parts, "시험용 고분", "사적", "tomb", None),
        HeritageShape(
            "S2",
            "protection",
            box(E0, N0 + 500, E0 + 100, N0 + 600),
            "시험용 탑",
            "보물",
            None,
            None,
        ),
        HeritageShape(
            "S3",
            "designated",
            box(E0 + 900, N0, E0 + 900.5, N0 + 0.5),
            "시험용 비석",
            "보물",
            None,
            None,
        ),
    ]


def built() -> tuple[bytes, bytes]:
    return layers.heritage_geojson(shapes()), layers.heritage_points_geojson(shapes())


def edit(data: bytes, change: Any) -> bytes:
    payload = json.loads(data)
    change(payload["features"])
    return json.dumps(payload).encode("utf-8")


def test_the_built_layers_pass() -> None:
    checks.check_heritage_layers(*built(), shapes())


def test_a_missing_heritage_code_is_noticed() -> None:
    heritage, points = built()

    with pytest.raises(OutputCheckError, match="유산"):
        checks.check_heritage_layers(edit(heritage, lambda f: f.pop(1)), points, shapes())
    with pytest.raises(OutputCheckError, match="점 레이어"):
        checks.check_heritage_layers(heritage, edit(points, lambda f: f.pop(1)), shapes())


def test_a_lost_part_is_noticed() -> None:
    heritage, points = built()

    def drop_small_part(features: list[dict[str, Any]]) -> None:
        features[0]["geometry"]["coordinates"] = features[0]["geometry"]["coordinates"][:1]

    with pytest.raises(OutputCheckError, match=r"S1.*조각"):
        checks.check_heritage_layers(edit(heritage, drop_small_part), points, shapes())


def test_a_changed_area_is_noticed() -> None:
    heritage, points = built()

    def shrink(features: list[dict[str, Any]]) -> None:
        ring = features[1]["geometry"]["coordinates"][0]
        lon = sum(x for x, _ in ring[:-1]) / (len(ring) - 1)
        lat = sum(y for _, y in ring[:-1]) / (len(ring) - 1)
        features[1]["geometry"]["coordinates"][0] = [
            [round(lon + (x - lon) * 0.7, 6), round(lat + (y - lat) * 0.7, 6)] for x, y in ring
        ]

    with pytest.raises(OutputCheckError, match=r"S2.*면적"):
        checks.check_heritage_layers(edit(heritage, shrink), points, shapes())
