"""연도별 변화 시험의 인공 세계: `chigis build`로 만든 작은 분석과 지어낸 시가지 자료.

지형·하천은 `tests.geo.synthetic`, 유산의 자리는 `tests.risk.synthetic`의 것이고 지정 해는 기준
해의 경계를 모두 지나도록 차례로 정했다. 시가지 값은 무작위다. 어느 것도 실제 자료가 아니다.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import rasterio
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.transform import from_origin

from chigis.catalog.store import raw_dir
from chigis.pipeline import run_build
from chigis.risk.analysis import RiskOptions
from chigis.risk.inputs import SOURCE_IDS
from tests.geo import synthetic as geo_syn
from tests.risk import synthetic as risk_syn
from tests.terrain.support import catalog_record, record_raw, write_catalog

COUNTS = {"tomb": 34, "buddhist": 6, "fortress": 3, "living": 30}
FAST = RiskOptions(uncertainty_runs=5, jobs=1)
# 유산마다 차례로 도는 지정 해. 기준 해의 그해와 다음 해가 모두 있다.
DESIGNATION_YEARS = (
    1963, 1965, 1966, 1975, 1976, 1985, 1986, 1995, 1996, 2005, 2006, 2015, 2016, 2026,
)  # fmt: skip
SETTLEMENT_ID = "dlr_wsf_evolution"
SETTLEMENT_VALUES = (0, 0, 0, 1985, 1990, 1995, 2000, 2005, 2010, 2015)
STEP = 0.00027
SOURCE_TITLE = "시험용 경계"
SOURCE_ATTRIBUTION = "출처: 시험용 기관"
_TO_LONLAT = Transformer.from_crs(5179, 4326, always_xy=True)


@dataclass(frozen=True)
class Settlement:
    """지어낸 시가지 원본(EPSG:4326). `values[0, 0]`이 북서쪽 화소다."""

    values: NDArray[np.int32]
    west: float
    north: float
    step: float = STEP

    def at(self, easting: NDArray[np.float64], northing: NDArray[np.float64]) -> NDArray[np.int32]:
        """EPSG:5179 자리를 담은 원본 화소의 값(최근접 변환의 값)."""
        lon, lat = _TO_LONLAT.transform(easting, northing)
        cols = np.floor((lon - self.west) / self.step).astype(np.int64)
        rows = np.floor((self.north - lat) / self.step).astype(np.int64)
        return np.asarray(self.values[rows, cols], dtype=np.int32)


def settlement_around(
    bounds: tuple[float, float, float, float], *, seed: int = 5, margin: float = 0.002
) -> Settlement:
    """(서, 남, 동, 북, EPSG:5179) 범위를 넉넉히 덮는 무작위 시가지."""
    west_e, south_n, east_e, north_n = bounds
    lon, lat = _TO_LONLAT.transform(
        [west_e, east_e, west_e, east_e], [south_n, south_n, north_n, north_n]
    )
    west, north = min(lon) - margin, max(lat) + margin
    width = int(np.ceil((max(lon) + margin - west) / STEP))
    height = int(np.ceil((north - (min(lat) - margin)) / STEP))
    values = np.random.default_rng(seed).choice(SETTLEMENT_VALUES, (height, width))
    return Settlement(values.astype(np.int32), west, north)


def write_settlement(
    data_dir: Path, settlement: Settlement, *, crs: str = "EPSG:4326", dtype: str = "int32"
) -> Path:
    """`data/raw/dlr_wsf_evolution/settlement.tif`와 받은 기록."""
    folder = raw_dir(data_dir, SETTLEMENT_ID)
    folder.mkdir(parents=True, exist_ok=True)
    height, width = settlement.values.shape
    with rasterio.open(
        folder / "settlement.tif",
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype=dtype,
        crs=crs,
        transform=from_origin(settlement.west, settlement.north, settlement.step, settlement.step),
    ) as dataset:
        dataset.write(settlement.values.astype(dtype), 1)
    record_raw(data_dir, SETTLEMENT_ID, "settlement.tif")
    return folder / "settlement.tif"


def write_sources(data_dir: Path) -> None:
    """결과의 `sources`에 적을 자료 목록 항목."""
    write_catalog(
        data_dir,
        [
            catalog_record(dataset, SOURCE_TITLE, [SOURCE_ATTRIBUTION])
            for dataset in (*SOURCE_IDS, SETTLEMENT_ID)
        ],
    )


@dataclass(frozen=True)
class Heritage:
    code: str
    kind: str
    name: str
    year: int
    corner: tuple[int, int]
    """유산 구역(격자 한 칸)의 왼쪽 아래 모서리(EPSG:5179)."""


@dataclass(frozen=True)
class World:
    data_dir: Path
    heritage: tuple[Heritage, ...]
    settlement: Settlement


def make_world(data_dir: Path) -> World:
    """분석(`chigis build`)까지 끝난 자료 폴더와 시가지·자료 목록."""
    raw = geo_syn.make_raw_dir(data_dir / "raw").root
    zones, attributes = risk_syn.layout(COUNTS, width=20, height=10)
    kinds = [kind for kind, count in COUNTS.items() for _ in range(count)]
    heritage, named = [], []
    for number, (zone, kind) in enumerate(zip(zones, kinds, strict=True)):
        year = DESIGNATION_YEARS[number % len(DESIGNATION_YEARS)]
        name = f"시험용 유산 S{number % 9 + 1}"
        attributes[zone.code] |= {"designated_on": f"{year}-06-01", "name": name}
        named.append(replace(zone, name=name))
        west, south, _, _ = zone.geometry.bounds
        heritage.append(Heritage(zone.code, kind, name, year, (int(west), int(south))))
    risk_syn.write_boundary(raw / "khs_designated_boundary" / "boundary.gpkg", named)
    risk_syn.write_attributes(raw / "khs_heritage_attributes" / "attributes.json", attributes)
    run_build(data_dir, FAST, lambda line: None)
    table = pq.read_table(data_dir / "build" / "features.parquet", columns=["easting", "northing"])
    easting = table.column("easting").to_numpy()
    northing = table.column("northing").to_numpy()
    settlement = settlement_around(
        (
            float(easting.min()),
            float(northing.min()),
            float(easting.max() + 100),
            float(northing.max() + 100),
        )
    )
    write_settlement(data_dir, settlement)
    write_sources(data_dir)
    return World(data_dir, tuple(heritage), settlement)


def settled_pixels(
    settlement: Settlement,
    easting: NDArray[np.int64],
    northing: NDArray[np.int64],
    until: int,
) -> NDArray[np.int64]:
    """격자마다 10m 화소 가운데 100곳을 따로 변환해 `until`년까지 시가지인 곳을 센다."""
    offsets = np.arange(10) * 10.0 + 5.0
    across, up = np.meshgrid(offsets, offsets)
    values = settlement.at(
        easting[:, None] + across.ravel()[None, :], northing[:, None] + up.ravel()[None, :]
    )
    return ((values >= 1985) & (values <= until)).sum(axis=1)


def read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
