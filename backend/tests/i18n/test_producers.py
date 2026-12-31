"""문장을 만드는 코드가 낼 수 있는 문장이 모두 영어로 옮겨지는지, 수가 그대로인지 확인한다.

실제 자료에는 아직 나오지 않은 경우(실패, 경고, 반대 방향)의 문장도 만든다. 모든 값은 지어낸
값이다.
"""

import random
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from rasterio.transform import Affine
from shapely.geometry import LineString, MultiPolygon, Polygon, box

from chigis.address.checks import building_checks, juso_checks, road_checks
from chigis.address.records import AddressRow, BuildingRow, HouseRow, LotRow, Names, RoadLine
from chigis.catalog import quality
from chigis.catalog.manifest import Manifest, ManifestFile
from chigis.catalog.models import DatasetRecord
from chigis.catalog.quality import QualityCheck
from chigis.catalog.quality_osm import run_osm_checks
from chigis.catalog.quality_raster import run_dem_checks, run_landcover_checks
from chigis.catalog.status import STATUS_FILE_PROBLEM, dataset_status
from chigis.catalog.store import manifest_path
from chigis.compare import payload as compare
from chigis.compare.evaluate import METHODS
from chigis.compare.params import ADOPTION_RULE, COMPARED_MODELS, MODEL_NAMES
from chigis.embedding import payload as embedding
from chigis.embedding.evaluate import FEATURE_KEYS
from chigis.georef import texts as georef_texts
from chigis.histmap.fetch import _checks as histmap_checks
from chigis.histmap.sheets import SHEETS
from chigis.i18n.phrasebook import phrasebook
from chigis.i18n.rules import apply_rules, rules_for
from chigis.ingest import aef
from chigis.risk import validation
from chigis.risk.params import (
    FINDING_BUFFERS_M,
    REPRESENTATIVE_YEAR,
    TOP_AREA_PERCENTS,
    VALIDATION_BUFFERS_M,
)
from tests.i18n.support import assert_english, assert_same_numbers, untranslated

E, N = 1_153_000.0, 1_760_000.0  # EPSG:5179의 경주 안쪽 임의 위치


def english_of(sentences: Sequence[str]) -> list[str]:
    return [assert_english(text, phrasebook().translate(text)) for text in sentences]


def assert_checks_translate(checks: Sequence[QualityCheck]) -> None:
    """미들웨어가 데이터 목록에 쓰는 규칙으로 옮긴다."""
    found = rules_for("/api/v1/datasets", 200)
    assert found is not None
    for check in checks:
        original = check.model_dump(mode="json")
        document: dict[str, Any] = {
            "datasets": [{"quality": {"checks": [check.model_dump(mode="json")]}}]
        }
        apply_rules(document, *found)
        english = document["datasets"][0]["quality"]["checks"][0]
        assert untranslated(document) == [], original
        for key in ("message", "expected"):
            if isinstance(original[key], str):
                assert_same_numbers(original[key], english[key])
        for before, after in zip(original["items"], english["items"], strict=True):
            assert_same_numbers(before, after)


def heritage_rows(*rows: dict[str, Any], crs: str | None = "EPSG:5179") -> gpd.GeoDataFrame:
    base = {
        "heritage_code": "11900000000000137",
        "area_attr_m2": 10_000.0,
        "zone_kind": "designated",
        "source_layer": "국가지정유산",
        "geometry": box(E, N, E + 100, N + 100),
    }
    return gpd.GeoDataFrame(
        pd.DataFrame([base | row for row in rows]), geometry="geometry", crs=crs
    )


def catalog_checks() -> Iterator[QualityCheck]:
    codes = ["11900000000000137", "12900000000000237"]
    frame = pd.DataFrame({"code": codes, "name": ["a", ""], "zone_kind": ["designated"] * 2})
    bowtie = Polygon([(E, N), (E + 100, N + 100), (E + 100, N), (E, N + 100), (E, N)])
    yield quality.check_not_empty(0)
    yield quality.check_not_empty(3)
    yield quality.check_required_fields(frame, ["code", "missing"])
    yield quality.check_required_fields(frame, ["code", "name"])
    yield quality.check_required_fields(frame, ["code"])
    yield quality.check_unique_code(frame, code="heritage_code", group="zone_kind")
    yield quality.check_unique_code(frame, code="code", group="zone_kind")
    yield quality.check_unique_code(frame, code="code", group=None)
    yield quality.check_unique_code(pd.concat([frame, frame]), code="code", group="zone_kind")
    yield quality.check_unique_code(pd.concat([frame, frame]), code="code", group=None)
    yield quality.check_code_format(codes)
    yield quality.check_code_format([f"bad{n}" for n in range(60)])
    yield quality.check_crs({})
    yield quality.check_crs({"국가지정유산": None})
    yield quality.check_crs({"시도지정유산": "EPSG:4326"})
    yield quality.check_crs({"국가지정유산": "EPSG:5179"})
    yield quality.check_geometry_valid(heritage_rows({}))
    yield quality.check_geometry_valid(heritage_rows({"geometry": bowtie}))
    yield quality.check_bounds(heritage_rows({}))
    yield quality.check_bounds(heritage_rows({"geometry": box(100, 100, 200, 200)}))
    yield quality.check_bounds(heritage_rows({}, crs=None))
    yield quality.check_area_consistency(heritage_rows({}))
    yield quality.check_area_consistency(heritage_rows({}, crs=None))
    yield quality.check_area_consistency(heritage_rows({}).drop(columns="area_attr_m2"))
    yield quality.check_area_consistency(
        heritage_rows({"area_attr_m2": 1.0}, {"area_attr_m2": 0.0, "zone_kind": "protection"})
    )
    yield quality.check_count_change({"designated": 5}, None)
    yield quality.check_count_change({"designated": 5}, {"designated": 5})
    yield quality.check_count_change({"designated": 2}, {"designated": 9, "protection": 4})
    yield quality.check_attribute_join([], codes)
    yield quality.check_attribute_join(codes, codes)
    yield quality.check_attribute_join(codes, codes[:1])


def osm_checks() -> Iterator[QualityCheck]:
    west, south = 1_130_000.0, 1_740_000.0

    def boundary(area_km2: float = 1_400.0, geometry: Any = None) -> gpd.GeoDataFrame:
        shape = geometry or MultiPolygon(
            [box(west, south, west + 40_000.0, south + area_km2 * 25.0)]
        )
        return gpd.GeoDataFrame({"name": ["시험용 시"]}, geometry=[shape], crs=5179)

    def waterways(count: int, names: Sequence[str]) -> gpd.GeoDataFrame:
        lines = [
            LineString([(west + 1_000, south + 10 * i), (west + 2_000, south + 10 * i)])
            for i in range(count)
        ]
        titles = [names[i] if i < len(names) else None for i in range(count)]
        return gpd.GeoDataFrame({"name": titles}, geometry=lines, crs=5179)

    heritage = gpd.GeoDataFrame(
        {"heritage_code": ["11900000000000137", "11900000000000237"], "name": ["a", "b"]},
        geometry=[box(west, south, west + 10, south + 10), box(0, 0, 10, 10)],
        crs=5179,
    )
    bowtie = Polygon([(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)])
    good = waterways(1_000, ("형산강", "남천", "북천"))
    for frame, lines, sites in (
        (boundary(), good, heritage.iloc[:1]),
        (boundary(900.0), waterways(3, ("남천",)), heritage),
        (boundary(), good, None),
        (boundary(geometry=bowtie), good, heritage),
    ):
        yield from run_osm_checks(frame, lines, sites, None)
    yield from run_osm_checks(boundary(), waterways(10, ()), None, {"waterways": 1_000})


def raster_checks() -> Iterator[QualityCheck]:
    step, west, north = 0.001, 129.20, 35.85
    transform = Affine(step, 0.0, west, 0.0, -step, north)
    requested = (129.205, 35.825, 129.235, 35.845)
    covered = np.ones((30, 40), dtype=np.bool_)
    holes = covered.copy()
    holes[10:12, 10:12] = False
    flat = np.full((30, 40), 45.0, dtype=np.float32)
    empty = flat.copy()
    empty[:, :] = np.nan
    high = flat.copy()
    high[12:19, 16:23] = 500.0
    deep = flat.copy()
    deep[0, 0] = -900.0
    wide = (129.19, 35.80, 129.30, 35.90)
    for data, mask, ask, need in (
        (flat, covered, requested, requested),
        (flat, holes, requested, requested),
        (flat, covered, wide, wide),
        (empty, covered, requested, requested),
        (high, covered, requested, requested),
        (deep, covered, requested, requested),
    ):
        yield from run_dem_checks(data, mask, transform, requested=ask, required=need)
    codes = np.full((30, 40), 50, dtype=np.uint8)
    unknown = codes.copy()
    unknown[0, 0:3] = 7
    unknown[1, 0] = 0
    for land in (codes, unknown):
        yield from run_landcover_checks(land, covered, transform, requested=requested)


def address_checks() -> Iterator[QualityCheck]:
    good = AddressRow("1", 0, 10, 0, "4713010100", 0, 1, 0, "38000", "")
    bad = AddressRow("2", 1, 3, 4, "4713010200", 0, 1, 0, "123", "")
    lot = LotRow("9", 0, 1, 1, "4713010300", 0, 2, 0)
    names = Names({"1": "시험로"}, {"4713010100": ("시험동", "")})
    yield from juso_checks([good], [], Names({"1": "a"}, {"4713010100": ("b", "")}), None)
    yield from juso_checks([good, good, bad], [lot], names, {"addresses": 100, "lots": 100})
    city = box(E - 5_000, N - 5_000, E + 5_000, N + 5_000)
    inside = BuildingRow("1", 0, 10, 0, 129.2, 35.83, 1)
    outside = BuildingRow("2", 0, 10, 0, 128.5, 35.0, 1)
    yield from building_checks([inside], {good.key}, city, None)
    yield from building_checks([inside, outside, outside], {good.key}, city, {"buildings": 100})
    yield from building_checks([inside], None, None, None)
    line = RoadLine(1, "시험로", [(129.2, 35.83), (129.201, 35.83)])
    house = HouseRow("1", 10, 0, 128.5, 35.0)
    yield from road_checks([line], [], {"시험로"}, city, None)
    yield from road_checks([line], [house], set(), city, {"roads": 100, "houses": 100})
    yield from road_checks([line], [house], None, None, None)


def other_checks() -> Iterator[QualityCheck]:
    yield from aef._format_checks([])
    yield aef._nodata_check(0)
    yield aef._nodata_check(3)
    for share in (0.5, (aef.COVERAGE_FAIL + aef.COVERAGE_WARN) / 2, 1.0):
        yield aef._coverage_check(share)
    digests = {sheet.sheet_id: sheet.reference_sha256 for sheet in SHEETS}
    yield from histmap_checks(SHEETS, digests)
    yield from histmap_checks(SHEETS, dict.fromkeys(digests, "0" * 64))


@pytest.mark.parametrize(
    "produce", [catalog_checks, osm_checks, raster_checks, address_checks, other_checks]
)
def test_quality_checks_have_english(produce: Any) -> None:
    checks = list(produce())

    assert {check.status for check in checks} >= {"pass", "warn"}
    assert_checks_translate(checks)


# --- 모델 비교, 사전학습 모델, 검증 ------------------------------------------------------------


def _captured(rng: random.Random) -> list[dict[str, Any]]:
    return [
        {"area_percent": area, "site_percent": round(rng.uniform(0, 100), 1)}
        for area in TOP_AREA_PERCENTS
    ]


def _differences(rng: random.Random, spread: float) -> list[dict[str, Any]]:
    entries = []
    for area in TOP_AREA_PERCENTS:
        middle = round(rng.uniform(-spread, spread), 1)
        half = round(rng.uniform(0.1, 3.0), 1)
        entries.append(
            {
                "area_percent": area,
                "difference": middle,
                "low": round(middle - half, 1),
                "high": round(middle + half, 1),
            }
        )
    return entries


def _comparison(seed: int, keys: Sequence[str]) -> dict[str, Any]:
    rng = random.Random(seed)  # noqa: S311 — 시험용 값
    spread = (0.0, 0.3, 3.0, 12.0)[seed % 4]
    by_buffer = [
        {
            "buffer_m": buffer_m,
            **{method: {key: _captured(rng) for key in keys} for method in METHODS},
            "differences": {
                method: {key: _differences(rng, spread) for key in keys} for method in METHODS
            },
        }
        for buffer_m in VALIDATION_BUFFERS_M
    ]
    return {"by_buffer": by_buffer, "sensitivity": []}


@pytest.mark.parametrize("seed", range(40))
def test_model_comparison_sentences_have_english(seed: int) -> None:
    keys = [key.value for key in MODEL_NAMES]
    document = _comparison(seed, keys)
    rng = random.Random(seed)  # noqa: S311 — 시험용 값
    document["sensitivity"] = [
        {"model": key, "key": f"{key}_seed_{n}", validation.FULL: _captured(rng)}
        for key in (keys[1], keys[2])
        for n in range(3)
    ]
    document["adoption"] = compare.adoption_of(document)
    # 채택 기준을 충족한 경우의 문장도 만든다.
    met = seed % 2 == 0
    document["adoption"]["models"][0]["met"] = met
    reasons = [reason for item in document["adoption"]["models"] for reason in item["reasons"]]
    english_of(
        [
            *compare._finding_sentences(document),
            *reasons,
            document["adoption"]["rule"],
            *compare.caveats_of(147, 12),
            *MODEL_NAMES.values(),
        ]
    )


@pytest.mark.parametrize("seed", range(40))
def test_embedding_sentences_have_english(seed: int) -> None:
    keys = ["current", *FEATURE_KEYS]
    document = _comparison(seed, keys)
    adoption = embedding.adoption_of(document)
    adoption["models"][0]["met"] = seed % 2 == 0
    reasons = [reason for item in adoption["models"] for reason in item["reasons"]]
    english_of(
        [
            *embedding.findings_of(document, adoption),
            *reasons,
            adoption["rule"],
            *(item["reason"] for item in adoption["not_applied"]),
            *embedding.caveats_of(147, 12),
            *embedding.NAMES.values(),
        ]
    )
    assert adoption["rule"] == ADOPTION_RULE
    assert len(COMPARED_MODELS) == 3


@pytest.mark.parametrize("seed", range(40))
def test_validation_sentences_have_english(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311 — 시험용 값

    def entries(spread: float) -> list[dict[str, Any]]:
        result = []
        for area in TOP_AREA_PERCENTS:
            share = rng.choice([0.0, round(rng.uniform(0, 100), 1)])
            low = round(share - rng.uniform(0, spread), 0)
            difference = round(rng.uniform(-spread, spread), 1)
            result.append(
                {
                    "area_percent": area,
                    "site_percent": None if seed % 7 == 0 else share,
                    "difference": difference,
                    "low": round(difference - rng.uniform(0, spread), 1) if seed % 3 else low,
                    "high": round(difference + rng.uniform(0, spread), 1)
                    if seed % 3
                    else round(low + rng.uniform(0, 2 * spread), 0),
                }
            )
        return result

    spread = (0.0, 3.0, 30.0)[seed % 3]
    differences = [{"key": validation.PROXIMITY_ONLY, "captured": entries(spread)}]
    by_distance = [
        {
            "buffer_m": buffer_m,
            validation.FULL: entries(20.0),
            validation.ENVIRONMENT_ONLY: entries(20.0),
        }
        for buffer_m in (*FINDING_BUFFERS_M, 500)
    ]
    year = {
        "known_until": REPRESENTATIVE_YEAR,
        "known_count": 147,
        "later": {"site_count": 85, validation.FULL: entries(10.0)},
        "later_apart": {"site_count": 27, "min_distance_m": 1_000, validation.FULL: entries(10.0)},
    }
    by_year = [] if seed % 5 == 0 else [year]
    english_of([*validation.findings_of(differences, by_distance, by_year), *validation.CAVEATS])


def test_old_map_texts_have_english() -> None:
    """`GET /api/v1/oldmap`의 결과에 담기는 문구(`chigis.oldmap.texts`)."""
    texts = pytest.importorskip("chigis.oldmap.texts")
    names = list(texts.CLASS_NAMES.values())
    often_wrong = [
        texts.OFTEN_WRONG_NOTE.format(names=", ".join(names[:count])) for count in (1, 2, 6)
    ]

    english_of(
        [
            texts.TITLE,
            texts.LICENSE,
            *names,
            *texts.CLASS_LEGENDS.values(),
            *texts.SYMBOL_NAMES.values(),
            *texts.COVER_NAMES.values(),
            *texts.CHANGE_NAMES,
            *texts.LEVEL_NAMES,
            *texts.notes(1),
            *texts.notes(12_345),
            *often_wrong,
        ]
    )


def test_georef_verdict_sentences_have_english() -> None:
    """`GET /api/v1/georef`의 판정 문장(`chigis.georef.verify`). 방향마다 만든다."""
    numbers = {"points": 55, "mean": "-3.1", "low": "-5.0", "high": "-1.2"}
    better = georef_texts.STATEMENT_BETTER.format(**numbers)

    english_of(
        [
            better,
            georef_texts.STATEMENT_NOT_BETTER.format(**numbers),
            better + georef_texts.STATEMENT_P90_NOT_REDUCED.format(now="41.0", trial="41.0"),
            georef_texts.NOTE_ALL_BETTER.format(points=72, low="-4.0", high="-0.5"),
            georef_texts.NOTE_ALL_NOT_BETTER.format(points=72, low="-4.0", high="0.5"),
            georef_texts.TITLE,
            *georef_texts.NOTES,
        ]
    )


def test_dataset_problem_sentences_have_english(tmp_path: Path) -> None:
    """수집 기록을 쓸 수 없을 때의 설명(`chigis.catalog.status`)."""
    record = DatasetRecord(
        dataset_id="test_dataset",
        title="시험용 데이터셋",
        source_org="시험 기관",
        source_url=None,
        license=None,
        license_status="unconfirmed",
        attribution=None,
        valid_time=None,
        crs=None,
        geometry_type=None,
        record_unit="건",
        spatial_resolution=None,
        data_status="simulated",
        sensitive_level="public",
        spatial_extent="시험용 범위",
        processing_crs=None,
        processing="시험용 처리 과정",
        position_error=None,
        in_analysis=True,
        purpose="시험용 쓰임",
        exclusion_reason=None,
        notes=None,
    )
    other = Manifest(
        manifest_version=1,
        dataset_id="other_dataset",
        retrieved_at=datetime(2026, 12, 20, tzinfo=UTC),
        record_count=1,
        counts={},
        files=[
            ManifestFile(
                path="missing.geojson",
                role="derived",
                sha256="0" * 64,
                size_bytes=1,
                url=None,
                retrieved_at=None,
                origin=None,
            )
        ],
        inputs={},
        quality=[],
        notes=[],
        details={},
        tool_version="0.0-test",
    )
    same = other.model_copy(update={"dataset_id": record.dataset_id})
    manifest = manifest_path(tmp_path, record.dataset_id)
    manifest.parent.mkdir(parents=True)
    problems: list[str] = []
    for content in (
        b"{",
        b"{}",
        b"\xff",
        other.model_dump_json().encode(),
        same.model_dump_json().encode(),
    ):
        manifest.write_bytes(content)
        problem = dataset_status(record, tmp_path).problem
        assert problem is not None
        problems.append(problem)
    problems.append(STATUS_FILE_PROBLEM)

    english_of(problems)
