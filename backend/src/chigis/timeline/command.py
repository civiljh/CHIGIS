"""`python -m chigis.timeline`의 실행(ADR-0020).

`data/build`의 분석과 같은 자료·같은 계산식으로, 그해까지 지정된 유산만 남긴 연도별 지수를 만들고
시가지 자료(`dlr_wsf_evolution`)를 격자마다 세어 `data/timeline/`에 쓴다. 분석 결과는 읽기만 하며
분석 ID를 바꾸지 않는다.

만들기 전에 셋을 확인하고 하나라도 다르면 멈춘다.
1. 2026년의 점수가 `risk.parquet`의 `risk_score`와 모든 칸에서 같다.
2. 1975·1985·1995·2005년의 시간 검증 값이 `validation.json`의 `by_year`와 같다.
3. 지금 자료와 코드로 계산한 분석 ID가 `data/build`의 것과 같다.
"""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pyarrow.parquet as pq
from numpy.typing import NDArray

from chigis.catalog.manifest import sha256_of
from chigis.catalog.store import catalog_path, load_catalog
from chigis.compare.command import check_inputs, prepare_context, read_build
from chigis.mapdata.build import HERITAGE_POINTS
from chigis.risk.heritage_types import TYPE_ORDER, HeritageType
from chigis.risk.inputs import SOURCE_IDS, load_inputs
from chigis.risk.levels import RISK, levels_of
from chigis.risk.outputs import json_bytes, write_files
from chigis.risk.params import MAX_JOBS, YEAR_CUTOFFS
from chigis.risk.sites import SiteSet
from chigis.risk.validation import designation_years, year_test
from chigis.timeline import settlement, tiles
from chigis.timeline.compute import (
    OFFICIAL_YEAR,
    SETTLED_YEARS,
    YEARS,
    added_summary,
    against_official,
    change_class_entries,
    changes_from,
    known_mask,
    known_summary,
    later_summary,
    level_entries,
    settled_summary,
    year_scores,
)
from chigis.timeline.errors import TimelineError
from chigis.timeline.result import (
    DIRNAME,
    DOCUMENT_NAME,
    TILE_LAYER,
    TILES_NAME,
    TimelineDocument,
    TimelineSite,
    TimelineSource,
    TimelineTiles,
    TimelineYear,
)

LIMITATIONS: Final = (
    "이 지수는 그해까지 지정된 유산만으로 지금의 계산식을 다시 돌린 것입니다. 그해에 실제로 쓰던 "
    "지도가 아니며, 땅이나 위험이 변했다는 뜻이 아닙니다.",
    "지정 연도는 유산이 발견되거나 알려진 해가 아니라 법으로 지정된 해입니다. 1962–1963년에는 "
    "문화재보호법에 따른 지정이 몰려 있습니다.",
    "지정이 해제된 유산은 자료에 없어 옛해의 계산에도 빠져 있습니다. 지형과 하천은 모든 해에 지금 "
    "자료를 씁니다.",
    "시가지는 위성영상으로 추정한 값이며 1985년부터 2015년까지만 있습니다. 옛 영상이 적은 때에는 "
    "품질이 낮을 수 있습니다. 표시가 없는 곳이 개발되지 않은 땅이라는 뜻은 아닙니다.",
)
RISK_TABLE: Final = "risk.parquet"

Float32Array = NDArray[np.float32]
Report = Callable[[str], None]


def read_sources(data_dir: Path, dataset_ids: Sequence[str]) -> list[TimelineSource]:
    """자료 목록의 이름과 출처 표기. 항목이 없으면 그 자료를 받지 않은 것으로 본다."""
    records = {record.dataset_id: record for record in load_catalog(catalog_path(data_dir))}
    missing = [dataset for dataset in dataset_ids if dataset not in records]
    if missing:
        raise TimelineError(
            f"자료 목록(datasets.json)에 {', '.join(missing)} 항목이 없습니다. "
            f"backend 폴더에서 `uv run chigis fetch --only {' '.join(missing)}`를 실행하세요."
        )
    return [
        TimelineSource(
            dataset_id=dataset,
            title=records[dataset].title,
            attribution=list(records[dataset].attribution or []),
        )
        for dataset in dataset_ids
    ]


def _built_file(build_dir: Path, manifest: Mapping[str, Any], name: str) -> Path:
    """`data/build`의 산출물. 분석 기록(manifest.json)의 해시와 다르면 멈춘다."""
    path = build_dir / name
    recorded = manifest.get("outputs", {}).get(name, {}).get("sha256")
    if not path.is_file() or sha256_of(path) != recorded:
        raise TimelineError(
            f"data/build의 {name}이 없거나 분석 기록과 다릅니다. "
            "backend 폴더에서 `uv run chigis build`를 다시 실행하세요."
        )
    return path


def read_official(
    build_dir: Path, manifest: Mapping[str, Any], cell_ids: Sequence[str]
) -> Float32Array:
    """지금의 종합 위험도. 격자 순서가 입력과 같아야 한다."""
    path = _built_file(build_dir, manifest, RISK_TABLE)
    table = pq.read_table(path, columns=["cell_id", "risk_score"])
    if table.column("cell_id").to_pylist() != list(cell_ids):
        raise TimelineError(f"{RISK_TABLE}의 격자 순서가 격자 표와 다릅니다.")
    return np.asarray(table.column("risk_score").to_numpy(), dtype=np.float32)


def read_points(build_dir: Path, manifest: Mapping[str, Any]) -> dict[str, tuple[float, float]]:
    """지도의 유산 점(`heritage_points.geojson`)의 코드별 (경도, 위도)."""
    path = _built_file(build_dir, manifest, HERITAGE_POINTS)
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    return {
        feature["properties"]["code"]: (
            feature["geometry"]["coordinates"][0],
            feature["geometry"]["coordinates"][1],
        )
        for feature in features
    }


def site_types(sites: SiteSet) -> list[HeritageType]:
    """유산마다의 유형. `SiteSet`은 유형 순서로 정렬되어 유형마다 연속한 구간이다."""
    return [
        kind for kind in TYPE_ORDER for _ in range(*sites.type_slices[kind].indices(len(sites)))
    ]


def site_entries(
    sites: SiteSet, years: NDArray[np.int64], points: Mapping[str, tuple[float, float]]
) -> list[TimelineSite]:
    """분석에 쓰는 유산(지정 해, 코드 순)."""
    missing = [record.code for record in sites.records if record.code not in points]
    if missing:
        raise TimelineError(f"지도의 유산 점에 없는 유산이 있습니다: {', '.join(missing[:5])}")
    order = sorted(range(len(sites)), key=lambda row: (int(years[row]), sites.records[row].code))
    types = site_types(sites)
    entries = []
    for row in order:
        record = sites.records[row]
        lon, lat = points[record.code]
        entries.append(
            TimelineSite(
                code=record.code,
                name=record.name or record.code,
                type=types[row].value,
                year=int(years[row]),
                lon=lon,
                lat=lat,
            )
        )
    return entries


def check_official(computed: Float32Array, official: Float32Array) -> None:
    """확인 ①: 지정 연도로 거른 2026년이 지금의 위험도와 같다."""
    if not np.array_equal(computed, official):
        raise TimelineError(
            f"{OFFICIAL_YEAR}년의 점수가 {RISK_TABLE}의 risk_score와 다른 격자가 "
            f"{int((computed != official).sum()):,}개 있습니다. 계산 방식이나 자료가 "
            "달라졌으므로 멈춥니다."
        )


def check_year_tests(tests: Mapping[int, Mapping[str, Any]], validation: Mapping[str, Any]) -> None:
    """확인 ②: 시간 검증의 값이 공개한 `validation.json`과 모든 자리에서 같다."""
    published = {entry.get("known_until"): entry for entry in validation.get("by_year", [])}
    for year in YEAR_CUTOFFS:
        found = json.loads(json.dumps(tests[year]))
        if found != published.get(year):
            raise TimelineError(
                f"{year}년의 시간 검증 값이 validation.json의 by_year와 다릅니다. 계산 방식이나 "
                "자료가 달라졌으므로 멈춥니다."
            )


def run_timeline(data_dir: Path, report: Report) -> tuple[TimelineDocument, bytes]:
    """결과 문서와 타일 파일의 내용을 만든다. 아무 파일도 쓰지 않는다."""
    build_dir, raw = data_dir / "build", data_dir / "raw"
    # 시가지 자료가 없으면 오래 걸리는 계산을 하기 전에 멈춘다.
    source = settlement.find_source(data_dir)
    sources = read_sources(data_dir, (*SOURCE_IDS, settlement.SETTLEMENT_DATASET))

    manifest, model, validation = read_build(build_dir)
    inputs = load_inputs(raw, build_dir)
    analysis_id = check_inputs(inputs, manifest, model)
    official = read_official(build_dir, manifest, inputs.cell_ids)
    points = read_points(build_dir, manifest)

    extent = settlement.extent_of(inputs.easting, inputs.northing)
    built = settlement.read_years(source.path, extent)
    settled = settlement.built_pixels(built, extent, inputs.easting, inputs.northing, SETTLED_YEARS)
    del built
    report(f"시가지 자료를 격자 {len(inputs.cell_ids):,}개에 셌습니다.")

    context = prepare_context(inputs, MAX_JOBS)
    site_years = designation_years(context.sites)
    if (site_years < 0).any():
        raise TimelineError(
            f"지정 연도를 알 수 없는 유산이 {int((site_years < 0).sum())}건 있어 "
            "연도별 지수를 만들 수 없습니다."
        )
    scores = {year: year_scores(context.data, known_mask(site_years, year)) for year in YEARS}
    check_official(scores[OFFICIAL_YEAR], official)
    tests = {
        year: year_test(context.data, context.sites, context.blocks, site_years, year)
        for year in YEARS
        if year != OFFICIAL_YEAR
    }
    check_year_tests(tests, validation)
    report("확인: 2026년 = 지금의 위험도, 시간 검증 = validation.json, 분석 ID 같음")

    columns = tiles.properties(scores, settled)
    made = tiles.build_tiles(inputs.easting, inputs.northing, columns)
    if made.max_zoom != tiles.MAX_ZOOM:
        report(
            f"타일이 {tiles.SIZE_LIMIT_BYTES // 1_000_000}MB를 넘어 가장 큰 줌을 "
            f"{made.max_zoom}로 줄였습니다."
        )

    types = site_types(context.sites)
    integers = {year: columns[f"s{year}"] for year in YEARS}
    official_levels = levels_of(official, RISK.bounds)
    entries = []
    previous = -1
    for year in YEARS:
        known = known_mask(site_years, year)
        is_official = year == OFFICIAL_YEAR
        entries.append(
            TimelineYear(
                year=year,
                is_official=is_official,
                known=known_summary(types, known),
                added=added_summary(types, known & (site_years > previous)),
                changes=changes_from(year, integers),
                against_official=None if is_official else against_official(scores[year], official),
                later=None if is_official else later_summary(tests[year]),
                settled=settled_summary(settled[year], official_levels)
                if year in settled
                else None,
            )
        )
        previous = year
        report(f"{year}년: 알려진 유산 {int(known.sum())}건")

    document = TimelineDocument(
        schema_version=1,
        created_at=datetime.now(UTC).replace(microsecond=0),
        analysis_id=analysis_id,
        model_version=str(manifest["model_version"]),
        data_status="experimental",
        cell_count=len(inputs.cell_ids),
        limitations=list(LIMITATIONS),
        sources=sources,
        levels=level_entries(),
        change_classes=change_class_entries(),
        years=entries,
        sites=site_entries(context.sites, site_years, points),
        tiles=TimelineTiles(
            size_bytes=len(made.content),
            sha256=hashlib.sha256(made.content).hexdigest(),
            layer=TILE_LAYER,
            min_zoom=made.min_zoom,
            max_zoom=made.max_zoom,
            count=made.count,
            bounds=made.bounds,
        ),
    )
    return document, made.content


def write_outputs(data_dir: Path, document: TimelineDocument, content: bytes) -> Path:
    """타일과 문서를 함께 바꾼다. 서버는 문서의 해시와 다른 타일을 내주지 않는다."""
    folder = data_dir / DIRNAME
    write_files(
        folder,
        {TILES_NAME: content, DOCUMENT_NAME: json_bytes(document.model_dump(mode="json"))},
    )
    return folder
