"""받아 둔 실제 원본 지도와 표고 자료로 창 몇 개만 맞춰 값의 종류와 범위를 확인한다.

자료가 없으면 건너뛴다. 결과가 좋은지는 여기서 보지 않는다. 확인 지점의 판정은
`python -m chigis.georef`의 결과로만 한다.
"""

from pathlib import Path

import numpy as np
import pytest

from chigis.georef import match
from chigis.georef.control import control_points
from chigis.georef.field import dem_field, map_field, read_dem
from chigis.georef.result import GeorefStore
from chigis.georef.settings import SETTINGS
from chigis.histmap.build import load_gray
from chigis.histmap.fetch import image_name
from chigis.histmap.sheets import SHEETS
from chigis.histmap.texts import DATASET_ID
from tests.api.support import client_for
from tests.georef.parity import assert_fit_gives_the_table_of

pytestmark = pytest.mark.realdata

DATA = Path(__file__).resolve().parents[3] / "data"
RAW = DATA / "raw"
SHEET = SHEETS[0]


def test_a_few_windows_of_one_sheet_can_be_matched(monkeypatch: pytest.MonkeyPatch) -> None:
    picture = RAW / DATASET_ID / image_name(SHEET)
    elevation = RAW / "cop_dem_glo30" / "dem.tif"
    if not (picture.is_file() and elevation.is_file()):
        pytest.skip("받아 둔 원본 지도 또는 표고 자료(data/raw)가 없어 건너뜁니다.")
    origins = match.window_origins(SHEET, SETTINGS)[100:104]
    monkeypatch.setattr(match, "window_origins", lambda sheet, settings: origins)

    old = map_field(load_gray(picture, SHEET), SETTINGS)
    surface = read_dem(elevation, SETTINGS)
    new = dem_field(surface, SHEET, old.shape, SETTINGS)
    windows = match.match_windows(SHEET, old, new, SETTINGS)
    points = control_points(SHEET, 1, windows, SETTINGS)

    for field in (old, new):
        assert field.dtype == np.complex64
        assert np.isfinite(field).all()
        assert np.abs(field).max() <= 1.001
    assert old.shape == (SHEET.size[1] // SETTINGS.scale, SHEET.size[0] // SETTINGS.scale)
    reach = SETTINGS.scale * (SETTINGS.search + 1)
    assert len(windows) == 4
    for window in windows:
        assert abs(window.dx) <= reach
        assert abs(window.dy) <= reach
        assert np.isfinite(window.contrast)
    assert set(points.reasons) <= {None, "weak", "ambiguous", "outlier"}
    for lonlat in (points.old, points.target):
        assert np.all((lonlat[:, 0] > 128.9) & (lonlat[:, 0] < 129.6))
        assert np.all((lonlat[:, 1] > 35.6) & (lonlat[:, 1] < 36.1))


def test_the_built_result_agrees_with_the_fit_endpoint() -> None:
    document = GeorefStore(DATA).current()
    if document is None:
        pytest.skip("만들어 둔 결과(data/georef)가 없어 건너뜁니다.")

    assert_fit_gives_the_table_of(client_for(DATA), document)
