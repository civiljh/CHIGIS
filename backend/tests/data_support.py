"""수집 시험용 도우미.

만들어 쓰는 자료는 모두 시험용 가짜다. 이름에 "시험용"이 들어 있고, 유산 코드는 실제 번호와
겹치지 않는 9로 시작하는 관리번호를 쓴다. 실제 서버에는 접속하지 않는다.
"""

import hashlib
import io
import struct
import tempfile
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlsplit

import geopandas as gpd
import httpx
import pandas as pd
from shapely.geometry import MultiPolygon, box
from shapely.geometry.base import BaseGeometry

from chigis.catalog.manifest import Manifest, ManifestFile
from chigis.catalog.quality import QualityCheck
from chigis.ingest.context import FetchContext
from chigis.ingest.http import HostPolicy, PoliteClient

# 지시서가 정한 값을 구현에서 가져오지 않고 그대로 적어 계약을 고정한다.
LAYER_NAMES = (
    "국가지정유산",
    "시도지정유산",
    "국가등록문화유산",
    "시도등록문화유산",
    "국가지정유산보호구역",
    "시도지정유산보호구역",
)
BOUNDARY_HOST = "gis-heritage.go.kr"
KHS_HOST = "www.khs.go.kr"
FIXED_NOW = datetime(2026, 12, 19, 3, 0, 0, tzinfo=UTC)

# --- 시계와 서버 ---------------------------------------------------------------------------------


class FakeClock:
    """실제로 기다리지 않는 시계. sleep을 부르면 시각만 앞으로 간다."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class RecordingReporter:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warnings: list[str] = []

    def info(self, message: str) -> None:
        self.infos.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


@dataclass(frozen=True)
class Seen:
    """가짜 서버가 받은 요청 한 건. start와 end는 가짜 시계 기준이다."""

    url: str
    host: str
    path: str
    query: dict[str, str]
    raw_query: str
    start: float
    end: float
    user_agent: str | None

    @property
    def kind(self) -> str:
        if self.path.endswith("downloadFilesAll2.do"):
            # tab=2는 현상변경 허용기준 ZIP이다.
            return "criteria" if self.query.get("tab") == "2" else "boundary"
        if self.path.endswith("SearchKindOpenapiList.do"):
            return "list"
        if self.path.endswith("SearchKindOpenapiDt.do"):
            return "detail_en" if self.query.get("lang") == "en" else "detail"
        return "other"

    @property
    def code(self) -> str | None:
        if self.kind not in ("detail", "detail_en"):
            return None
        return self.query["ccbaKdcd"] + self.query["ccbaAsno"] + self.query["ccbaCtcd"]


RefusalStyle = Literal["429", "403", "connect", "read", "remote_protocol"]


class FakeKhs:
    """국가유산청 두 서버를 흉내 내는 가짜 서버. 요청을 기록하고 정해 둔 자료를 돌려준다."""

    def __init__(
        self,
        clock: FakeClock,
        *,
        boundary_zip: bytes | None = None,
        list_pages: Sequence[bytes] = (),
        details: Mapping[str, bytes] | None = None,
        latency: float = 0.2,
    ) -> None:
        self.clock = clock
        self.boundary_zip = boundary_zip
        self.criteria_zip: bytes | None = None
        self.list_pages = list(list_pages)
        self.details = dict(details or {})
        self.english: dict[str, bytes] = {}
        """`lang=en` 상세 응답(코드별)."""
        self.latency = latency
        self.seen: list[Seen] = []
        # 이 번호(1부터, 모든 종류의 요청을 센다)의 요청부터 거부한다.
        self.refuse_from: int | None = None
        self.refusal_style: RefusalStyle = "429"
        # 앞쪽 요청부터 차례로 쓰는 응답 상태. 5xx 재시도 시험에 쓴다.
        self.scripted_statuses: list[int] = []
        self.override: Callable[[httpx.Request], httpx.Response | None] | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        start = self.clock.now
        self.clock.now += self.latency
        url = request.url
        query = {key: values[0] for key, values in parse_qs(url.query.decode("ascii")).items()}
        self.seen.append(
            Seen(
                url=str(url),
                host=url.host,
                path=url.path,
                query=query,
                raw_query=url.query.decode("ascii"),
                start=start,
                end=self.clock.now,
                user_agent=request.headers.get("user-agent"),
            )
        )
        number = len(self.seen)
        if self.refuse_from is not None and number >= self.refuse_from:
            return self._refuse(request)
        if self.scripted_statuses:
            status = self.scripted_statuses.pop(0)
            if status != 200:
                return httpx.Response(status, content=b"")
        if self.override is not None and (response := self.override(request)) is not None:
            return response
        return self._route(request, query)

    def _refuse(self, request: httpx.Request) -> httpx.Response:
        match self.refusal_style:
            case "429":
                return httpx.Response(429, content=b"")
            case "403":
                return httpx.Response(403, content=b"")
            case "connect":
                raise httpx.ConnectError("시험용 연결 거부", request=request)
            case "read":
                raise httpx.ReadError("시험용 연결 끊김", request=request)
            case "remote_protocol":
                raise httpx.RemoteProtocolError("시험용 서버 연결 종료", request=request)

    def _route(self, request: httpx.Request, query: dict[str, str]) -> httpx.Response:
        path = request.url.path
        if request.url.host == BOUNDARY_HOST and path.endswith("downloadFilesAll2.do"):
            content = self.criteria_zip if query.get("tab") == "2" else self.boundary_zip
            assert content is not None, f"시험이 ZIP(tab={query.get('tab')})을 준비하지 않았습니다"
            return httpx.Response(
                200,
                content=content,
                headers={"Content-Type": "application/x-msdownload"},
            )
        if request.url.host == KHS_HOST and path.endswith("SearchKindOpenapiList.do"):
            page = int(query["pageIndex"])
            assert 1 <= page <= len(self.list_pages), f"준비하지 않은 목록 {page}쪽 요청"
            return httpx.Response(200, content=self.list_pages[page - 1])
        if request.url.host == KHS_HOST and path.endswith("SearchKindOpenapiDt.do"):
            code = query["ccbaKdcd"] + query["ccbaAsno"] + query["ccbaCtcd"]
            responses = self.english if query.get("lang") == "en" else self.details
            assert code in responses, f"준비하지 않은 상세 요청: {code}"
            return httpx.Response(200, content=responses[code])
        raise AssertionError(f"예상하지 못한 요청: {request.url}")

    def of_kind(self, kind: str) -> list[Seen]:
        return [seen for seen in self.seen if seen.kind == kind]

    def detail_codes(self) -> list[str]:
        return [seen.code for seen in self.seen if seen.code is not None]


def make_client(
    server: FakeKhs, clock: FakeClock, *, policies: Mapping[str, HostPolicy] | None = None
) -> PoliteClient:
    return PoliteClient(
        transport=httpx.MockTransport(server),
        clock=clock.monotonic,
        sleep=clock.sleep,
        now=lambda: FIXED_NOW,
        policies=policies,
    )


@dataclass
class Rig:
    """한 시험에서 쓰는 가짜 시계·서버·저장 폴더. `new_run()`마다 새 요청기를 만든다(새 실행)."""

    clock: FakeClock
    server: FakeKhs
    data_dir: Path
    reporter: RecordingReporter = field(default_factory=RecordingReporter)
    clients: list[PoliteClient] = field(default_factory=list)

    def new_run(self, *, force: bool = False) -> FetchContext:
        client = make_client(self.server, self.clock)
        self.clients.append(client)
        return FetchContext(
            data_dir=self.data_dir,
            client=client,
            reporter=self.reporter,
            tool_version="0.0-test",
            force=force,
        )

    def close(self) -> None:
        for client in self.clients:
            client.close()


# --- 시험용 유산 ---------------------------------------------------------------------------------


def fake_code(kind: str, serial: int, province: str = "37") -> str:
    """17자리 시험용 유산 코드. 관리번호가 9로 시작해 실제 번호와 겹치지 않는다."""
    return f"{kind}{9_000_000_000_000 + serial:013d}{province}"


@dataclass(frozen=True)
class Site:
    """경계 ZIP에 넣을 시험용 지정구역 하나. 좌표는 EPSG:5179의 경주시 안쪽 임의 위치다."""

    code: str
    name: str
    layer: str = "국가지정유산"
    kind: str = "11"
    kind_name: str = "국보"
    x: float = 1_153_000.0
    y: float = 1_760_000.0
    size: float = 100.0
    parts: int = 1
    area_attr: int | None = None
    shape: BaseGeometry | None = None
    """지정하면 상자 대신 이 기하를 쓴다(잘못된 기하 등을 만들 때)."""

    def geometry(self) -> BaseGeometry:
        if self.shape is not None:
            return self.shape
        first = box(self.x, self.y, self.x + self.size, self.y + self.size)
        if self.parts == 1:
            return first
        return MultiPolygon(
            [
                box(
                    self.x + 3 * self.size * part,
                    self.y,
                    self.x + 3 * self.size * part + self.size,
                    self.y + self.size,
                )
                for part in range(self.parts)
            ]
        )

    def computed_area(self) -> int:
        return round(self.size * self.size * self.parts)

    def attribute_area(self) -> int:
        return self.computed_area() if self.area_attr is None else self.area_attr


def default_sites() -> list[Site]:
    """지정구역 3건, 보호구역 2건. 유산 코드는 3개이며 두 코드는 보호구역에도 있다."""
    return [
        Site(fake_code("11", 1), "시험용 국보 가", "국가지정유산", "11", "국보", x=1_153_000.0),
        Site(fake_code("12", 2), "시험용 보물 나", "국가지정유산", "12", "보물", x=1_153_400.0),
        Site(
            fake_code("21", 3),
            "시험용 시도유형문화유산 다",
            "시도지정유산",
            "21",
            "시도유형문화유산",
            x=1_153_800.0,
            parts=2,
        ),
        Site(
            fake_code("11", 1),
            "시험용 국보 가",
            "국가지정유산보호구역",
            "11",
            "국보",
            x=1_152_800.0,
            y=1_759_800.0,
            size=500.0,
        ),
        Site(
            fake_code("12", 2),
            "시험용 보물 나",
            "국가지정유산보호구역",
            "12",
            "보물",
            x=1_153_300.0,
            y=1_759_800.0,
            size=300.0,
        ),
    ]


# --- ZIP과 셰이프파일 ----------------------------------------------------------------------------


class Cp949ZipInfo(zipfile.ZipInfo):
    """이름을 CP949 바이트 그대로 쓰고 UTF-8 표시를 켜지 않는 항목. 실제 ZIP과 같은 모양이다."""

    def _encodeFilenameFlags(self) -> tuple[bytes, int]:  # noqa: N802 - zipfile 내부 이름
        return self.filename.encode("cp437"), self.flag_bits & ~(1 << 11)


def zip_bytes(members: Mapping[str, bytes], *, cp949_names: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            info: zipfile.ZipInfo
            if cp949_names:
                info = Cp949ZipInfo(name.encode("cp949").decode("cp437"))
            else:
                info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return buffer.getvalue()


def patch_declared_size(data: bytes, new_size: int) -> bytes:
    """ZIP 중앙 디렉터리의 첫 항목이 밝힌 압축 해제 크기를 바꾼다(크기를 속인 ZIP)."""
    position = data.index(b"PK\x01\x02")
    patched = bytearray(data)
    patched[position + 24 : position + 28] = struct.pack("<I", new_size)
    return bytes(patched)


def _write_layer(folder: Path, name: str, sites: Sequence[Site], crs: str | None) -> None:
    frame = pd.DataFrame(
        {
            "유산코드": pd.Series([s.code for s in sites], dtype="object"),
            "종목코드": pd.Series([s.kind for s in sites], dtype="object"),
            "종목명": pd.Series([s.kind_name for s in sites], dtype="object"),
            "국가유산명": pd.Series([s.name for s in sites], dtype="object"),
            "면적": pd.Series([s.attribute_area() for s in sites], dtype="int64"),
            "시도코드": pd.Series(["ADDR470000"] * len(sites), dtype="object"),
            "시도명": pd.Series(["경상북도"] * len(sites), dtype="object"),
            "시군구코드": pd.Series(["ADD1471300"] * len(sites), dtype="object"),
            "시군구명": pd.Series(["경주시"] * len(sites), dtype="object"),
        }
    )
    layer = gpd.GeoDataFrame(frame, geometry=[s.geometry() for s in sites], crs=crs)
    layer.to_file(folder / f"{name}.shp", driver="ESRI Shapefile", encoding="cp949")


def build_boundary_zip(
    sites: Sequence[Site] | None = None,
    *,
    crs: str | None = "EPSG:5179",
    write_prj: bool = True,
    cpg_text: str | None = None,
    layers: Sequence[str] = LAYER_NAMES,
    extra_members: Mapping[str, bytes] | None = None,
) -> bytes:
    """경계 ZIP(셰이프파일 6레이어, CP949)을 만든다. 실제 ZIP처럼 `.cpg`는 기본으로 넣지 않는다.

    `crs=None`이어도 `.prj`를 만들지 않으므로 좌표계 없는 파일이 된다(`write_prj`와 무관).
    """
    chosen = default_sites() if sites is None else list(sites)
    members: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(prefix="chigis-test-layers-") as scratch:
        folder = Path(scratch)
        for name in layers:
            _write_layer(folder, name, [s for s in chosen if s.layer == name], crs or "EPSG:5179")
            for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                path = folder / f"{name}{suffix}"
                if not path.exists():
                    continue
                if suffix == ".prj" and (not write_prj or crs is None):
                    continue
                if suffix == ".cpg":
                    if cpg_text is None:
                        continue
                    members[f"{name}{suffix}"] = cpg_text.encode("ascii")
                    continue
                members[f"{name}{suffix}"] = path.read_bytes()
    members.update(extra_members or {})
    return zip_bytes(members)


def build_empty_region_zip() -> bytes:
    """지역 코드가 틀렸을 때 서버가 돌려주는 것과 같은 모양: 6레이어 모두 0건인 정상 ZIP."""
    return build_boundary_zip([])


# --- XML -----------------------------------------------------------------------------------------


def _cdata(text: str | None) -> str:
    return f"<![CDATA[{text or ''}]]>"


@dataclass(frozen=True)
class ListEntry:
    code: str
    city: str = "경주시"
    reg_dt: str | None = "2025-12-15 16:56:06"


def split_code(code: str) -> tuple[str, str, str]:
    return code[:2], code[2:15], code[15:]


def list_page_xml(entries: Sequence[ListEntry], *, total: int, page: int = 1) -> bytes:
    items = []
    for number, entry in enumerate(entries, start=1):
        kind, serial, province = split_code(entry.code)
        reg = f"<regDt>{entry.reg_dt}</regDt>" if entry.reg_dt is not None else ""
        items.append(
            f"<item>\n\t<sn>{number}</sn>\n\t<ccmaName>{_cdata('시험용')}</ccmaName>\n"
            f"\t<ccbaMnm1>{_cdata('시험용 유산 ' + entry.code)}</ccbaMnm1>\n"
            f"\t<ccsiName>{_cdata(entry.city)}</ccsiName>\n"
            f"\t<ccbaKdcd>{kind}</ccbaKdcd>\n\t<ccbaCtcd>{province}</ccbaCtcd>\n"
            f"\t<ccbaAsno>{serial}</ccbaAsno>\n\t<ccbaCncl>N</ccbaCncl>\n"
            f"\t<longitude>0</longitude>\n\t<latitude>0</latitude>\n\t{reg}\n</item>"
        )
    text = (
        '<?xml version="1.0" encoding="utf-8"?>\n<result>\n'
        f"<totalCnt>{total}</totalCnt>\n<pageUnit>2500</pageUnit>\n<pageIndex>{page}</pageIndex>\n"
        + "\n".join(items)
        + "\n</result>\n"
    )
    return text.encode("utf-8")


@dataclass(frozen=True)
class DetailSpec:
    code: str
    name: str = "시험용 유산"
    designation_name: str | None = "국보"
    major: str | None = "유적건조물"
    mid: str | None = "종교신앙"
    minor: str | None = "불교"
    detail: str | None = "탑"
    era: str | None = "시험용 시대"
    address: str | None = "경북 경주시 시험로 1"
    designated_on: str | None = "19621220"
    lon: str | None = "129.2"
    lat: str | None = "35.8"
    with_item: bool = True
    report_code: str | None = None
    """응답이 스스로 밝히는 유산 코드. 요청한 코드와 다르게 만들 때만 쓴다."""
    cpno: str | None = None
    """관리번호(ccbaCpno). 없으면 요소를 넣지 않는다."""
    content: str | None = "시험용 설명"


def detail_xml(spec: DetailSpec) -> bytes:
    kind, serial, province = split_code(spec.report_code or spec.code)
    root = (
        f"<ccbaKdcd>{kind}</ccbaKdcd>\n\t<ccbaAsno>{serial}</ccbaAsno>\n"
        f"\t<ccbaCtcd>{province}</ccbaCtcd>\n"
        f"\t<longitude>{spec.lon or ''}</longitude>\n\t<latitude>{spec.lat or ''}</latitude>\n"
    )
    if spec.cpno is not None:
        root += f"\t<ccbaCpno>{spec.cpno}</ccbaCpno>\n"
    item = ""
    if spec.with_item:
        address = f"\n\t\t\t     \n\t\t\t     {_cdata(spec.address)}\n\t\t     \n"
        item = (
            "<item>\n"
            f"\t<ccmaName>{_cdata(spec.designation_name)}</ccmaName>\n"
            f"\t<ccbaMnm1>{_cdata(spec.name)}</ccbaMnm1>\n"
            f"\t<gcodeName>{_cdata(spec.major)}</gcodeName>\n"
            f"\t<bcodeName>{_cdata(spec.mid)}</bcodeName>\n"
            f"\t<mcodeName>{_cdata(spec.minor)}</mcodeName>\n"
            f"\t<scodeName>{_cdata(spec.detail)}</scodeName>\n"
            f"\t<ccbaAsdt>{_cdata(spec.designated_on)}</ccbaAsdt>\n"
            f"\t<ccsiName>{_cdata('경주시')}</ccsiName>\n"
            f"\t<ccbaLcad>{address}</ccbaLcad>\n"
            f"\t<ccceName>{_cdata(spec.era)}</ccceName>\n"
            f"\t<ccbaCncl>{_cdata('N')}</ccbaCncl>\n"
            f"\t<content>{_cdata(spec.content)}</content>\n"
            "</item>\n"
        )
    text = f'<?xml version="1.0" encoding="utf-8"?>\n<result>\n\t{root}{item}</result>\n'
    return text.encode("utf-8")


ENTITY_XML = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<!DOCTYPE result [<!ENTITY boom "시험용 엔티티">]>\n'
    "<result><ccbaKdcd>&boom;</ccbaKdcd></result>\n"
).encode()

HTML_BLOCK_PAGE = "<html><body>시험용 차단 안내 페이지</body></html>".encode()


@dataclass
class World:
    """경계 ZIP·목록·상세가 서로 맞는 시험용 세계."""

    sites: list[Site]
    boundary_zip: bytes
    list_pages: list[bytes]
    details: dict[str, bytes]
    codes: list[str]


def build_world(
    sites: Sequence[Site] | None = None,
    *,
    extra_list_entries: Sequence[ListEntry] = (),
    page_size: int = 2500,
) -> World:
    """경계의 유산 코드마다 목록 항목과 상세 응답을 만든다(경계 밖 목록 항목은 따로 더한다)."""
    chosen = default_sites() if sites is None else list(sites)
    codes = sorted({site.code for site in chosen})
    entries = [
        ListEntry(code, reg_dt=f"2025-12-{15 + index:02d} 10:00:00")
        for index, code in enumerate(codes)
    ]
    entries.extend(extra_list_entries)
    pages = [entries[start : start + page_size] for start in range(0, len(entries), page_size)]
    list_pages = [
        list_page_xml(page, total=len(entries), page=number)
        for number, page in enumerate(pages or [[]], start=1)
    ]
    details = {
        code: detail_xml(
            DetailSpec(
                code,
                name=f"시험용 유산 {index + 1}",
                address="경북 경주시 시험로 1"
                if index != 1
                else "경북 경주시 국립경주박물관 시험관",
            )
        )
        for index, code in enumerate(codes)
    }
    return World(
        sites=chosen,
        boundary_zip=build_boundary_zip(chosen),
        list_pages=list_pages,
        details=details,
        codes=codes,
    )


def make_rig(tmp_path: Path, world: World, *, latency: float = 0.2) -> Rig:
    clock = FakeClock()
    server = FakeKhs(
        clock,
        boundary_zip=world.boundary_zip,
        list_pages=world.list_pages,
        details=world.details,
        latency=latency,
    )
    return Rig(clock=clock, server=server, data_dir=tmp_path / "data")


def url_host(url: str) -> str:
    return urlsplit(url).hostname or ""


def make_manifest_file(path: str, data: bytes, *, role: str = "source") -> ManifestFile:
    """파일 내용에 맞는 해시를 가진 manifest 항목."""
    return ManifestFile.model_validate(
        {
            "path": path,
            "role": role,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
            "url": "https://example.invalid/x" if role == "source" else None,
            "retrieved_at": FIXED_NOW if role == "source" else None,
            "origin": "downloaded" if role == "source" else None,
        }
    )


def make_test_manifest(
    files: list[ManifestFile] | None = None, dataset_id: str = "test_dataset"
) -> Manifest:
    return Manifest(
        manifest_version=1,
        dataset_id=dataset_id,
        retrieved_at=FIXED_NOW,
        record_count=2,
        counts={"records": 2},
        files=files or [],
        inputs={},
        quality=[
            QualityCheck(
                check_id="not_empty", status="pass", value=2, expected="1건 이상", message="2건"
            ),
            QualityCheck(
                check_id="crs", status="warn", value=None, expected=None, message="시험용 경고"
            ),
        ],
        notes=["시험용"],
        details={"a": [1, 2], "b": None},
        tool_version="0.0-test",
    )
