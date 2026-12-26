"""`python -m chigis.georef`의 계산: 원본 도엽·표고 자료·분석 격자 → `data/georef/`의 두 파일.

입력을 확인하고 모두 계산한 뒤에 바꿔 넣는다. 바꿀 때는 georef.json을 먼저 지우고 타일을 바꾼 다음
georef.json을 마지막에 쓴다. 같은 입력이면 바이트까지 같다. 결과는 위험도 계산에 쓰지 않는다.
"""

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.catalog.manifest import (
    MANIFEST_FILENAME,
    ManifestError,
    changed_files,
    read_manifest,
)
from chigis.catalog.store import raw_dir
from chigis.geo.features import DEM_DATASET
from chigis.georef import corners, texts
from chigis.georef.control import ControlPoints, control_points
from chigis.georef.error_map import CELL_M, REACH_M, ErrorCell, error_cells
from chigis.georef.evaluate import (
    CrossValidation,
    Stats,
    cross_validate,
    pooled_stats,
    sheet_stats,
    smallest_median,
)
from chigis.georef.field import DemError, DemSurface, dem_field, map_field, read_dem
from chigis.georef.match import match_windows
from chigis.georef.result import (
    DIRNAME,
    DOCUMENT_NAME,
    TILES_NAME,
    GeorefCell,
    GeorefChange,
    GeorefCompared,
    GeorefDocument,
    GeorefErrorMap,
    GeorefErrors,
    GeorefPoint,
    GeorefSettingsOut,
    GeorefSheet,
    GeorefSummit,
    GeorefTransform,
    GeorefTrial,
    GeorefVerification,
    Outline,
    meters,
    stats_out,
)
from chigis.georef.settings import SETTINGS, GeorefSettings
from chigis.georef.summits import SUMMITS, Summit
from chigis.georef.tiles import draw_tiles, mover, shift_grid
from chigis.georef.transforms import (
    FITTED,
    NAMES,
    TRANSFORMS,
    FitError,
    InverseError,
    Mapping,
    TransformId,
    fit,
)
from chigis.georef.verify import Compared, SummitErrors, Verdict, measure, verify
from chigis.histmap import pmtiles
from chigis.histmap.build import (
    WEBP_QUALITY,
    Area,
    drawn_bounds,
    load_area,
    load_gray,
    originals,
    pyramid,
)
from chigis.histmap.mask import to_mercator, visible_region
from chigis.histmap.render import MAX_ZOOM, MIN_ZOOM, TILE_SIZE, Gray
from chigis.histmap.result import TileFile
from chigis.histmap.sheets import SHEETS, Sheet

FloatArray = NDArray[np.float64]
Report = Callable[[str], None]

_DEM_NAME: Final = "dem.tif"
_DEM_HINT: Final = f"backend 폴더에서 `uv run chigis fetch --only {DEM_DATASET}`으로 받으세요."


class GeorefError(Exception):
    """만들 수 없는 이유. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어다."""


def dem_file(data_dir: Path) -> Path:
    """수집 기록과 같은 표고 자료의 경로. 없거나 받은 뒤 바뀌었으면 `GeorefError`."""
    folder = raw_dir(data_dir, DEM_DATASET)
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as error:
        raise GeorefError(f"표고 자료의 수집 기록을 읽을 수 없습니다: {error}") from error
    path = folder / _DEM_NAME
    if manifest is None or not path.is_file():
        raise GeorefError(f"표고 자료가 없습니다. {_DEM_HINT}")
    recorded = {entry.path for entry in manifest.files}
    if _DEM_NAME not in recorded or changed_files(manifest, folder):
        raise GeorefError(f"표고 자료가 수집 기록과 다릅니다. {_DEM_HINT}(`--force`)")
    return path


@dataclass(frozen=True, eq=False)
class _SheetWork:
    """한 도엽의 자동 기준점과 쓸 수 있는 점의 교차검증."""

    sheet: Sheet
    points: ControlPoints
    pixels: FloatArray
    """쓸 수 있는 점의 화소."""
    target: FloatArray
    """쓸 수 있는 점의 맞춘 자리(m)."""
    validation: CrossValidation


def _match_sheet(
    sheet: Sheet, order: int, gray: Gray, dem: DemSurface, settings: GeorefSettings
) -> ControlPoints:
    old = map_field(gray, settings)
    new = dem_field(dem, sheet, old.shape, settings)
    return control_points(sheet, order, match_windows(sheet, old, new, settings), settings)


def _cross_validated(sheet: Sheet, points: ControlPoints, settings: GeorefSettings) -> _SheetWork:
    used = points.used
    pixels = points.pixels[used]
    current = corners.to_ground(sheet, pixels) if used.any() else np.empty((0, 2))
    target = corners.ground_of_lonlat(points.target[used]) if used.any() else np.empty((0, 2))
    validation = cross_validate(pixels, current, target, settings)
    return _SheetWork(sheet, points, pixels, target, validation)


def _matched(
    data_dir: Path,
    sheets: Sequence[Sheet],
    paths: Sequence[Path],
    dem: DemSurface,
    settings: GeorefSettings,
    report: Report,
) -> tuple[list[Gray], list[_SheetWork]]:
    images: list[Gray] = []
    work: list[_SheetWork] = []
    for order, (sheet, path) in enumerate(zip(sheets, paths, strict=True), start=1):
        report(f"{sheet.name_ko} 도엽의 창을 맞춥니다.")
        gray = load_gray(path, sheet)
        points = _match_sheet(sheet, order, gray, dem, settings)
        report(f"  창 {len(points.ids):,}개, 쓸 수 있는 기준점 {int(points.used.sum()):,}곳")
        images.append(gray)
        work.append(_cross_validated(sheet, points, settings))
    return images, work


def _choose_trial(overall: dict[TransformId, Stats | None]) -> TransformId:
    trial = smallest_median(overall, FITTED)
    if trial is None:
        raise GeorefError(
            "교차검증으로 잴 수 있는 변환이 없습니다. 도엽마다 쓸 수 있는 기준점이 "
            "12곳보다 많아야 합니다."
        )
    return trial


def _trial_mappings(work: Sequence[_SheetWork], trial: TransformId) -> dict[str, Mapping]:
    """도엽마다 쓸 수 있는 기준점 전부로 맞춘 시험판."""
    mappings: dict[str, Mapping] = {}
    for item in work:
        try:
            mappings[item.sheet.sheet_id] = fit(trial, item.pixels, item.target)
        except FitError as error:
            raise GeorefError(
                f"{item.sheet.name_ko} 도엽의 시험판({NAMES[trial]})을 만들 수 없습니다: {error}"
            ) from error
    return mappings


def _error_cells(area: Area, work: Sequence[_SheetWork], trial: TransformId) -> list[ErrorCell]:
    """교차검증에서 잰 점(지금 방식과 시험판이 같은 점)을 합쳐 1km 칸에 편다."""
    positions, now, moved = [], [], []
    for item in work:
        here = item.validation.evaluated
        positions.append(item.target[here])
        now.append(np.linalg.norm(item.validation.residuals["corners"][here], axis=1))
        moved.append(np.linalg.norm(item.validation.residuals[trial][here], axis=1))
    return error_cells(
        area.city,
        [item.sheet for item in work],
        np.concatenate(positions),
        np.concatenate(now),
        np.concatenate(moved),
    )


@dataclass(frozen=True, eq=False)
class _Tiles:
    content: bytes
    entry: TileFile


def _trial_tiles(
    area: Area,
    work: Sequence[_SheetWork],
    images: Sequence[Gray],
    mappings: dict[str, Mapping],
    quality: int,
    report: Report,
) -> _Tiles:
    sheets = [item.sheet for item in work]
    try:
        grids = [shift_grid(sheet, mappings[sheet.sheet_id]) for sheet in sheets]
    except InverseError as error:
        raise GeorefError(f"시험판의 타일을 만들 수 없습니다: {error}") from error
    visible = to_mercator(
        visible_region(
            area.city,
            area.land_easting,
            area.land_northing,
            area.excluded_easting,
            area.excluded_northing,
        )
    )
    leaves = draw_tiles(visible, sheets, images, mover(sheets, grids), report)
    if not leaves:
        raise GeorefError("그릴 곳이 없습니다. 도엽이 시 경계와 겹치지 않습니다.")
    bounds = drawn_bounds(leaves, MAX_ZOOM)
    encoded = pyramid(leaves, quality, report)
    metadata = {"name": texts.TILES_TITLE, "attribution": ", ".join(texts.ATTRIBUTION)}
    content = pmtiles.pack(encoded, bounds=bounds, metadata=metadata)
    entry = TileFile(
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
        count=len(encoded),
        min_zoom=MIN_ZOOM,
        max_zoom=MAX_ZOOM,
        tile_size=TILE_SIZE,
        bounds=bounds,
    )
    return _Tiles(content, entry)


def _outline(sheet: Sheet) -> Outline:
    """도곽 네 모서리의 지금 방식 경위도: 서북, 동북, 동남, 서남."""
    pixels = np.array(
        [sheet.top_left, sheet.top_right, sheet.bottom_right, sheet.bottom_left], dtype=np.float64
    )
    north_west, north_east, south_east, south_west = _lonlat_list(corners.to_lonlat(sheet, pixels))
    return north_west, north_east, south_east, south_west


def _lonlat_list(lonlat: FloatArray) -> tuple[tuple[float, float], ...]:
    return tuple((round(float(x), 7), round(float(y), 7)) for x, y in lonlat)


def _sheet_entries(work: Sequence[_SheetWork]) -> tuple[GeorefSheet, ...]:
    return tuple(
        GeorefSheet(
            id=item.sheet.sheet_id,
            name=item.sheet.name,
            name_ko=item.sheet.name_ko,
            windows=len(item.points.ids),
            used=int(item.points.used.sum()),
            outline=_outline(item.sheet),
        )
        for item in work
    )


def _residuals(item: _SheetWork, trial: TransformId) -> FloatArray:
    """모든 창(N, 2): 쓰는 점은 시험판의 교차검증 어긋남, 나머지는 NaN."""
    full = np.full((len(item.points.ids), 2), np.nan)
    full[item.points.used] = item.validation.residuals[trial]
    return full


def _point_entries(work: Sequence[_SheetWork], trial: TransformId) -> tuple[GeorefPoint, ...]:
    entries = []
    for item in work:
        points = item.points
        for number, (identifier, residual) in enumerate(
            zip(points.ids, _residuals(item, trial), strict=True)
        ):
            x, y = points.pixels[number]
            old, target = points.old[number], points.target[number]
            entries.append(
                GeorefPoint(
                    id=identifier,
                    sheet=points.sheet_id,
                    pixel=(float(x), float(y)),
                    old=(float(old[0]), float(old[1])),
                    target=(float(target[0]), float(target[1])),
                    contrast=float(points.contrast[number]),
                    used=points.reasons[number] is None,
                    reason=points.reasons[number],
                    residual=(
                        None
                        if np.isnan(residual).any()
                        else (meters(residual[0]), meters(residual[1]))
                    ),
                )
            )
    return tuple(entries)


def _transform_entries(
    work: Sequence[_SheetWork], overall: dict[TransformId, Stats | None]
) -> tuple[GeorefTransform, ...]:
    return tuple(
        GeorefTransform(
            id=kind,
            name=NAMES[kind],
            overall=stats_out(overall[kind]),
            sheets={
                item.sheet.sheet_id: stats_out(sheet_stats(item.validation, kind)) for item in work
            },
        )
        for kind in TRANSFORMS
    )


def _compared(entry: Compared) -> GeorefCompared:
    return GeorefCompared(
        points=entry.points,
        blocks=entry.blocks,
        now=GeorefErrors(
            median_m=meters(entry.now.median_m),
            p90_m=meters(entry.now.p90_m),
            mean_m=meters(entry.now.mean_m),
        ),
        trial=GeorefErrors(
            median_m=meters(entry.trial.median_m),
            p90_m=meters(entry.trial.p90_m),
            mean_m=meters(entry.trial.mean_m),
        ),
        change=GeorefChange(
            mean_m=meters(entry.change.mean_m),
            low_m=meters(entry.change.low_m),
            high_m=meters(entry.change.high_m),
        ),
    )


def _verification(verdict: Verdict) -> GeorefVerification:
    return GeorefVerification(
        clear=_compared(verdict.clear),
        all=_compared(verdict.all),
        better=verdict.better,
        statement=verdict.statement,
        note=verdict.note,
    )


def _summit_entries(summits: Sequence[Summit], errors: SummitErrors) -> tuple[GeorefSummit, ...]:
    old, target = _lonlat_list(errors.old), _lonlat_list(errors.target)
    return tuple(
        GeorefSummit(
            sheet=summit.sheet_id,
            printed_m=summit.printed_m,
            old=old[number],
            target=target[number],
            clear=summit.clear,
            now_m=meters(errors.now_m[number]),
            trial_m=meters(errors.trial_m[number]),
        )
        for number, summit in enumerate(summits)
    )


def _settings_entry(settings: GeorefSettings) -> GeorefSettingsOut:
    return GeorefSettingsOut(
        window_m=meters(settings.window_m),
        step_m=meters(settings.step_m),
        search_m=meters(settings.search_m),
        min_contrast=settings.min_contrast,
        min_ratio=settings.min_ratio,
        block_px=settings.block_px,
        exclusion_px=settings.exclusion_px,
    )


def _error_map(cells: Sequence[ErrorCell]) -> GeorefErrorMap:
    return GeorefErrorMap(
        cell_m=CELL_M,
        unknown_beyond_m=REACH_M,
        cells=tuple(
            GeorefCell(corners=cell.corners, now_m=cell.now_m, trial_m=cell.trial_m)
            for cell in cells
        ),
    )


def _replace_outputs(folder: Path, content: bytes, document: GeorefDocument) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    tiles_part = folder / f"{TILES_NAME}.part"
    document_part = folder / f"{DOCUMENT_NAME}.part"
    try:
        tiles_part.write_bytes(content)
        document_part.write_bytes((document.model_dump_json(indent=2) + "\n").encode("utf-8"))
        (folder / DOCUMENT_NAME).unlink(missing_ok=True)
        tiles_part.replace(folder / TILES_NAME)
        document_part.replace(folder / DOCUMENT_NAME)
    finally:
        tiles_part.unlink(missing_ok=True)
        document_part.unlink(missing_ok=True)


def build_georef(
    data_dir: Path,
    *,
    sheets: Sequence[Sheet] = SHEETS,
    summits: Sequence[Summit] = SUMMITS,
    settings: GeorefSettings = SETTINGS,
    quality: int = WEBP_QUALITY,
    report: Report = lambda _: None,
) -> GeorefDocument:
    """`data_dir`의 원본·표고·분석 격자로 `data/georef/`를 만든다.

    입력이 없거나 만들 수 없으면 `GeorefError` 또는 `HistmapError`이고 이전 결과는 그대로다.
    """
    _, paths = originals(data_dir, tuple(sheets))
    dem_path = dem_file(data_dir)
    area = load_area(data_dir)
    if not any(summit.clear for summit in summits):
        raise GeorefError("확인 지점이 없습니다.")
    try:
        dem = read_dem(dem_path, settings)
    except DemError as error:
        raise GeorefError(str(error)) from error
    images, work = _matched(data_dir, sheets, paths, dem, settings, report)
    validations = [item.validation for item in work]
    overall = {kind: pooled_stats(validations, kind) for kind in TRANSFORMS}
    trial = _choose_trial(overall)
    mappings = _trial_mappings(work, trial)
    errors = measure(sheets, summits, mappings)
    verdict = verify(errors, settings.block_px)
    cells = _error_cells(area, work, trial)
    tiles = _trial_tiles(area, work, images, mappings, quality, report)
    document = GeorefDocument(
        schema_version=1,
        title=texts.TITLE,
        settings=_settings_entry(settings),
        sheets=_sheet_entries(work),
        points=_point_entries(work, trial),
        transforms=_transform_entries(work, overall),
        trial=GeorefTrial(transform=trial, name=NAMES[trial]),
        verification=_verification(verdict),
        summits=_summit_entries(summits, errors),
        error_map=_error_map(cells),
        tiles=tiles.entry,
        notes=texts.NOTES,
        attribution=texts.ATTRIBUTION,
        license=texts.LICENSE,
    )
    _replace_outputs(data_dir / DIRNAME, tiles.content, document)
    return document
