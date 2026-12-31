"""품질 검사. 검사마다 pass/warn/fail과 근거를 남기며, 임의의 종합 점수는 만들지 않는다.

각 함수는 순수 함수다. 수집 코드(`chigis.ingest`)가 읽은 표를 넘기면 검사 결과를 돌려준다.
하나라도 `fail`이면 수집 명령은 실패 코드로 끝나고 새 결과를 저장하지 않는다.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final, Literal

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from shapely.validation import explain_validity

from chigis import region
from chigis.geo.crs import analysis_to_lonlat_array
from chigis.geo.errors import CoordinateError

CheckStatus = Literal["pass", "warn", "fail"]

EXPECTED_CRS: Final = "EPSG:5179"
AREA_TOLERANCE: Final = 0.10
COUNT_DROP_TOLERANCE: Final = 0.10
MAX_ITEMS: Final = 50

HERITAGE_CODE_RE: Final = re.compile(r"[0-9]{17}")

BOUNDARY_REQUIRED_COLUMNS: Final = (
    "heritage_code",
    "designation_code",
    "designation_name",
    "name",
    "area_attr_m2",
    "zone_kind",
    "source_layer",
    "geometry",
)
# 시대·세부 분류처럼 실제 자료에서 비어 있는 경우가 있는 필드는 필수에서 뺀다.
ATTRIBUTE_REQUIRED_FIELDS: Final = (
    "name",
    "designation_name",
    "category_major",
    "category_mid",
    "address",
    "designated_on",
)


class QualityCheck(BaseModel):
    """검사 하나의 결과."""

    model_config = ConfigDict(extra="forbid")

    check_id: str = Field(description="검사 식별자(예: crs)")
    status: CheckStatus = Field(description="pass, warn, fail")
    value: JsonValue = Field(description="측정한 값")
    expected: JsonValue = Field(description="기대하는 값 또는 기준")
    message: str = Field(description="한국어 설명")
    items: list[str] = Field(
        default_factory=list,
        description="문제가 된 항목 목록. 길면 앞부분만 담고 마지막에 건수를 적는다",
    )


def _result(
    check_id: str,
    status: CheckStatus,
    value: JsonValue,
    expected: JsonValue,
    message: str,
    items: Sequence[str] = (),
) -> QualityCheck:
    return QualityCheck(
        check_id=check_id,
        status=status,
        value=value,
        expected=expected,
        message=message,
        items=_limited(items),
    )


def _limited(items: Sequence[str]) -> list[str]:
    if len(items) <= MAX_ITEMS:
        return list(items)
    return [*items[:MAX_ITEMS], f"… 외 {len(items) - MAX_ITEMS}건"]


# 다른 모듈(`quality_osm`, `quality_raster`)의 검사도 같은 형식(항목 자르기 포함)으로 만든다.
make_check = _result


def summarize(checks: Iterable[QualityCheck]) -> dict[str, int]:
    """상태별 검사 수. 점수가 아니라 건수다."""
    counts = Counter(check.status for check in checks)
    return {"pass": counts["pass"], "warn": counts["warn"], "fail": counts["fail"]}


def has_failure(checks: Iterable[QualityCheck]) -> bool:
    return any(check.status == "fail" for check in checks)


def skipped(check_id: str, reason: str) -> QualityCheck:
    """앞선 검사가 실패해 계산할 수 없는 검사. 통과로 표시하지 않는다."""
    return _result(check_id, "warn", None, None, f"검사하지 못했습니다: {reason}")


def check_not_empty(count: int) -> QualityCheck:
    if count > 0:
        return _result("not_empty", "pass", count, "1건 이상", f"{count}건이 있습니다.")
    return _result(
        "not_empty",
        "fail",
        count,
        "1건 이상",
        "레코드가 0건입니다. 요청한 지역 코드가 틀렸거나 서버가 빈 자료를 돌려줬을 수 있습니다.",
    )


def _blank_mask(series: Any) -> Any:
    blank = series.astype("string").str.strip().eq("").fillna(False)
    return series.isna() | blank


def check_required_fields(
    frame: pd.DataFrame, required: Sequence[str], *, geometry: str | None = None
) -> QualityCheck:
    missing = [column for column in required if column not in frame.columns]
    empty_counts: dict[str, int] = {}
    for column in required:
        if column in missing:
            continue
        series: Any = frame[column]
        mask = (series.isna() | series.is_empty) if column == geometry else _blank_mask(series)
        count = int(mask.sum())
        if count:
            empty_counts[column] = count
    value: JsonValue = {"missing_columns": list(missing), "empty_values": dict(empty_counts)}
    expected = "필수 열이 모두 있고 빈 값이 없음"
    if missing:
        return _result(
            "required_fields",
            "fail",
            value,
            expected,
            f"필수 열이 없습니다: {', '.join(missing)}",
            missing,
        )
    if empty_counts:
        details = [f"{column}: {count}건" for column, count in empty_counts.items()]
        return _result(
            "required_fields",
            "warn",
            value,
            expected,
            f"빈 값이 있습니다({sum(empty_counts.values())}건).",
            details,
        )
    return _result(
        "required_fields", "pass", value, expected, "필수 열이 모두 있고 비어 있지 않습니다."
    )


def check_unique_code(frame: pd.DataFrame, *, code: str, group: str | None) -> QualityCheck:
    columns = [column for column in (group, code) if column is not None]
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        return skipped("unique_code", f"열이 없습니다({', '.join(missing)})")
    counts = Counter(tuple(row) for row in frame[columns].itertuples(index=False, name=None))
    duplicated = {key: n for key, n in counts.items() if n > 1}
    where = f"{group} 안에서 " if group else ""
    if not duplicated:
        return _result("unique_code", "pass", 0, 0, f"{where}유산 코드가 중복되지 않습니다.")
    items = [f"{':'.join(str(part) for part in key)} ×{n}" for key, n in sorted(duplicated.items())]
    return _result(
        "unique_code",
        "warn",
        len(duplicated),
        0,
        f"{where}중복된 유산 코드가 {len(duplicated)}개 있습니다. 자동으로 합치지 않았습니다.",
        items,
    )


def check_code_format(codes: Iterable[object]) -> QualityCheck:
    bad = [
        str(code)
        for code in codes
        if not (isinstance(code, str) and HERITAGE_CODE_RE.fullmatch(code))
    ]
    expected = "모두 17자리 숫자"
    if not bad:
        return _result("code_format", "pass", 0, expected, "유산 코드가 모두 17자리 숫자입니다.")
    return _result(
        "code_format",
        "fail",
        len(bad),
        expected,
        f"17자리 숫자가 아닌 유산 코드가 {len(bad)}건 있습니다.",
        bad,
    )


def check_crs(layer_crs: Mapping[str, str | None]) -> QualityCheck:
    """파일이 스스로 밝힌 좌표계만 믿는다. 정보가 없으면 추측하지 않고 실패로 처리한다."""
    value: JsonValue = dict(layer_crs)
    if not layer_crs:
        return _result("crs", "fail", value, EXPECTED_CRS, "좌표계 정보를 읽을 수 없습니다.")
    missing = [layer for layer, crs in layer_crs.items() if crs is None]
    wrong = [
        f"{layer}: {crs}"
        for layer, crs in layer_crs.items()
        if crs is not None and crs != EXPECTED_CRS
    ]
    if missing:
        return _result(
            "crs",
            "fail",
            value,
            EXPECTED_CRS,
            "좌표계 정보가 없는 레이어가 있습니다. 좌표계를 추측하지 않으므로 실패로 처리합니다.",
            missing,
        )
    if wrong:
        return _result(
            "crs", "fail", value, EXPECTED_CRS, f"{EXPECTED_CRS}가 아닌 레이어가 있습니다.", wrong
        )
    return _result(
        "crs", "pass", value, EXPECTED_CRS, f"모든 레이어의 좌표계가 {EXPECTED_CRS}입니다."
    )


def _label(frame: gpd.GeoDataFrame, index: int) -> str:
    code = frame["heritage_code"].iloc[index] if "heritage_code" in frame.columns else "?"
    layer = frame["source_layer"].iloc[index] if "source_layer" in frame.columns else "?"
    return f"{code} ({layer})"


def check_geometry_valid(frame: gpd.GeoDataFrame) -> QualityCheck:
    """잘못된 기하를 찾기만 하고 고치지 않는다."""
    geometries = frame["geometry"]
    present = ~geometries.isna()
    valid = np.asarray(shapely.is_valid(geometries.to_numpy()), dtype=bool)
    bad_positions = np.flatnonzero(present.to_numpy() & ~valid)
    if bad_positions.size == 0:
        return _result("geometry_valid", "pass", 0, 0, "잘못된 기하가 없습니다.")
    items = [
        f"{_label(frame, int(position))}: {explain_validity(geometries.iloc[int(position)])}"
        for position in bad_positions
    ]
    return _result(
        "geometry_valid",
        "warn",
        int(bad_positions.size),
        0,
        f"잘못된 기하가 {bad_positions.size}건 있습니다. 자동으로 고치지 않았습니다.",
        items,
    )


def _outside_city(frame: gpd.GeoDataFrame) -> Any:
    """항목별로 경위도 범위 밖에 걸치는지. 좌표 변환은 `chigis.geo.crs`만 쓴다(ADR-0002).

    기하의 EPSG:5179 외곽 상자 네 모서리를 경위도로 바꿔 범위를 본다. 도시 규모에서는 정점별
    변환과 차이가 미미하고, 이 검사는 다른 지역 자료가 섞였는지 가려내는 거친 확인이다.
    기하가 비어 있는 항목은 `required_fields`가 알리므로 여기서는 범위 밖으로 세지 않는다.
    """
    bounds = region.current().checks.bounds
    boxes = frame.geometry.bounds
    minx, miny, maxx, maxy = (boxes[name].to_numpy(dtype=float) for name in boxes.columns)
    finite = np.isfinite(minx) & np.isfinite(miny) & np.isfinite(maxx) & np.isfinite(maxy)
    outside = np.zeros(len(frame), dtype=bool)
    for index in np.flatnonzero(finite):
        east = np.array([minx[index], maxx[index], minx[index], maxx[index]])
        north = np.array([miny[index], miny[index], maxy[index], maxy[index]])
        try:
            lon, lat = analysis_to_lonlat_array(east, north)
        except CoordinateError:  # geo.crs가 허용하는 도시 주변 범위조차 벗어났다
            outside[index] = True
            continue
        outside[index] = bool(
            lon.min() < bounds.lon[0]
            or lon.max() > bounds.lon[1]
            or lat.min() < bounds.lat[0]
            or lat.max() > bounds.lat[1]
        )
    return outside


def check_bounds(frame: gpd.GeoDataFrame) -> QualityCheck:
    """EPSG:5179 기하가 도시 범위 밖에 걸친 항목을 찾는다."""
    profile = region.current()
    lon, lat, city = profile.checks.bounds.lon, profile.checks.bounds.lat, profile.names.ko
    expected = f"경도 {lon[0]}–{lon[1]}, 위도 {lat[0]}–{lat[1]}"
    if frame.crs is None:
        return skipped("bounds", "좌표계를 알 수 없습니다")
    positions = np.flatnonzero(_outside_city(frame))
    if positions.size == 0:
        return _result("bounds", "pass", 0, expected, f"모든 항목이 {city} 범위 안에 있습니다.")
    return _result(
        "bounds",
        "warn",
        int(positions.size),
        expected,
        f"{city} 범위를 벗어난 항목이 {positions.size}건 있습니다.",
        [_label(frame, int(position)) for position in positions],
    )


def check_area_consistency(frame: gpd.GeoDataFrame) -> QualityCheck:
    """면적 속성과 EPSG:5179에서 계산한 면적을 비교한다. 속성 값을 기준으로 상대 차이를 본다."""
    expected = f"차이 {AREA_TOLERANCE:.0%} 이하"
    if frame.crs is None:
        return skipped("area_consistency", "좌표계를 알 수 없습니다")
    if "area_attr_m2" not in frame.columns:
        return skipped("area_consistency", "면적 속성 열이 없습니다")
    attribute = frame["area_attr_m2"].to_numpy(dtype=float, na_value=np.nan)
    computed = np.asarray(frame.geometry.area, dtype=float)
    comparable = ~(np.isnan(attribute) | np.isnan(computed))
    positive = comparable & (attribute > 0)
    # 속성이 0이면 비교 기준이 없으므로, 계산한 면적이 있으면 불일치로 센다.
    zero_attribute = comparable & (attribute == 0) & (computed > 0)
    relative = np.zeros_like(attribute)
    np.divide(np.abs(computed - attribute), attribute, out=relative, where=positive)
    mismatch = zero_attribute | (positive & (relative > AREA_TOLERANCE))
    positions = np.flatnonzero(mismatch)
    if positions.size == 0:
        return _result("area_consistency", "pass", 0, expected, "면적 속성이 계산값과 일치합니다.")
    zero_count = int(zero_attribute.sum())
    by_zone = ""
    if "zone_kind" in frame.columns:
        zones = Counter(str(frame["zone_kind"].iloc[int(p)]) for p in positions)
        by_zone = (
            " (" + ", ".join(f"{zone} {count}건" for zone, count in sorted(zones.items())) + ")"
        )
    items = [
        f"{_label(frame, int(p))}: 속성 {attribute[p]:.0f}㎡ / 계산 {computed[p]:.1f}㎡"
        for p in positions
    ]
    return _result(
        "area_consistency",
        "warn",
        int(positions.size),
        expected,
        f"면적 속성이 계산값과 {AREA_TOLERANCE:.0%} 넘게 다른 항목이 {positions.size}건"
        f"{by_zone} 있습니다. 그중 속성 면적이 0인 항목이 {zero_count}건입니다.",
        items,
    )


def check_count_change(
    current: Mapping[str, int], previous: Mapping[str, int] | None
) -> QualityCheck:
    expected = f"이전 수집보다 {COUNT_DROP_TOLERANCE:.0%} 넘게 줄지 않음"
    if previous is None:
        return _result(
            "count_change",
            "pass",
            {"current": dict(current)},
            expected,
            "이전 수집 기록이 없어 비교하지 않았습니다.",
        )
    value: JsonValue = {"current": dict(current), "previous": dict(previous)}
    dropped = [
        f"{key}: {before}건 → {current.get(key, 0)}건"
        for key, before in sorted(previous.items())
        if before > 0 and current.get(key, 0) < before * (1 - COUNT_DROP_TOLERANCE)
    ]
    if not dropped:
        return _result(
            "count_change", "pass", value, expected, "이전 수집보다 크게 줄지 않았습니다."
        )
    return _result(
        "count_change",
        "warn",
        value,
        expected,
        f"이전 수집보다 {COUNT_DROP_TOLERANCE:.0%} 넘게 줄어든 항목이 있습니다.",
        dropped,
    )


def check_attribute_join(
    boundary_codes: Sequence[str], attribute_codes: Iterable[str]
) -> QualityCheck:
    """경계의 유산 코드 가운데 속성이 연결된 비율."""
    codes = set(boundary_codes)
    if not codes:
        return skipped("attribute_join", "경계의 유산 코드가 없습니다")
    linked = codes & set(attribute_codes)
    percent = round(100 * len(linked) / len(codes), 1)
    message = f"경계 코드 {len(codes)}개 중 {len(linked)}개({percent}%)에 속성이 연결되었습니다."
    if len(linked) == len(codes):
        return _result("attribute_join", "pass", percent, 100.0, message)
    return _result("attribute_join", "warn", percent, 100.0, message, sorted(codes - linked))


def run_boundary_checks(
    frame: gpd.GeoDataFrame,
    layer_crs: Mapping[str, str | None],
    previous_counts: Mapping[str, int] | None,
) -> list[QualityCheck]:
    """경계 자료의 검사를 표의 순서대로 실행한다. `frame`은 정규화된 열 이름을 가진 표다."""
    counts: dict[str, int] = (
        {str(zone): int(n) for zone, n in frame["zone_kind"].value_counts().items()}
        if "zone_kind" in frame.columns
        else {}
    )
    crs = check_crs(layer_crs)
    spatial_ok = crs.status == "pass"
    codes = frame["heritage_code"] if "heritage_code" in frame.columns else []
    no_geometry = "geometry" not in frame.columns
    return [
        check_not_empty(len(frame)),
        check_required_fields(frame, BOUNDARY_REQUIRED_COLUMNS, geometry="geometry"),
        check_unique_code(frame, code="heritage_code", group="zone_kind"),
        check_code_format(codes),
        crs,
        skipped("geometry_valid", "기하 열이 없습니다")
        if no_geometry
        else check_geometry_valid(frame),
        check_bounds(frame)
        if spatial_ok and not no_geometry
        else skipped("bounds", "좌표계 검사가 통과하지 않았습니다"),
        check_area_consistency(frame)
        if spatial_ok and not no_geometry
        else skipped("area_consistency", "좌표계 검사가 통과하지 않았습니다"),
        check_count_change(counts, previous_counts),
    ]


def run_attribute_checks(
    records: Mapping[str, Mapping[str, object]],
    *,
    boundary_codes: Sequence[str],
    list_codes: Sequence[str],
    previous_counts: Mapping[str, int] | None,
) -> list[QualityCheck]:
    """속성 자료의 검사. `list_codes`는 목록 API에서 받은 도시 항목의 유산 코드(중복 포함)다."""
    frame = pd.DataFrame.from_dict(dict(records), orient="index")
    list_frame = pd.DataFrame({"heritage_code": list(list_codes)})
    return [
        check_not_empty(len(records)),
        check_required_fields(frame, ATTRIBUTE_REQUIRED_FIELDS)
        if len(records)
        else skipped("required_fields", "레코드가 없습니다"),
        check_unique_code(list_frame, code="heritage_code", group=None)
        if len(list_codes)
        else skipped("unique_code", "목록 항목이 없습니다"),
        check_code_format(records.keys()),
        check_count_change({"records": len(records)}, previous_counts),
        check_attribute_join(boundary_codes, records.keys()),
    ]
