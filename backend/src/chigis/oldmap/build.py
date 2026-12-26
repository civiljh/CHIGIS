"""`python -m chigis.oldmap`의 계산: 원본 도엽 → 기호 → 칸의 특징 → 땅 쓰임 → 변화 → 시험·표본 →
타일과 `data/oldmap/oldmap.json`.

방법과 값은 시험을 채점하기 전에 굳힌 것이다(ADR-0012). 위험도·신뢰도·불확실성 계산에는 쓰지 않는다.
"""

import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import geopandas as gpd
import numpy as np
import shapely
from numpy.typing import NDArray

from chigis.catalog.store import CatalogError, catalog_path, load_catalog
from chigis.geo.crs import analysis_to_lonlat_array
from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.georef.corners import inside_sheet
from chigis.histmap.build import originals
from chigis.histmap.sheets import SHEETS, Sheet
from chigis.oldmap import texts
from chigis.oldmap.assets import Assets, load_assets
from chigis.oldmap.change import change_codes, now_covers
from chigis.oldmap.classify import classes_and_levels, classify_cells
from chigis.oldmap.codes import CLASSES, COVERS, KINDS, PLANTS
from chigis.oldmap.display import MIN_SYMBOL_LABELS, Display, check_publishable, decide
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.features import (
    THRESHOLDS,
    at_threshold,
    feature_matrix,
    middle_features,
    symbol_features,
    terrain_features,
)
from chigis.oldmap.inputs import Cells, label_rows, load_cells
from chigis.oldmap.jobs import SheetRequest, read_sheets
from chigis.oldmap.places import Trial, load_trial, place_cells, symbol_ground
from chigis.oldmap.reading import ReadSettings, SheetRead
from chigis.oldmap.result import (
    DIRNAME,
    DOCUMENT_NAME,
    LAND_TILES_NAME,
    SYMBOL_TILES_NAME,
    OldmapAgreement,
    OldmapChange,
    OldmapClass,
    OldmapCover,
    OldmapDocument,
    OldmapLabelSource,
    OldmapLevel,
    OldmapModel,
    OldmapNow,
    OldmapOld,
    OldmapSample,
    OldmapSymbol,
    OldmapTest,
    OldmapTo,
)
from chigis.oldmap.scoring import (
    Agreement,
    CellTest,
    CitySample,
    Ratio,
    SymbolScore,
    cell_test,
    city_sample,
    symbol_counts,
    symbol_score,
)
from chigis.oldmap.tiles import (
    TileOutput,
    land_frame,
    land_tiles,
    mercator,
    symbol_frame,
    symbol_tiles,
)

SOURCE_IDS: Final = (
    "stanford_topo50k_1936",
    "esa_worldcover_2021",
    "cop_dem_glo30",
    "osm_gyeongju",
)
"""출처 표기를 카탈로그에서 가져오는 자료."""
MODEL_NAME: Final = "oldmap-symbols-r8"
DEFAULT_SETTINGS: Final = ReadSettings()
_PROGRESS_EVERY: Final = 10

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
Report = Callable[[str], None]


@dataclass(frozen=True, eq=False)
class _Map:
    """모든 격자 행의 결과. 옛 지도가 없는 행의 값은 쓰지 않는다."""

    rows: IntArray
    """옛 지도가 있는 행."""
    classes: IntArray
    levels: IntArray
    now: IntArray
    change: IntArray


def _attribution(data_dir: Path) -> tuple[str, ...]:
    try:
        records = {r.dataset_id: r for r in load_catalog(catalog_path(data_dir))}
    except CatalogError as error:
        raise OldmapError(str(error)) from error
    lines: list[str] = []
    for dataset_id in SOURCE_IDS:
        record = records.get(dataset_id)
        if record is None or not record.attribution:
            raise OldmapError(f"data/catalog/datasets.json에 {dataset_id}의 출처 표기가 없습니다.")
        lines += record.attribution
    return tuple(lines)


def _feature_rows(
    assets: Assets, cells: Cells, sheet: IntArray, pixel: FloatArray, reads: Sequence[SheetRead]
) -> NDArray[np.float32]:
    count = len(cells.ids)
    middle = np.zeros((count, 4 * assets.weights["u1_b"].size), dtype=np.float32)
    symbols = np.zeros((count, 5 * len(PLANTS)), dtype=np.float32)
    grain = np.zeros((count, reads[0].grain.shape[1]), dtype=np.float32)
    for number, read in enumerate(reads):
        rows = np.flatnonzero(sheet == number)
        middle[rows] = middle_features(read.middle)
        symbols[rows] = symbol_features(read.found, THRESHOLDS, pixel[rows])
        grain[rows] = read.grain
    matrix = feature_matrix(middle, symbols, grain, terrain_features(cells.terrain))
    if matrix.shape[1] != assets.classifier.coef.shape[1]:
        raise OldmapError("분류기의 특징 수가 신경망의 특징과 맞지 않습니다.")
    return matrix


@dataclass(frozen=True, eq=False)
class _Symbols:
    counts: IntArray
    """종류마다 도곽 안, 시 경계 안에서 찾은 수."""
    frame: gpd.GeoDataFrame
    """보일 종류의 점."""


def _city_symbols(
    sheets: Sequence[Sheet],
    reads: Sequence[SheetRead],
    trial: Trial,
    cells: Cells,
    display: Display,
) -> _Symbols:
    """도곽 밖 여백(범례·글자)에서 찾은 것과 시 경계 밖의 것은 세지도 넣지도 않는다."""
    counts = np.zeros(len(KINDS), dtype=np.int64)
    shown = [KINDS.index(kind) for kind in KINDS if kind in display.shown_symbols]
    ground_parts: list[FloatArray] = [np.empty((0, 2), dtype=np.float64)]
    kind_parts: list[IntArray] = [np.empty(0, dtype=np.int64)]
    shapely.prepare(cells.city)
    for number, (sheet, read) in enumerate(zip(sheets, reads, strict=True)):
        found = read.found[at_threshold(read.found, THRESHOLDS)]
        found = found[inside_sheet(sheet, found[:, 1:3])]
        ground = symbol_ground(trial, number, found[:, 1:3])
        inside = shapely.contains_xy(cells.city, ground[:, 0], ground[:, 1])
        kinds = found[inside, 0].astype(np.int64)
        counts += np.bincount(kinds, minlength=len(KINDS))
        keep = np.isin(kinds, shown)
        ground_parts.append(ground[inside][keep])
        kind_parts.append(kinds[keep])
    points = np.concatenate(ground_parts)
    lon, lat = analysis_to_lonlat_array(points[:, 0], points[:, 1])
    return _Symbols(counts, symbol_frame(lon, lat, np.concatenate(kind_parts)))


def _share(ratio: Ratio) -> tuple[float, float, float]:
    """0–1 → 0–100, 소수 1자리."""
    value, low, high = (round(min(max(v, 0.0), 1.0) * 100, 1) + 0.0 for v in ratio)
    return value, low, high


def _agreement(item: Agreement) -> OldmapAgreement:
    return OldmapAgreement(
        cells=item.cells, matched=item.matched, share=_share(item.share), kappa=round(item.kappa, 3)
    )


def _test(test: CellTest) -> OldmapTest:
    return OldmapTest(
        sure=_agreement(test.sure),
        known=_agreement(test.known),
        terrain_only=_share(test.terrain_only),
        most_common=_share(test.most_common),
        unread=test.unread,
        matrix=test.matrix,
        levels=tuple(
            OldmapLevel.model_validate(
                {
                    "level": row.level,
                    "name": texts.LEVEL_NAMES[row.level - 1],
                    "cells": row.cells,
                    "matched": row.matched,
                }
            )
            for row in test.levels
        ),
    )


def _sample(sample: CitySample) -> OldmapSample:
    return OldmapSample(
        cells=sample.cells,
        read=sample.read,
        ambiguous=sample.ambiguous,
        old=tuple(
            OldmapOld.model_validate(
                {"class": name, "cells": row.cells, "share": _share(row.share)}
            )
            for name, row in zip(CLASSES, sample.old, strict=True)
        ),
        now=tuple(
            OldmapNow.model_validate(
                {
                    "class": name,
                    "cells": row.cells,
                    "to": tuple(
                        OldmapTo(
                            cover=cover, cells=count, share=None if ratio is None else _share(ratio)
                        )
                        for cover, (count, ratio) in zip(COVERS, row.to, strict=True)
                    ),
                }
            )
            for name, row in zip(CLASSES, sample.now, strict=True)
        ),
    )


def _symbol_entries(
    scores: Sequence[SymbolScore], city: _Symbols, display: Display
) -> tuple[OldmapSymbol, ...]:
    entries = []
    for kind, score, count in zip(KINDS, scores, city.counts, strict=True):
        enough = score.labels >= MIN_SYMBOL_LABELS
        entries.append(
            OldmapSymbol(
                id=kind,
                name=texts.SYMBOL_NAMES[kind],
                count=int(count),
                shown=kind in display.shown_symbols,
                labels=score.labels,
                found=score.found,
                matched=score.matched,
                precision=_share(score.precision) if enough else None,
                recall=_share(score.recall) if enough else None,
            )
        )
    return tuple(entries)


def _notes(random_cells: int, display: Display) -> tuple[str, ...]:
    notes = texts.notes(random_cells)
    if display.often_wrong:
        names = ", ".join(texts.CLASS_NAMES[c] for c in display.often_wrong)
        notes += (texts.OFTEN_WRONG_NOTE.format(names=names),)
    return notes


def _replace_outputs(folder: Path, tiles: Mapping[str, bytes], document: OldmapDocument) -> None:
    """임시 이름으로 모두 쓴 뒤 옛 문서를 지우고 타일을 바꾸며, 문서를 마지막에 놓는다.

    중간에 끊기면 '아직 만들지 않음'이 되며, 새 타일과 옛 문서가 섞이지 않는다.
    """
    folder.mkdir(parents=True, exist_ok=True)
    text = document.model_dump_json(indent=2, by_alias=True) + "\n"
    contents = {**tiles, DOCUMENT_NAME: text.encode("utf-8")}
    parts = {name: folder / f"{name}.part" for name in contents}
    try:
        for name, content in contents.items():
            parts[name].write_bytes(content)
        (folder / DOCUMENT_NAME).unlink(missing_ok=True)
        for name, part in parts.items():
            part.replace(folder / name)
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)


def build_oldmap(
    data_dir: Path,
    *,
    sheets: Sequence[Sheet] = SHEETS,
    assets: Assets | None = None,
    settings: ReadSettings = DEFAULT_SETTINGS,
    jobs: int = 1,
    now: datetime | None = None,
    report: Report = lambda _: None,
) -> OldmapDocument:
    """`data_dir`의 원본 지도·자동 위치 맞춤·분석 격자로 `data/oldmap/`을 만든다.

    입력이 없거나 만들 수 없으면 `OldmapError` 또는 `HistmapError`이고 이전 결과는 그대로다.
    """
    report("자료 파일과 입력을 확인합니다.")
    assets = assets if assets is not None else load_assets()
    labels = assets.labels
    if not {w.sheet for w in labels.windows} <= {s.sheet_id for s in sheets}:
        raise OldmapError("라벨의 시험 창이 있는 도엽이 빠졌습니다.")
    _, paths = originals(data_dir, tuple(sheets))
    trial = load_trial(data_dir, sheets)
    attribution = _attribution(data_dir)
    cells = load_cells(data_dir)
    test_rows = label_rows(cells, tuple(c.cell_id for c in labels.test_cells))
    random_cells = (*labels.test_cells, *labels.train_cells)
    random_rows = label_rows(cells, tuple(c.cell_id for c in random_cells))
    sheet, pixel = place_cells(sheets, trial, cells.lon, cells.lat)
    inside = sheet >= 0
    if not inside[random_rows].all():
        raise OldmapError(
            "라벨의 칸 가운데 옛 지도가 없는 곳이 있습니다. 라벨을 만들 때와 위치 맞춤이 다릅니다."
        )

    report(f"도엽 {len(sheets)}장을 읽습니다(작업 {jobs}개).")

    def progress(number: int, done: int, total: int) -> None:
        if done % _PROGRESS_EVERY == 0 or done == total:
            report(f"  {sheets[number].name_ko} 도엽 {done}/{total} 조각")

    requests = [
        SheetRequest(path, item, pixel[sheet == number])
        for number, (item, path) in enumerate(zip(sheets, paths, strict=True))
    ]
    reads = read_sheets(requests, assets.weights, settings, jobs, progress)

    report(f"칸 {int(inside.sum()):,}곳의 땅 쓰임을 읽고 지금과 견줍니다.")
    matrix = _feature_rows(assets, cells, sheet, pixel, reads)
    final = classify_cells(assets.classifier, matrix, cells.easting, cells.northing, inside)
    classes, levels = classes_and_levels(final, assets.classifier.levels)
    covers = now_covers(cells.fractions)
    result = _Map(np.flatnonzero(inside), classes, levels, covers, change_codes(classes, covers))

    found = {s.sheet_id: r.found for s, r in zip(sheets, reads, strict=True)}
    counted = symbol_counts(found, labels.windows, THRESHOLDS, labels.window_half_px)
    scores = {kind: symbol_score(counted[kind]) for kind in KINDS}
    test = cell_test(classes[test_rows], levels[test_rows], labels.test_cells, labels.train_cells)
    sample = city_sample(random_cells, covers[random_rows])
    display = decide(test, scores)
    check_publishable(display)
    symbols = _city_symbols(sheets, reads, trial, cells, display)

    report("타일을 만들고 다시 읽어 확인합니다.")
    rows = result.rows
    # GDAL은 타일을 만드는 곳에 임시 SQLite를 쓴다. 데이터 폴더가 느린 드라이브여도 되게 시스템
    # 임시 폴더에서 만들고, 완성한 내용만 옮긴다(mapdata/build.py와 같다).
    with tempfile.TemporaryDirectory(prefix="chigis-oldmap-") as scratch:
        work = Path(scratch)
        land: TileOutput = land_tiles(
            work,
            LAND_TILES_NAME,
            land_frame(
                cells.easting[rows],
                cells.northing[rows],
                result.classes[rows],
                result.levels[rows],
                result.now[rows],
                result.change[rows],
            ),
            mercator(cells.lon[rows], cells.lat[rows]),
        )
        points = symbol_tiles(work, SYMBOL_TILES_NAME, symbols.frame)

    class_cells = np.bincount(result.classes[rows], minlength=len(CLASSES))
    change_cells = np.bincount(result.change[rows][result.levels[rows] == 3], minlength=5)
    document = OldmapDocument(
        schema_version=1,
        created_at=(now or datetime.now(UTC)).replace(microsecond=0),
        title=texts.TITLE,
        cell_m=DEFAULT_CELL_SIZE,
        levels=assets.classifier.levels,
        classes=tuple(
            OldmapClass(
                id=name,
                name=texts.CLASS_NAMES[name],
                legend=texts.CLASS_LEGENDS[name],
                cells=int(count),
                few_tests=name in display.few_tests,
            )
            for name, count in zip(CLASSES, class_cells, strict=True)
        ),
        symbols=_symbol_entries([scores[k] for k in KINDS], symbols, display),
        test=_test(test),
        sample=_sample(sample),
        covers=tuple(OldmapCover(id=c, name=texts.COVER_NAMES[c]) for c in COVERS),
        changes=tuple(
            OldmapChange.model_validate({"id": i, "name": name, "cells": int(change_cells[i])})
            for i, name in enumerate(texts.CHANGE_NAMES)
        ),
        land_tiles=land.entry,
        symbol_tiles=points.entry,
        labels=OldmapLabelSource(
            reader="ai",
            expert_review=False,
            train_cells=labels.training_cells,
            test_cells=len(labels.test_cells),
            test_windows=len(labels.windows),
            random_cells=len(random_cells),
        ),
        model=OldmapModel(
            name=MODEL_NAME,
            parameters=assets.parameters,
            weights_sha256=assets.weights_sha256,
            classifier_sha256=assets.classifier_sha256,
        ),
        notes=_notes(len(random_cells), display),
        attribution=attribution,
        license=texts.LICENSE,
    )
    _replace_outputs(
        data_dir / DIRNAME,
        {LAND_TILES_NAME: land.content, SYMBOL_TILES_NAME: points.content},
        document,
    )
    return document
