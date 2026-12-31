"""`python -m chigis.timeline`: 만든 결과와 멈추는 조건.

`chigis build`로 만든 작은 인공 분석(`tests.timeline.support`)에 지어낸 시가지 자료를 더한다.
"""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyogrio
import pytest
from numpy.typing import NDArray

from chigis.catalog.manifest import sha256_of
from chigis.catalog.store import catalog_path, raw_dir
from chigis.risk.errors import RiskError
from chigis.risk.inputs import SOURCE_IDS
from chigis.risk.levels import to_stored_score
from chigis.risk.validation import designation_years, year_test
from chigis.timeline import __main__ as command_line
from chigis.timeline import command
from chigis.timeline.command import run_timeline, write_outputs
from chigis.timeline.errors import TimelineError
from chigis.timeline.result import TimelineDocument
from tests.api.support import client_for
from tests.i18n.support import SYNTHETIC_WORLD_PHRASES, untranslated, use_synthetic_english
from tests.timeline import support

YEARS = (1965, 1975, 1985, 1995, 2005, 2015, 2026)
LIMITATIONS = [
    "이 지수는 그해까지 지정된 유산만으로 지금의 계산식을 다시 돌린 것입니다. 그해에 실제로 "
    "쓰던 지도가 아니며, 땅이나 위험이 변했다는 뜻이 아닙니다.",
    "지정 연도는 유산이 발견되거나 알려진 해가 아니라 법으로 지정된 해입니다. 1962–1963년에는 "
    "문화재보호법에 따른 지정이 몰려 있습니다.",
    "지정이 해제된 유산은 자료에 없어 옛해의 계산에도 빠져 있습니다. 지형과 하천은 모든 해에 "
    "지금 자료를 씁니다.",
    "시가지는 위성영상으로 추정한 값이며 1985년부터 2015년까지만 있습니다. 옛 영상이 적은 "
    "때에는 품질이 낮을 수 있습니다. 표시가 없는 곳이 개발되지 않은 땅이라는 뜻은 아닙니다.",
]


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> support.World:
    return support.make_world(tmp_path_factory.mktemp("timeline") / "data")


@dataclass(frozen=True)
class Made:
    document: TimelineDocument
    content: bytes
    cells: pd.DataFrame
    """분석 격자마다: 모서리, 타일의 속성(줌 12), 위험도와 그 등급."""


def silent(line: str) -> None:
    del line


@pytest.fixture(scope="module")
def made(world: support.World, tmp_path_factory: pytest.TempPathFactory) -> Made:
    document, content = run_timeline(world.data_dir, silent)
    path = tmp_path_factory.mktemp("timeline-tiles") / "timeline.pmtiles"
    path.write_bytes(content)
    tiles = pyogrio.read_dataframe(path, layer="timeline", read_geometry=False, ZOOM_LEVEL=12)
    tiles = tiles.drop_duplicates(["e", "n"]).drop(columns="mvt_id", errors="ignore")
    build = world.data_dir / "build"
    cells = pq.read_table(build / "features.parquet", columns=["cell_id", "easting", "northing"])
    risk = pq.read_table(build / "risk.parquet", columns=["cell_id", "risk_score", "risk_level"])
    table = cells.to_pandas().merge(risk.to_pandas(), on="cell_id", validate="1:1")
    table["e"] = table["easting"] // 100
    table["n"] = table["northing"] // 100
    joined = table.merge(tiles, on=["e", "n"], how="outer", validate="1:1", indicator=True)
    assert (joined["_merge"] == "both").all()
    return Made(document, content, joined)


def used(world: support.World, made: Made) -> list[support.Heritage]:
    """분석에 쓰는 유산: 구역의 칸이 분석 격자(수면이 아닌 칸)인 것."""
    corners = set(zip(made.cells["easting"], made.cells["northing"], strict=True))
    return [item for item in world.heritage if item.corner in corners]


def test_the_document_describes_the_analysis(world: support.World, made: Made) -> None:
    document = made.document
    built = support.read_json(world.data_dir / "build" / "manifest.json")

    assert (document.analysis_id, document.model_version) == (
        built["analysis_id"],
        built["model_version"],
    )
    assert document.data_status == "experimental"
    assert document.cell_count == len(made.cells)
    assert document.limitations == LIMITATIONS
    assert [source.dataset_id for source in document.sources] == [
        *SOURCE_IDS,
        "dlr_wsf_evolution",
    ]
    assert [source.attribution for source in document.sources] == [
        [support.SOURCE_ATTRIBUTION]
    ] * len(document.sources)
    assert [level.name for level in document.levels] == [
        "매우 낮음",
        "낮음",
        "보통",
        "높음",
        "매우 높음",
    ]
    assert [entry.year for entry in document.years] == list(YEARS)
    assert [entry.is_official for entry in document.years] == [False] * 6 + [True]


def test_each_year_counts_the_heritage_designated_by_then(world: support.World, made: Made) -> None:
    heritage = used(world, made)
    assert len(heritage) < len(world.heritage)  # 수면 위의 구역은 분석에서 빠진다.
    previous = -1
    for entry in made.document.years:
        known = [item for item in heritage if item.year <= entry.year]
        added = [item for item in known if item.year > previous]
        assert entry.known.total == len(known) > 0
        assert entry.added.total == len(added)
        for counted, kind in zip(entry.known.by_type, support.COUNTS, strict=True):
            expected = sum(item.kind == kind for item in known)
            assert (counted.type, counted.count, counted.few) == (kind, expected, expected < 20)
        for new, kind in zip(entry.added.by_type, support.COUNTS, strict=True):
            expected = sum(item.kind == kind for item in added)
            assert (new.type, new.count) == (kind, expected)
        previous = entry.year


def test_2026_is_the_official_index(made: Made) -> None:
    expected = np.floor(made.cells["risk_score"].to_numpy())

    assert made.cells["s2026"].tolist() == expected.astype(int).tolist()


def classes(difference: NDArray[np.int64]) -> list[int]:
    return [
        int((difference >= 15).sum()),
        int(((difference >= 5) & (difference <= 14)).sum()),
        int(((difference >= -4) & (difference <= 4)).sum()),
        int(((difference >= -14) & (difference <= -5)).sum()),
        int((difference <= -15).sum()),
    ]


def test_changes_count_the_differences_of_the_tile_scores(made: Made) -> None:
    scores = {year: made.cells[f"s{year}"].to_numpy().astype(np.int64) for year in YEARS}
    for entry in made.document.years:
        earlier = [year for year in reversed(YEARS) if year < entry.year]
        assert [change.from_year for change in entry.changes] == earlier
        for change in entry.changes:
            assert change.counts == classes(scores[entry.year] - scores[change.from_year])
            assert sum(change.counts) == made.document.cell_count


def test_each_year_is_compared_with_the_official_levels(made: Made) -> None:
    bounds = [35, 65, 85, 95]
    official = np.digitize(made.cells["s2026"], bounds)
    for entry in made.document.years[:-1]:
        ours = np.digitize(made.cells[f"s{entry.year}"], bounds)
        matrix = [
            [int(((ours == row) & (official == column)).sum()) for column in range(5)]
            for row in range(5)
        ]
        found = entry.against_official
        assert found is not None
        assert found.matrix == matrix
        assert found.same_level_cells == int((ours == official).sum())
        assert found.rank_correlation is not None
        assert 0 < found.rank_correlation <= 1
    assert made.document.years[-1].against_official is None


def test_later_is_the_published_time_validation(world: support.World, made: Made) -> None:
    validation = support.read_json(world.data_dir / "build" / "validation.json")
    published = {entry["known_until"]: entry for entry in validation["by_year"]}  # type: ignore[attr-defined]
    entries = {entry.year: entry.later for entry in made.document.years}

    for year in (1975, 1985, 1995, 2005):
        later = entries[year]
        assert later is not None
        for name, group in (("later", later.later), ("later_apart", later.later_apart)):
            source = published[year][name]
            expected: dict[str, Any] = {
                "site_count": source["site_count"],
                "block_count": source["block_count"],
                "captured": source["full"],
            }
            if name == "later_apart":
                expected["min_distance_m"] = source["min_distance_m"]
            assert group.model_dump(mode="json") == expected, (year, name)
    assert entries[1965] is not None
    assert entries[2015] is not None
    assert entries[2026] is None


def test_settlement_is_counted_per_cell_and_level(world: support.World, made: Made) -> None:
    easting = made.cells["easting"].to_numpy()
    northing = made.cells["northing"].to_numpy()
    level = made.cells["risk_level"].to_numpy()
    total = made.document.cell_count

    for year in (1985, 1995, 2005, 2015):
        pixels = support.settled_pixels(world.settlement, easting, northing, year)
        assert made.cells[f"b{year}"].tolist() == pixels.tolist()
        settled = made.document.years[YEARS.index(year)].settled
        assert settled is not None
        assert settled.area_km2 == round(pixels.sum() / 10_000, 4) > 0
        assert settled.share_percent == round(100 * pixels.sum() / (100 * total), 2)
        for number, entry in enumerate(settled.by_level, start=1):
            chosen = level == number
            assert (entry.level, entry.cells) == (number, int(chosen.sum()))
            assert entry.settled_km2 == round(pixels[chosen].sum() / 10_000, 4)
            if chosen.any():
                assert entry.share_percent == round(pixels[chosen].sum() / chosen.sum(), 2)
    for year in (1965, 1975, 2026):
        assert made.document.years[YEARS.index(year)].settled is None


def test_sites_are_listed_by_year_with_the_points_of_the_map(
    world: support.World, made: Made
) -> None:
    layer = support.read_json(world.data_dir / "build" / "tiles" / "heritage_points.geojson")
    points = {
        feature["properties"]["code"]: tuple(feature["geometry"]["coordinates"])
        for feature in layer["features"]  # type: ignore[attr-defined]
    }
    expected = sorted(used(world, made), key=lambda item: (item.year, item.code))

    sites = made.document.sites
    assert [(site.code, site.name, site.type, site.year) for site in sites] == [
        (item.code, item.name, item.kind, item.year) for item in expected
    ]
    assert [(site.lon, site.lat) for site in sites] == [points[site.code] for site in sites]
    assert len(sites) == made.document.years[-1].known.total


def test_the_same_input_gives_the_same_bytes(world: support.World, made: Made) -> None:
    document, content = run_timeline(world.data_dir, silent)

    assert content == made.content
    assert document.model_dump(exclude={"created_at"}) == made.document.model_dump(
        exclude={"created_at"}
    )


@pytest.fixture
def copy(world: support.World, tmp_path: Path) -> Path:
    target = tmp_path / "data"
    shutil.copytree(world.data_dir, target)
    return target


def test_the_server_serves_the_written_result_in_both_languages(
    copy: Path, made: Made, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = write_outputs(copy, made.document, made.content)
    assert sorted(path.name for path in folder.iterdir()) == [
        "timeline.json",
        "timeline.pmtiles",
    ]
    use_synthetic_english(monkeypatch, SYNTHETIC_WORLD_PHRASES)
    client = client_for(copy)

    body = client.get("/api/v1/timeline").json()

    written = json.loads((folder / "timeline.json").read_text(encoding="utf-8"))
    assert body == {"available": True, "result": written}
    version = made.document.tiles.sha256[:12]
    response = client.get("/tiles/timeline.pmtiles", params={"v": version})
    assert response.content == made.content
    english = client.get("/api/v1/timeline", headers={"Accept-Language": "en"}).json()
    assert untranslated(english) == []
    result = english["result"]
    assert result["limitations"][0].startswith("This index is the current formula")
    assert result["change_classes"][0]["name"] == "Up a lot"
    site = result["sites"][0]
    assert site["name"] == f"Test heritage S{site['name_ko'].rsplit('S', 1)[1]}"
    assert result["years"][2]["settled"]["by_level"][4]["name"] == "Very high"


def test_missing_settlement_data_stops_before_the_long_work(
    copy: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.rmtree(raw_dir(copy, "dlr_wsf_evolution"))

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("자료를 확인하기 전에 계산했습니다.")

    monkeypatch.setattr(command, "prepare_context", refuse)
    monkeypatch.setattr(command, "load_inputs", refuse)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copy))

    assert command_line.main([]) == 1

    error = capsys.readouterr().err
    assert error.startswith("오류: 받은 시가지 자료가 없습니다.")
    assert "uv run chigis fetch --only dlr_wsf_evolution" in error
    assert not (copy / "timeline").exists()


def test_a_dataset_missing_from_the_catalog_is_refused(copy: Path) -> None:
    path = catalog_path(copy)
    catalog = json.loads(path.read_text(encoding="utf-8"))
    catalog["datasets"] = [
        entry for entry in catalog["datasets"] if entry["dataset_id"] != "dlr_wsf_evolution"
    ]
    path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(TimelineError, match="dlr_wsf_evolution 항목이 없습니다"):
        run_timeline(copy, silent)


def test_a_2026_index_that_differs_from_the_risk_stops_the_run(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = command.read_official

    def shifted(*args: Any) -> NDArray[np.float32]:
        return to_stored_score(real(*args).astype(np.float64) * 0.5)

    monkeypatch.setattr(command, "read_official", shifted)

    with pytest.raises(TimelineError, match=r"2026년의 점수가 risk\.parquet"):
        run_timeline(copy, silent)


def test_a_time_validation_that_differs_stops_the_run(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def altered(*args: Any) -> dict[str, Any]:
        found = year_test(*args)
        if found["known_until"] == 1985:
            found["known_count"] += 1
        return found

    monkeypatch.setattr(command, "year_test", altered)

    with pytest.raises(TimelineError, match="1985년의 시간 검증 값"):
        run_timeline(copy, silent)


def test_an_analysis_from_other_data_or_code_stops_the_run(copy: Path) -> None:
    build = copy / "build"
    for name in ("manifest.json", "risk_model.json", "validation.json"):
        document = json.loads((build / name).read_text(encoding="utf-8"))
        document["analysis_id"] = "R1-0000000000"
        if name == "manifest.json":
            for output in ("risk_model.json", "validation.json"):
                document["outputs"][output]["sha256"] = sha256_of(build / output)
            manifest = document
            continue
        (build / name).write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    for output in ("risk_model.json", "validation.json"):
        manifest["outputs"][output]["sha256"] = sha256_of(build / output)
    (build / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(RiskError, match="지금 자료와 코드로 계산한 분석"):
        run_timeline(copy, silent)


def test_a_changed_risk_table_stops_the_run(copy: Path) -> None:
    with (copy / "build" / "risk.parquet").open("ab") as stream:
        stream.write(b"\0")

    with pytest.raises(TimelineError, match=r"risk\.parquet이 없거나 분석 기록과 다릅니다"):
        run_timeline(copy, silent)


def test_a_site_without_a_designation_year_stops_the_run(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unknown(sites: Any) -> NDArray[np.int64]:
        years = designation_years(sites).copy()
        years[0] = -1
        return years

    monkeypatch.setattr(command, "designation_years", unknown)

    with pytest.raises(TimelineError, match="지정 연도를 알 수 없는 유산이 1건"):
        run_timeline(copy, silent)


def test_the_command_writes_the_result_and_says_so(
    copy: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], made: Made
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copy))

    assert command_line.main([]) == 0

    printed = capsys.readouterr()
    assert made.document.analysis_id in printed.out
    assert "2026년: 알려진 유산" in printed.out
    assert (copy / "timeline" / "timeline.pmtiles").read_bytes() == made.content
