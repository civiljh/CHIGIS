"""시험용 data 폴더. 도형·코드·지정 종목·설명문은 모두 지어낸 것이며 실제 자료가 아니다.

이름 찾기를 시험하려고 인물·절·문헌은 사전의 실제 이름을 쓴다. 유산 이름은 지어낸 것이지만
`전홍유후설총묘`는 실제 유산 이름이다(사전의 `heritage_names`를 시험한다). 그 위치·지정 종목·코드는
지어낸 것이다.

코드 9…1–6의 도형은 EPSG:5179에 놓은 정사각형이다(`shapes.square`).

- 1 ⊃ 2(지정구역 안), 3은 보호구역만 있고 1에서 50m, 4는 1에서 190m
- 5와 6은 멀리 떨어져 있다. 5는 설명문이 비어 있고 이름만으로 이어지며, 6은 아무것도 없다
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
from shapely.geometry import MultiPolygon

from tests.graph.shapes import square

ANALYSIS_ID = "R1-0000000000"


@dataclass(frozen=True)
class FakeSite:
    code: str
    name: str
    description: str
    designated: MultiPolygon | None = None
    protection: MultiPolygon | None = None
    designation: str = "시험지정"
    type: str | None = None
    era: str | None = None
    relocated: bool = False


def code(number: int) -> str:
    return f"9000000000000000{number}"


SITES = (
    FakeSite(
        code(1),
        "경주 분황사 시험탑",
        "신라 선덕여왕 3년(634)에 지었다고 적었다.<br/>삼국유사에는 원효가 머물렀다고 한다.",
        designated=square(0, 0, 100),
        type="buddhist",
        era="신라",
    ),
    FakeSite(
        code(2),
        "경주 시험 석불",
        "선덕여왕 때의 것이다. 원효대사의 이야기가 있다.",
        designated=square(10, 10, 20),
        type="buddhist",
        relocated=True,
    ),
    FakeSite(
        code(3),
        "경주 시험 절터",
        "삼국유사에 이 절의 이야기가 있다. 경덕왕 10년(751) 김대성이 지었다.",
        protection=square(150, 0, 50),
    ),
    FakeSite(
        code(4),
        "경주 감은사지 시험터",
        "1545년(중종 1년) 옮겼다.\n선덕왕 때의 일이라 한다.",
        designated=square(300, 0, 50),
        protection=square(290, -10, 70),
    ),
    FakeSite(code(5), "전홍유후설총묘", "", designated=square(5000, 0, 50), type="tomb"),
    FakeSite(
        code(6),
        "경주 시험 고분",
        "<b>이름 없는 무덤이다.</b>",
        designated=square(6000, 0, 10),
        type="tomb",
    ),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_context(path: Path, sites: tuple[FakeSite, ...]) -> None:
    rows: list[dict[str, object]] = []
    geometries: list[MultiPolygon] = []
    for site in sites:
        for kind, geometry in (("designated", site.designated), ("protection", site.protection)):
            if geometry is None:
                continue
            rows.append(
                {
                    "heritage_code": site.code,
                    "name": site.name,
                    "designation_name": site.designation,
                    "zone_kind": kind,
                    "type": site.type,
                    "era": site.era,
                }
            )
            geometries.append(geometry)
    frame = gpd.GeoDataFrame(rows, geometry=geometries, crs="EPSG:5179")
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_file(path, driver="GPKG", layer="heritage", engine="pyogrio")


def write_data(data_dir: Path, sites: tuple[FakeSite, ...] = SITES) -> Path:
    """`data/build`(context.gpkg, manifest.json)와 `data/raw`(속성, 상세 응답)를 만든다."""
    raw = data_dir / "raw" / "khs_heritage_attributes"
    (raw / "detail").mkdir(parents=True, exist_ok=True)
    for site in sites:
        xml = f"<result><item><content><![CDATA[{site.description}]]></content></item></result>"
        (raw / "detail" / f"{site.code}.xml").write_text(xml, encoding="utf-8")
    attributes = {s.code: {"name": s.name, "relocated": s.relocated} for s in sites}
    (raw / "attributes.json").write_text(
        json.dumps(attributes, ensure_ascii=False), encoding="utf-8"
    )
    context = data_dir / "build" / "context.gpkg"
    _write_context(context, sites)
    manifest = {
        "analysis_id": ANALYSIS_ID,
        "inputs": {
            "khs_heritage_attributes": {
                "files": {"attributes.json": _sha256(raw / "attributes.json")}
            }
        },
        "outputs": {"context.gpkg": {"sha256": _sha256(context)}},
    }
    (data_dir / "build" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return data_dir
