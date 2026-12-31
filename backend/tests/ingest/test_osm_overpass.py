"""Overpass 질의와 응답 읽기. 응답은 신뢰하지 않는다."""

from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import shapely
from shapely.geometry import MultiPolygon

from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.osm_overpass import (
    OVERPASS_ENDPOINT,
    boundary_query,
    parse_boundary,
    parse_waterways,
    query_url,
    waterways_query,
)
from tests.data_support import FIXED_NOW
from tests.ingest import osm_support as support
from tests.ingest.osm_support import (
    boundary_members,
    boundary_response,
    overpass_json,
    rectangle_ways,
    relation_element,
    waterways_response,
    way_element,
)


def boundary(data: bytes) -> Any:
    return parse_boundary(data, support.BOUNDARY_QUERY, FIXED_NOW)


def waterways(data: bytes) -> Any:
    return parse_waterways(data, support.WATERWAYS_QUERY, FIXED_NOW)


def test_queries_and_endpoint_are_the_agreed_ones() -> None:
    assert boundary_query() == support.BOUNDARY_QUERY
    assert waterways_query() == support.WATERWAYS_QUERY
    assert OVERPASS_ENDPOINT == "https://overpass-api.de/api/interpreter"


@pytest.mark.parametrize("query", [support.BOUNDARY_QUERY, support.WATERWAYS_QUERY])
def test_query_url_percent_encodes_the_whole_query(query: str) -> None:
    url = query_url(query)

    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == OVERPASS_ENDPOINT
    assert parse_qs(parts.query) == {"data": [query]}
    for character in ' ";|^$':
        assert character not in parts.query


def test_boundary_becomes_one_counter_clockwise_multipolygon() -> None:
    result = boundary(boundary_response())

    assert result.osm_id == support.RELATION_ID
    assert result.name == "시험용 시"
    assert isinstance(result.geometry, MultiPolygon)
    assert result.geometry.is_valid
    (part,) = result.geometry.geoms
    assert shapely.is_ccw(part.exterior)
    assert result.geometry.bounds == (support.WEST, support.SOUTH, support.EAST, support.NORTH)
    assert result.stamp.query == support.BOUNDARY_QUERY
    assert result.stamp.osm_base_timestamp == support.BOUNDARY_TIME
    assert result.stamp.retrieved_at == FIXED_NOW


def test_boundary_coordinates_are_rounded_to_six_decimals() -> None:
    ways = rectangle_ways(west=129.0200000004, north=35.99999996)

    result = boundary(boundary_response(boundary_members(ways)))

    assert result.geometry.bounds == (129.02, support.SOUTH, support.EAST, 36.0)


def test_disjoint_rings_become_separate_parts() -> None:
    island = rectangle_ways(west=129.50, south=35.70, east=129.52, north=35.72)
    members = boundary_members([*rectangle_ways(), *island])

    result = boundary(boundary_response(members))

    assert len(result.geometry.geoms) == 2


@pytest.mark.parametrize("missing", [0, 1, 2, 3])
def test_a_boundary_that_does_not_close_is_rejected(missing: int) -> None:
    ways = rectangle_ways()
    del ways[missing]

    with pytest.raises(InvalidDownloadError, match="닫힌 다각형을 만들 수 없습니다"):
        boundary(boundary_response(boundary_members(ways)))


def test_a_line_that_is_not_part_of_any_ring_is_rejected() -> None:
    spur = [(support.WEST, support.SOUTH), (129.0, 35.6)]

    with pytest.raises(InvalidDownloadError, match="닫힌 다각형"):
        boundary(boundary_response(boundary_members([*rectangle_ways(), spur])))


@pytest.mark.parametrize("role", ["inner", ""])
def test_only_outer_ways_are_accepted(role: str) -> None:
    members = boundary_members()
    members.append(support.way_member(999, [(129.1, 35.7), (129.2, 35.8)], role=role))

    with pytest.raises(InvalidDownloadError, match="outer만 지원"):
        boundary(boundary_response(members))


def test_a_relation_without_outer_ways_is_rejected() -> None:
    members: list[dict[str, Any]] = [{"type": "node", "ref": 1, "role": "label"}]

    with pytest.raises(InvalidDownloadError, match="outer 선이 없습니다"):
        boundary(boundary_response(members))


@pytest.mark.parametrize(
    "point",
    [None, {"lat": 35.7}, {"lat": "35.7", "lon": 129.1}, {"lat": True, "lon": 129.1}],
)
def test_missing_or_non_numeric_boundary_points_are_rejected(point: object) -> None:
    members = boundary_members()
    members[1]["geometry"].append(point)

    with pytest.raises(InvalidDownloadError, match="비어 있거나 숫자가 아닌"):
        boundary(boundary_response(members))


def test_points_outside_the_gyeongju_area_are_rejected() -> None:
    ways = rectangle_ways()
    ways[0] = [(127.0, 37.5), (129.42, 35.65)]

    with pytest.raises(InvalidDownloadError, match="범위를 벗어난 좌표"):
        boundary(boundary_response(boundary_members(ways)))


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"<html>busy</html>", "올바른 JSON이 아닙니다"),
        (b"[]", "최상위가 JSON 객체가 아닙니다"),
        (overpass_json([], timestamp=None), "자료 시점"),
        (overpass_json([], timestamp="2026-13-45T99:00:00Z"), "자료 시점"),
        (overpass_json([]), "relation 1건이 있어야"),
        (b'{"osm3s": {"timestamp_osm_base": "2026-12-18T14:36:33Z"}}', "elements"),
        (
            overpass_json([relation_element(relation_id=1)]),
            "relation 번호가 요청",
        ),
    ],
)
def test_unusable_boundary_responses_are_rejected(data: bytes, message: str) -> None:
    with pytest.raises(InvalidDownloadError, match=message):
        boundary(data)


def test_a_boundary_that_is_not_a_city_is_rejected() -> None:
    element = relation_element()
    element["tags"]["admin_level"] = "4"

    with pytest.raises(InvalidDownloadError, match="admin_level 6"):
        boundary(overpass_json([element]))


@pytest.mark.parametrize("parse", [boundary, waterways])
def test_a_remark_means_the_server_did_not_finish(parse: Any) -> None:
    data = overpass_json([], remark='runtime error: Query timed out in "query" ' + "x" * 500)

    with pytest.raises(InvalidDownloadError) as caught:
        parse(data)

    message = str(caught.value)
    assert "Query timed out" in message
    assert "…" in message
    assert len(message) < 400


def test_waterways_are_sorted_by_id_and_keep_kind_and_name() -> None:
    line = [(129.1, 35.7), (129.11, 35.71)]
    data = waterways_response(
        [
            way_element(30, line, kind="canal"),
            way_element(10, line, kind="river", name="형산강"),
            way_element(20, line, kind="stream", name=""),
        ]
    )

    result = waterways(data)

    assert [item.osm_id for item in result.items] == [10, 20, 30]
    assert [item.kind for item in result.items] == ["river", "stream", "canal"]
    assert [item.name for item in result.items] == ["형산강", None, None]
    assert result.dropped_degenerate == 0
    assert result.stamp.osm_base_timestamp == support.WATERWAYS_TIME


def test_lines_that_collapse_to_one_point_are_dropped_and_counted() -> None:
    data = waterways_response(
        [
            way_element(1, [(129.1, 35.7), (129.1000001, 35.7000001)]),
            way_element(2, [(129.1, 35.7), (129.11, 35.71), (129.11, 35.71)]),
        ]
    )

    result = waterways(data)

    assert [item.osm_id for item in result.items] == [2]
    assert list(result.items[0].geometry.coords) == [(129.1, 35.7), (129.11, 35.71)]
    assert result.dropped_degenerate == 1


@pytest.mark.parametrize(
    ("element", "message"),
    [
        (way_element(1, [(129.1, 35.7), (129.2, 35.8)], kind="ditch"), "질의 조건과 다릅니다"),
        ({"type": "node", "id": 1}, "way가 아니거나"),
        ({"type": "way", "id": True, "tags": {"waterway": "river"}}, "way가 아니거나"),
        ({"type": "way", "id": 1, "tags": {"waterway": "river"}}, "좌표가 없습니다"),
    ],
)
def test_unexpected_waterway_elements_are_rejected(element: dict[str, Any], message: str) -> None:
    with pytest.raises(InvalidDownloadError, match=message):
        waterways(waterways_response([element]))


def test_duplicate_waterway_ids_are_rejected() -> None:
    line = [(129.1, 35.7), (129.2, 35.8)]
    data = waterways_response([way_element(5, line), way_element(5, line)])

    with pytest.raises(InvalidDownloadError, match="두 번"):
        waterways(data)
