"""OSM 행정경계·하천(`osm_gyeongju`)의 품질 검사. 순수 함수이며 좌표는 EPSG:5179(미터)다.

경계와 하천의 조건은 `fail`, 국가유산 경계와의 겹침은 `warn`이다. 겹침 검사에 쓸 자료가 없으면
통과가 아니라 "검사하지 못했습니다"(warn)로 남긴다.
"""

from collections.abc import Mapping
from typing import Any

import geopandas as gpd
import shapely

from chigis import region
from chigis.catalog.quality import QualityCheck, check_count_change, make_check, skipped


def area_km2(boundary: gpd.GeoDataFrame) -> float:
    return float(boundary.geometry.area.sum()) / 1_000_000.0


def length_inside_km(boundary: gpd.GeoDataFrame, waterways: gpd.GeoDataFrame) -> float:
    """경계 안에 있는 하천 선의 총길이(km)."""
    area: Any = boundary.geometry.iloc[0]
    clipped = shapely.intersection(waterways.geometry.to_numpy(), area)
    return float(shapely.length(clipped).sum()) / 1_000.0


def _check_geometry(boundary: gpd.GeoDataFrame) -> QualityCheck:
    expected = "유효한 (Multi)Polygon 1건"
    valid = (
        len(boundary) == 1
        and boundary.geometry.geom_type.iloc[0] in ("Polygon", "MultiPolygon")
        and bool(boundary.geometry.is_valid.iloc[0])
        and not bool(boundary.geometry.is_empty.iloc[0])
    )
    if valid:
        return make_check(
            "boundary_geometry", "pass", len(boundary), expected, "경계가 유효합니다."
        )
    return make_check(
        "boundary_geometry",
        "fail",
        len(boundary),
        expected,
        "경계가 유효한 다각형 1건이 아닙니다.",
    )


def _check_area(boundary: gpd.GeoDataFrame) -> QualityCheck:
    value = round(area_km2(boundary), 2)
    profile = region.current()
    low, high = profile.checks.area_km2
    sea = "(바다 포함)" if profile.osm.boundary_includes_sea else ""
    expected = f"{low:,.0f}–{high:,.0f}㎢{sea}"
    if low <= value <= high:
        return make_check(
            "boundary_area", "pass", value, expected, f"경계 면적은 {value:,.2f}㎢입니다."
        )
    return make_check(
        "boundary_area",
        "fail",
        value,
        expected,
        f"경계 면적 {value:,.2f}㎢가 기준 범위를 벗어났습니다. "
        "경계가 잘렸거나 다른 지역 자료일 수 있습니다.",
    )


def _check_heritage(boundary: gpd.GeoDataFrame, heritage: gpd.GeoDataFrame | None) -> QualityCheck:
    check_id = "heritage_inside_boundary"
    expected = "모든 지정·보호구역이 경계와 겹침"
    if heritage is None:
        return skipped(check_id, "국가유산 경계 자료(khs_designated_boundary)가 없습니다")
    present = heritage[~(heritage.geometry.isna() | heritage.geometry.is_empty)]
    # 판정에만 쓰는 복사본을 고친다. 자료는 바꾸지 않는다.
    shapes = shapely.make_valid(present.geometry.to_numpy())
    overlaps = shapely.intersects(shapes, boundary.geometry.iloc[0])
    outside = present[~overlaps]
    if len(outside) == 0:
        return make_check(
            check_id,
            "pass",
            0,
            expected,
            f"지정·보호구역 {len(present)}건이 모두 경계와 겹칩니다.",
        )
    items = [
        f"{code} ({name})"
        for code, name in zip(outside["heritage_code"], outside["name"], strict=True)
    ]
    return make_check(
        check_id,
        "warn",
        len(outside),
        expected,
        f"경계와 겹치지 않는 지정·보호구역이 {len(outside)}건 있습니다.",
        items,
    )


def _check_waterway_count(waterways: gpd.GeoDataFrame) -> QualityCheck:
    count = len(waterways)
    minimum = region.current().checks.min_waterways
    expected = f"{minimum:,}건 이상"
    if count >= minimum:
        return make_check("waterway_count", "pass", count, expected, f"하천 선 {count:,}건입니다.")
    return make_check(
        "waterway_count",
        "fail",
        count,
        expected,
        f"하천 선이 {count:,}건뿐입니다. 자료가 일부만 왔을 수 있습니다.",
    )


def _check_names(waterways: gpd.GeoDataFrame) -> QualityCheck:
    required = region.current().checks.waterway_names
    if not required:
        return skipped("waterway_names", "꼭 있어야 하는 하천 이름이 정해져 있지 않습니다")
    names = set(waterways["name"].dropna())
    expected = "·".join(required)
    missing = [name for name in required if name not in names]
    if not missing:
        return make_check(
            "waterway_names",
            "pass",
            [*required],
            expected,
            f"{region.with_josa(expected, '이/가')} 있습니다.",
        )
    return make_check(
        "waterway_names",
        "fail",
        sorted(names & set(required)),
        expected,
        f"주요 하천이 없습니다: {', '.join(missing)}",
        missing,
    )


def _check_length(boundary: gpd.GeoDataFrame, waterways: gpd.GeoDataFrame) -> QualityCheck:
    value = round(length_inside_km(boundary, waterways), 1)
    return make_check(
        "waterway_length_inside",
        "pass",
        value,
        "기록용(기준 없음)",
        f"경계 안 하천의 총길이는 {value:,.1f}km입니다.",
    )


def run_osm_checks(
    boundary: gpd.GeoDataFrame,
    waterways: gpd.GeoDataFrame,
    heritage: gpd.GeoDataFrame | None,
    previous_counts: Mapping[str, int] | None,
) -> list[QualityCheck]:
    """검사를 표의 순서대로 실행한다. 경계가 유효하지 않으면 경계에 기대는 검사는 건너뛴다."""
    geometry = _check_geometry(boundary)
    usable = geometry.status == "pass"
    reason = "경계 도형 검사가 통과하지 않았습니다"
    previous = (
        None
        if previous_counts is None
        else {key: value for key, value in previous_counts.items() if key == "waterways"}
    )
    return [
        geometry,
        _check_area(boundary) if usable else skipped("boundary_area", reason),
        _check_heritage(boundary, heritage)
        if usable
        else skipped("heritage_inside_boundary", reason),
        _check_waterway_count(waterways),
        _check_names(waterways),
        _check_length(boundary, waterways) if usable else skipped("waterway_length_inside", reason),
        check_count_change({"waterways": len(waterways)}, previous),
    ]
