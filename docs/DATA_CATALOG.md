# 데이터 카탈로그

> 2026-12-18에 직접 접속해 확인한 내용이며, 1.1과 1.2의 수집 결과는 2026-12-20에, 1.3–1.5의 수집 결과는 2026-12-22에 `uv run chigis fetch`로 받아 확인했다. 확인하지 못한 항목은 "미확인"으로 적는다.  
> 기계가 읽는 메타데이터는 `data/catalog/datasets.json`에 두며, 이 문서와 항목 이름을 맞춘다. 수집할 때마다 달라지는 값(받은 시각, 해시, 건수, 품질 검사)은 `data/raw/<dataset_id>/manifest.json`에 있다(4절).

## 1. P0에서 사용하는 데이터

### 1.1 `khs_designated_boundary` — 국가유산 지정구역·보호구역 경계

| 항목 | 내용 |
|---|---|
| 제공 기관 | 국가유산청 |
| 출처 | <https://gis-heritage.go.kr/newMain/heritageDownload.do> (지정유산 다운로드, 경주시). 실제 요청은 `board/heritageDownload/downloadFilesAll2.do`에 지역 코드 `ADD1471300`을 넣어 보낸다 |
| 라이선스 | 공공데이터포털 [15089320](https://www.data.go.kr/data/15089320/fileData.do)에 "이용허락범위 제한 없음"으로 표기. 공공누리 유형 표시는 **미확인**이므로 재배포 전에 다시 확인한다. 카탈로그에는 `license_status: confirmed`로 두되 이 단서를 `license`에 적었다 |
| CRS | EPSG:5179 (사이트 안내와 파일의 좌표계 정의로 확인). 수집기는 좌표를 변환하지 않는다 |
| 기하 | Polygon, MultiPolygon. 저장 결과는 MultiPolygon으로 통일했다(원본은 Polygon 279건, MultiPolygon 30건) |
| 건수 | 지정구역 213건(국가지정 167, 시도지정 44, 국가등록 2, 시도등록 0), 보호구역 96건(국가지정 49, 시도지정 47). 유산 코드는 242개이며 보호구역은 지정구역과 같은 코드를 쓴다. 같은 구역 종류 안에서 코드는 중복되지 않는다 |
| 품질 | 기하 오류 0건, 경주시 범위 밖 0건. 면적 속성이 계산값과 10% 넘게 다른 항목: 지정구역 40건, 보호구역 14건(속성 면적이 0인 9건 포함: 지정 4, 보호 5). 속성값을 기준으로 비교하며 값을 고치지 않는다. 자료 기준일과 위치 정확도는 제공 기관이 밝히지 않았다 |
| 파일 | ZIP 안의 셰이프파일 6개 레이어(국가지정유산, 시도지정유산, 국가등록문화유산, 시도등록문화유산, 국가지정유산보호구역, 시도지정유산보호구역). 파일 이름과 속성은 **CP949**이며 `.cpg`가 없다. 지역 코드가 틀리면 서버는 오류 대신 0건짜리 정상 ZIP을 돌려주므로 0건이면 실패로 처리한다 |
| 저장 | `data/raw/khs_designated_boundary/boundary.gpkg`(레이어 `boundary`, EPSG:5179, MultiPolygon, 열: `heritage_code`, `designation_code`, `designation_name`, `name`, `area_attr_m2`, `zone_kind`(`designated`/`protection`), `source_layer`)와 받은 원본 `source.zip` |
| 수집 | 2026-12-20(UTC 07:03:49), 요청 1건, ZIP 397,055바이트. 품질 검사 9개 중 통과 8, 경고 1(면적), 실패 0 |
| 상태·민감도 | `real` · 공개된 지정유산 |

### 1.2 `khs_heritage_attributes` — 국가유산 목록·상세 속성

| 항목 | 내용 |
|---|---|
| 제공 기관 | 국가유산청 |
| 출처 | `https://www.khs.go.kr/cha/SearchKindOpenapiList.do`(목록), `SearchKindOpenapiDt.do`(유산별 상세) |
| 라이선스 | 공공데이터포털 [15034324](https://www.data.go.kr/data/15034324/openapi.do)에 "이용허락범위 제한 없음"으로 표기되어 있고, 그 안내가 이 두 주소를 가리킨다(2026-12-31에 확인). 카탈로그는 `license_status: confirmed`다. 그전까지는 미확인으로 두고 재배포하지 않았다 |
| CRS | 경도·위도(좌표계 표기 없음). 다보탑 좌표가 공식 경계 중심과 일치해 WGS84로 판단했을 뿐 선언된 값이 아니므로 카탈로그의 `crs`는 `null`이다. 좌표는 저장하지만 분석에 쓰지 않는다 |
| 건수 | 목록: 경북 2,329건 중 경주시 365건(중복 없음). 이 가운데 경계에 있는 유산 코드 242개 전부(100%)에 상세 속성을 연결했고, 나머지 123건(소장 유물 등)은 경계가 없어 쓰지 않는다 |
| 대분류 | 유적건조물 205, 유물 27, 자연유산 5, 기록유산 3, 등록문화유산 2 |
| 중분류 | 종교신앙 75, 무덤 44, 주거생활 37, 불교조각 23, 교육문화 14, 정치국방 12, 인물사건 8, 유물산포지유적산포지 5, 천연기념물 5, 교통통신 4, 서각류 3, 산업생산 3, 일반조각 2, 기타 2, 과학기술 1, 기타종교조각 1, 비어 있음 3 |
| 품질 | 빈 값: 중분류 3건, 주소 1건, **시대(`era`) 66건(27%)**(시도기념물·문화유산자료·시도유형문화유산에 많다). `relocated`(주소에 국립경주박물관)는 1건(경주 고선사지 삼층석탑)이며, 이 유산의 경계(46.6㎡)는 박물관 유물이 겹쳐 있는 지점에서 약 170m 거리에 있어, 원래 자리가 아니라 지금 보관된 위치로 보인다([ADR-0004](DECISIONS/0004-risk-index.md)는 `relocated`를 분석에서 뺀다). 품질 검사 6개 중 통과 5, 경고 1(빈 값), 실패 0 |
| 좌표 | 목록의 경주시 365건 가운데 좌표가 없는(0) 항목 70건, 국립경주박물관 한 지점(경도 129.2279, 위도 35.8294)에 겹친 항목 30건, 서울 좌표 3건이다. 소장 유물의 좌표는 출토지가 아니라 보관 장소다. 경계가 있는 242건만 보면 좌표 없음 19건이며 `null`로 저장했다. **유형·시대만 쓰고 좌표는 쓰지 않는다**([ADR-0003](DECISIONS/0003-data-sourcing.md)) |
| 저장 | `data/raw/khs_heritage_attributes/attributes.json`(유산 코드 → 속성: `name`, `designation_name`, `category_major`·`category_mid`·`category_minor`·`category_detail`, `era`, `address`, `designated_on`, `relocated`, `source_updated_at`, `api_lon`, `api_lat`)과 받은 원본(`list/page-001.xml`, `detail/<유산코드>.xml`). 경계에 있는 코드만 `attributes.json`에 담는다 |
| 수집 | 2026-12-20(UTC 07:07:01). 목록 1건과 상세 104건을 요청했고, 2026-12-18에 받아 둔 상세 138건은 이어받았다(`origin: inherited`, 받은 시각은 파일 수정 시각이라 실제보다 늦을 수 있다). 경계에 없는 상세 66건은 디스크에 있지만 쓰지 않는다 |
| 상태·민감도 | `real` · 공개 |

### 1.3 `osm_gyeongju` — 행정경계·수계

| 항목 | 내용 |
|---|---|
| 제공 기관 | OpenStreetMap 기여자 |
| 출처 | Overpass API (`https://overpass-api.de/api/interpreter`), 경주시 경계는 relation 7740688 |
| 라이선스 | ODbL 1.0. 표기: "© OpenStreetMap contributors" |
| CRS | 원본 EPSG:4326. 저장 결과는 EPSG:5179 |
| 기하·건수 | 경계 MultiPolygon 1건(**바다를 포함한다**, 1,400.31㎢). 하천 LineString 1,039건(river 85 · stream 929 · canal 25), 경계 안 총 길이 627.7km |
| 품질 | 품질 검사 7개 통과: 경계 도형·면적, 지정·보호구역 309건이 모두 경계와 겹침, 하천 1,000건 이상, 형산강·남천·북천 존재, 경계 안 길이 기록, 이전 수집 대비. 기여자가 만든 자료라 수계의 누락 정도는 미확인. 공개 서버가 혼잡해 502·504가 자주 발생한다 |
| 스냅샷 | `data/snapshots/osm_gyeongju/`(GeoJSON, 소수점 6자리, 하천은 gzip. 출처·ODbL·자료 시점·질의문은 그 폴더의 README). 자료 시점(`osm3s.timestamp_osm_base`): 경계 2026-12-22T00:43:49Z, 하천 2026-12-22T00:44:51Z |
| 저장 | `data/raw/osm_gyeongju/boundary.gpkg`(레이어 `boundary`, 열 `name`, `osm_id`), `waterways.gpkg`(레이어 `waterways`, 열 `osm_id`, `kind`(`river`/`stream`/`canal`), `name`) |
| 수집 | 2026-12-22(UTC 00:46), Overpass 요청 5번(실패 뒤 재시도 3번 포함). 유적·문화재 객체는 받지 않는다 |
| 상태·민감도 | `real` · 공개 |

### 1.4 `cop_dem_glo30` — 표고

| 항목 | 내용 |
|---|---|
| 제공 기관 | 유럽연합 코페르니쿠스 / ESA |
| 출처 | `https://copernicus-dem-30m.s3.amazonaws.com/` (N35·N36 × E128·E129, 4장) |
| 관측 시기 | 2010년 12월–2015년 1월(레이더 위성 TanDEM-X). 그 뒤의 개발은 반영되지 않는다 |
| 라이선스 | [Copernicus WorldDEM-30 이용 조건](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf). 복제·배포·변형 가능, 아래 고지 필수 |
| CRS·해상도 | EPSG:4326, 1초(약 30m). 화소 중심이 정수 초에 있어 화소 모서리(파일의 원점 포함)는 정수 초에서 반 화소(0.5초) 벗어난 곳에 놓인다. 4장에서 필요한 범위의 원본 화소를 다시 표본화하지 않고 그대로 이어 붙인다. 이 격자를 정수 초 경계에 맞춰 다시 만들면 값이 반 화소 어긋난다 |
| 범위 | 경주시 경계의 경위도 범위 ±0.05°(동 129.60°까지), 2,463×1,966화소, 14MB. 타일 전체를 받지 않고 필요한 범위만 읽는다 |
| 품질 | 품질 검사 5개 통과: 범위를 모두 덮음(경계 바깥 3km 포함), 빈 값 없음, −6.4–1,234.3m, 첨성대 둘레 44.1m. 지표면이 아니라 나무와 건물 높이를 포함한 표면 모형이다. 산림과 도심에서 실제 지면보다 높게 나온다 |
| 제공 기관이 밝힌 정확도 | 높이 오차 4m 미만(90%), 위치 오차 6m 미만(90%). 전 세계 기준이며 **경주에서는 확인하지 않았다**. 높이의 기준은 EGM2008이다([Product Handbook I5.0](https://dataspace.copernicus.eu/sites/default/files/media/files/2024-06/geo1988-copernicusdem-spe-002_producthandbook_i5.0.pdf) 10–11쪽) |
| 처리 | EPSG:5179의 25m 화소로 바꾸고(쌍선형) 100m 격자마다 화소 16개를 평균한다 |
| 저장 | `data/raw/cop_dem_glo30/dem.tif`(float32, EPSG:4326) |
| 수집 | 2026-12-22(UTC 00:47), GDAL `/vsicurl/` 범위 읽기 |
| 상태·민감도 | `real` · 공개 |

필수 고지(원문 그대로 화면과 보고서의 출처란에 표시):

> produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30

### 1.5 `esa_worldcover_2021` — 토지피복

| 항목 | 내용 |
|---|---|
| 제공 기관 | ESA WorldCover consortium |
| 출처 | `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/` (N33·N36 × E126·E129, 4장) |
| 라이선스 | CC BY 4.0. 표기: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium" |
| CRS·해상도 | EPSG:4326, 1/12000°(약 10m). 원본 타일의 화소 격자를 그대로 잘라 옮겼다 |
| 범위 | 표고와 같은 범위, 8,210×6,552화소, 2MB |
| 품질 | 품질 검사 3개 통과: 범위를 모두 덮음, 알려진 코드만 있음(10·20·30·40·50·60·80·90), 값 없는 화소 0%. 2021년 기준이라 이후의 개발은 반영되지 않는다 |
| 제공 기관이 밝힌 정확도 | 땅의 종류를 맞힌 비율이 전 세계에서 76.7±0.5%다([Product Validation Report V2.0](https://pure.iiasa.ac.at/18981/1/WorldCover_PVR_V2.0.pdf) 15–16쪽). 위치의 정확도가 아니며 **경주에서는 확인하지 않았다** |
| 처리 | EPSG:5179의 10m 화소로 바꾸고(최근접) 100m 격자마다 화소 100개의 비율을 낸다. 물이 절반 이상인 격자는 분석에서 뺀다 |
| 저장 | `data/raw/esa_worldcover_2021/landcover.tif`(uint8, EPSG:4326, nodata 0) |
| 수집 | 2026-12-22(UTC 00:47). 표고와 함께 HTTP 요청 26번(HEAD 8, GET 18), 약 19MB를 읽었다 |
| 상태·민감도 | `real` · 공개 |

### 1.6 `openfreemap_basemap` — 배경지도 (화면 표시 전용)

| 항목 | 내용 |
|---|---|
| 제공 | OpenFreeMap, <https://openfreemap.org> |
| 조건 | 무료, API 키 없음, 상업 이용 가능. 표기: "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" |
| 주의 | [약관](https://openfreemap.org/tos/)(2026-12-17 개정)은 서비스를 웹사이트에 넣는 사람이 **만 18세 이상**일 것을 요구하고, 정해진 범위를 넘는 자동 수집을 금지한다. 가용성은 보장하지 않으므로 로컬 대체 배경을 둔다 |

### 1.7 `stanford_topo50k_1936` — 1:50,000 옛 지형도 (겹쳐 보기, 자동 위치 맞춤, 땅 쓰임 읽기. 선택)

| 항목 | 내용 |
|---|---|
| 제공 | 스탠퍼드대학교 도서관(원자료: 朝鮮總督府·陸地測量部, 朝鮮 五万分一地形圖) |
| 출처 | 묶음 <https://purl.stanford.edu/ng525ny5879>의 네 도엽: `jx966fj0824`(慶州), `sg357gh7396`(毛良里), `yc341pg5979`(朝陽), `pn384zy5026`(延日) |
| 라이선스 | Public Domain Mark 1.0. 제공 기관의 표기: "This item is in the public domain. There are no restrictions on use." |
| 시점 | 1914–1915년 측도, 1936–1937년 2차 수정, 1940–1942년 발행. 도엽마다의 해는 아래 표에 있다 |
| 만든 곳 | 네 도엽의 여백에 모두 저작권 소유자 朝鮮總督府(조선총독부), 인쇄·발행자 陸地測量部(육지측량부)로 적혀 있다(2026-12-31에 원본 그림에서 읽음) |
| CRS | 여백에 인쇄된 경위도(도쿄 측지계, EPSG:4301). WGS84로는 "Tokyo to WGS 84 (5)"(베셀 타원체, dx=−147m, dy=506m, dz=687m, 정확도 4m)로 바꾼다 |
| 위치 맞춤 | 도엽마다 네 모서리의 화소와 인쇄된 경위도를 쌍선형으로 잇는다. 朝陽은 동해안이 그려진 도곽선 밖도 최대 480화소까지 쓰되, 여백의 테두리선과 도엽 번호는 피한다. 도곽선에서 100화소 안은 선과 여백을 읽지 않도록 읽는 자리를 안쪽으로 최대 10화소(약 32m) 당긴다. 원본 1화소는 약 3.2m다 |
| 위치 확인 | 산봉우리 11곳에서 잰 차이가 중앙값 32m, 최대 68m다. 표고 자료(약 30m 해상도)의 오차도 들어 있다 |
| 덮는 범위 | 분석한 육지 격자의 91.1%. 시의 북쪽(위도 36.003° 위), 남쪽(35.670° 아래), 서쪽(경도 129.001° 왼쪽) 끝에는 없다 |
| 저장 | 원본 `data/raw/stanford_topo50k_1936/<도엽>.jpg`(4장, 약 46MB, 받은 그대로) → `data/histmap/history.pmtiles`, `history.json` |
| 수집 | `uv run chigis fetch --only stanford_topo50k_1936`일 때만 받는다. 요청은 네 번이고 사이에 2초 이상 쉰다 |
| 상태·민감도 | `real` · 공개 |
| 주의 | 겹쳐 보고 땅 쓰임을 읽는 데만 쓰며 위험도·신뢰도·불확실성 계산에 쓰지 않는다. 땅과 유산의 이름은 당시의 것이다(예: 지금의 원성왕릉 자리에 "文武王陵"이라고 적혀 있다). 일제강점기에 군사 목적으로 만든 지도다. 옛 지도에서 유산이나 유적의 위치를 뽑아 자료로 만들지 않는다 |

| 도엽 | 측도 | 2차 수정 | 인쇄 | 발행 |
|---|---|---|---|---|
| 慶州(경주) `jx966fj0824` | 1915 | 1936 | 1940-12-25 | 1940-12-28 |
| 延日(연일) `pn384zy5026` | 1915 | 1936 | 1940-11-25 | 1940-11-30 |
| 毛良里(모량리) `sg357gh7396` | 1914 | 1937 | 1940-01-25 | 1940-01-30 |
| 朝陽(조양) `yc341pg5979` | 1914 | 1936 | 1942-02-25 | 1942-02-28 |

이 지도를 보여 주는 것은 과거의 지형과 공간 환경을 참고하고 비교하기 위해서이며, 식민지 통치 기관이나 그 정책을 지지한다는 뜻이 아니다. 지금의 공식 측량 자료를 대신하지 않고, 유적이 있다고 확정하는 근거로 쓰지 않는다.

### 1.8 `aef_embeddings_2021` — AlphaEarth Foundations 위성 임베딩 2021 (비교 전용, 선택)

| 항목 | 내용 |
|---|---|
| 제공 | Google / Google DeepMind. 배포는 Source Cooperative(<https://source.coop/tge-labs/aef>, 공개 S3) |
| 라이선스 | CC BY 4.0. 표기: "The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind." |
| 시점 | 2021년(토지피복 ESA WorldCover 2021과 맞춤) |
| CRS·해상도 | EPSG:32652, 10m. 화소마다 int8 64개(밴드 A00–A63), 자료 없음 −128. `sign(v)·(v/127.5)²`로 되돌린다 |
| 범위 | 시 경계에서 700m 넓힌 창 5,416×5,079화소 |
| 품질 | 품질 검사 5개 통과: 좌표계와 형식이 맞음, 두 타일의 화소 격자가 같음, 64개 밴드의 빈 자리가 같음, 시 경계 안 화소의 100%에 값이 있음 |
| 저장 | `data/raw/aef_embeddings_2021/embeddings.tif`(약 1.1GB. 화소를 다시 표본화하지 않고 행의 차례만 북쪽이 위가 되게 뒤집음) |
| 수집 | `uv run chigis fetch --only aef_embeddings_2021`일 때만 받는다. 2026-12-24에 범위 요청 1,929번으로 약 1.3GB를 읽었다. 요청은 하나씩 하고, 거부(403·429)하면 멈추며, 끊기면 받은 데부터 이어 받는다 |
| 상태·민감도 | `real` · 공개 |
| 주의 | 위험도·신뢰도·불확실성 계산에 쓰지 않는 비교 자료다. 2021년의 모습이며, 64개 값 하나하나의 뜻은 설명할 수 없다 |

### 1.9 `juso_addresses` — 도로명주소와 지번 (주소 찾기 전용)

| 항목 | 내용 |
|---|---|
| 제공 기관 | 행정안전부 |
| 출처 | 공공데이터포털 [15050417](https://www.data.go.kr/data/15050417/fileData.do), 파일은 주소기반산업지원서비스의 "도로명주소 한글" 전체분(2026년 11월) |
| 라이선스 | "이용허락범위 제한 없음"(공공데이터포털) |
| 건수 | 경주시 주소 77,855건, 관련 지번 10,405건, 도로 1,495개, 법정동·리 186개 |
| 위치 | **좌표가 없다.** 자리는 1.10과 1.11로 정한다([5.7](#57-chigis_address_places--주소마다의-자리)) |
| 스냅샷 | `data/snapshots/juso_addresses/`(전국 ZIP에서 경주시만 뽑은 것. 원본의 이름·크기·SHA-256은 그 폴더의 README) |
| 상태·민감도 | `real` · 공개 |

### 1.10 `sbiz_building_points` — 가게가 있는 건물의 위치 (주소 찾기 전용)

| 항목 | 내용 |
|---|---|
| 제공 기관 | 소상공인시장진흥공단 |
| 출처 | 공공데이터포털 [15083033](https://www.data.go.kr/data/15083033/fileData.do) 상가(상권)정보, 2026년 9월 자료 |
| 라이선스 | "이용허락범위 제한 없음"(공공데이터포털) |
| CRS | EPSG:4326 |
| 건수 | 경주시 건물 11,134곳(전체 주소의 14.3%). 건물마다 가게 좌표의 중앙값이며 **가게 이름은 담지 않는다** |
| 품질 | OpenStreetMap 번지 191곳과의 차이가 중앙값 14m, 90% 100m, 95% 216m |
| 스냅샷 | `data/snapshots/sbiz_building_points/` |
| 상태·민감도 | `real` · 공개 |

### 1.11 `osm_roads` — 도로 모양과 번지 (주소 찾기 전용)

| 항목 | 내용 |
|---|---|
| 제공 기관 | OpenStreetMap 기여자 |
| 출처 | Overpass API. 자료 시점 2026-12-24T07:05:45Z |
| 라이선스 | ODbL 1.0. 표기: "© OpenStreetMap contributors" |
| CRS | EPSG:4326 |
| 건수 | 주소 목록과 이름이 같은 도로의 선 4,111개(도로 863개), 번지가 적힌 건물 496곳 |
| 주의 | 번지는 어림한 자리의 오차를 확인할 때만 쓴다. 다른 두 자료와 이용 조건이 달라 폴더를 나누어 둔다 |
| 스냅샷 | `data/snapshots/osm_roads/` |
| 상태·민감도 | `real` · 공개 |

### 1.12 `khs_excavation_reports` — 발굴조사 보고서 제출목록 (검증에만 쓰는 자료)

위험도가 지정유산이 아닌 조사 자리에서도 높은지 한 번 확인하는 데만 쓴다([ADR-0016](DECISIONS/0016-evaluation-design.md)). 위험도·신뢰도·불확실성을 계산하거나 고르는 데 쓰지 않는다. `chigis fetch`가 받지 않고 `data/catalog/datasets.json`에도 넣지 않는다. 직접 받아 아래 자리에 두고 `chigis evaluate`를 실행한다.

| 항목 | 내용 |
|---|---|
| 제공 기관 | 국가유산청 |
| 출처 | 공공데이터포털 [15088661](https://www.data.go.kr/data/15088661/fileData.do) "국가유산청_발굴보고서 제출목록", 기준일 2023-06-30 |
| 라이선스 | "이용허락범위 제한 없음"(공공데이터포털, 2026-12-31에 확인) |
| 받은 파일 | 2026-12-30(UTC 20:41), CSV(CP949) 1,179,992바이트, SHA-256 `b60eb7fdb81b01105b71681394e69abb56d2db20dd572348a27eab0b577ee677` |
| 건수 | 전국 5,602건 가운데 경주시 443건. 시대가 적힌 것 394건 |
| 위치 | **좌표가 없다.** 주소가 1.9의 주소와 정확히 맞는 조사만 쓴다. 자리의 오차가 150m 안인 것은 173건, 300m 안은 213건이다 |
| 주의 | 제공 기관은 빈칸이 "미집계"라고 밝혔다. 빈칸을 "유적 없음"으로 세지 않는다. 발굴은 건물을 짓는 곳과 이미 알려진 유산 가까이에서 많이 하므로 시 전체를 고르게 대표하지 않는다 |
| 공개 범위 | 조사 자리의 이름, 주소, 좌표를 결과 파일, 문서, 화면, 저장소에 싣지 않는다. 묶은 수와 비율만 싣는다 |
| 저장 | `data/raw/khs_excavation_reports/reports.csv`(커밋하지 않음) |
| 상태·민감도 | `real` · 공개 목록 |

### 1.13 `dlr_wsf_evolution` — 연도별 시가지 (연도별 변화 전용, 선택)

| 항목 | 내용 |
|---|---|
| 제공 기관 | 독일항공우주센터(DLR) |
| 출처 | [WSF Evolution](https://geoservice.dlr.de/web/maps/eoc:wsfevolution) v1의 타일 2장. 필요한 범위만 읽는다 |
| 라이선스 | CC BY 4.0. 고지: "WSF Evolution © DLR (CC BY 4.0). Marconcini et al. (2021), Understanding Current Trends in Global Urbanisation – The World Settlement Footprint Suite, GI_Forum 2021(1), 33–38" |
| CRS | EPSG:4326, 화소 약 30m |
| 내용 | 시가지로 처음 잡힌 해(1985–2015). 0은 자료 없음이거나 2015년까지 시가지로 잡히지 않은 곳이며 둘을 나눌 수 없다 |
| 건수 | 2,540 × 2,027화소. 경주시 경계 안의 시가지 화소 144,054개 |
| 품질 | 품질 검사 4개 통과: 값의 범위, 요청 범위를 모두 덮음, 두 타일이 겹치는 화소의 값이 같음, 경계 안에 시가지가 있음. **정확도 수치는 제공 기관이 아직 내지 않았고, 옛 위성영상이 적은 곳은 품질이 낮을 수 있다고 밝혔다** |
| 저장 | `data/raw/dlr_wsf_evolution/settlement.tif`(366,021바이트, 원본 화소를 그대로 자름) |
| 수집 | 2026-12-31(UTC 11:36) |
| 상태·민감도 | `real` · 공개 · 위험도에는 쓰지 않는다 |

### 1.14 `khs_heritage_descriptions` — 국가유산 설명문, 한국어와 영어 (문헌 검색 전용, 선택)

| 항목 | 내용 |
|---|---|
| 제공 기관 | 국가유산청 |
| 출처 | [1.2](#12-khs_heritage_attributes--국가유산-목록상세-속성)와 같은 상세 주소(`SearchKindOpenapiDt.do`)이며 영어는 `lang=en`을 붙인다. 요청 422건(한국어 57건, 영어 365건). 한국어 308건은 1.2가 받아 둔 응답을 읽는다 |
| 라이선스 | 1.2와 같다. 공공데이터포털 [15034324](https://www.data.go.kr/data/15034324/openapi.do)에 "이용허락범위 제한 없음"(2026-12-31에 확인) |
| 건수 | 경주시 유산 365건 전부. 경계가 있는 242건과 유물·무형유산처럼 경계가 없는 123건이다. 한국어 설명문 362건(약 19만 자), 영어 설명문 277건 |
| 품질 | 품질 검사 7개 가운데 둘이 경고다. 한국어 글이 없는 유산 3건(경주 방어리 상동계 문서, 경주 백운암 소장 묘법연화경, 경주 석장), 영어 글이 없는 유산 88건. 없는 글은 `null`로 두고 번역해 채우지 않는다 |
| 처리 | 글은 고치지 않았다. 공백과 줄바꿈을 정리하고, HTML 태그 174개를 지우고, 문자 표기 115개를 글자로 바꿨다 |
| 주의 | 쓴 사람과 쓴 해가 적혀 있지 않다. 영어 글은 제공 기관의 번역이고 한국어 글과 내용이 다를 수 있다 |
| 저장 | `data/raw/khs_heritage_descriptions/descriptions.json`(1,015,138바이트), 받은 응답 `ko/`와 `en/` |
| 수집 | 2026-12-31(UTC 11:38–11:50) |
| 상태·민감도 | `real` · 공개 · 위험도에는 쓰지 않는다 |

### 1.15 `khs_alteration_criteria` — 현상변경 허용기준 구역 (선택)

| 항목 | 내용 |
|---|---|
| 제공 기관 | 국가유산청 |
| 출처 | [국가유산 공간정보 서비스](https://gis-heritage.go.kr/)의 시·군·구 내려받기(경주시, 현상변경 허용기준). 요청 1건, ZIP 26,914,886바이트 |
| 라이선스 | 공공데이터포털 [3070426](https://www.data.go.kr/data/3070426/openapi.do) "국가유산 공간 정보"에 "이용허락범위 제한 없음"(2026-12-31에 확인) |
| CRS | EPSG:5179 |
| 건수 | 원본 981줄(유산마다 같은 구역을 되풀이한다). 묶음과 구역 이름으로 하나씩만 남겨 65묶음, 구역 180개. 유산 238건 모두 이름과 종목으로 유산 코드를 찾았다 |
| 품질 | 품질 검사 통과. 우리 경계 자료(1.1)의 유산 242건 가운데 4건(기림사 응진전, 효소왕릉, 구 서경사, 우안양수장)은 이 자료에 구역이 없다. 고시되지 않았을 수 있다 |
| 주의 | **구역의 번호만 있고 허용되는 높이와 용도는 들어 있지 않다.** 그 내용은 유산마다 고시문에 있다. 고시일과 자료 기준일이 적혀 있지 않다. 구역 밖이라고 해서 제한이 없다는 뜻이 아니다 |
| 저장 | `data/raw/khs_alteration_criteria/criteria.gpkg`(레이어 `zones`), `criteria_groups.json`(묶음마다의 유산), 받은 원본 `source.zip` |
| 수집 | 2026-12-31(UTC 11:37) |
| 상태·민감도 | `real` · 공개 · 위험도에는 쓰지 않는다(규제의 범위이지 유적이 있을 가능성을 말하지 않는다) |

### 1.16 `literature_papers` — 경주·신라 연구 논문 20편 (문헌 검색 전용, 선택)

| 항목 | 내용 |
|---|---|
| 제공 기관 | MDPI, Copernicus Publications, Springer Nature, PLOS, Silk Roads Archaeology and Heritage |
| 출처 | 논문마다 다르다. 목록, 지은이, DOI, 해시는 `data/catalog/literature.json` |
| 라이선스 | CC BY 4.0(19편), CC BY 3.0(1편). 논문마다 지은이, 제목, 학술지, DOI, 이용 조건과 무엇을 바꿨는지를 화면에 적는다 |
| 고른 방법 | OpenAlex에서 CC BY 논문을 세 가지 조건으로 찾은 90편에서 제목으로 24편을 고르고, 본문에 경주나 신라가 10번 이상 나오는 20편만 남겼다. 기준은 결과를 보기 전에 정했다([ADR-0021](DECISIONS/0021-literature-search.md)) |
| 건수 | 20편, 415쪽(2013–2027년 발행분). 모두 영어다 |
| 주의 | **경주 연구 전체를 대표하지 않는다.** 한국어 논문과 발굴 보고서는 다시 쓸 수 있는 이용 조건을 확인하지 못해 빠졌다. 논문의 주장은 지은이의 것이다 |
| 저장 | `data/raw/literature_papers/<paper_id>.pdf`. PDF는 저장소와 공개 서버에 올리지 않는다 |
| 상태·민감도 | `real` · 공개 · 위험도에는 쓰지 않는다 |

## 2. 확인했지만 쓰지 않는 데이터

| 데이터 | 확인한 내용 | 판단 |
|---|---|---|
| 문화유적분포지도 (WMS `TB_SHOV_MID`) | 확대 축척에서만 이미지로 표시된다. 다운로드 화면에서 벡터를 찾지 못했다 | 비지정 유적을 포함해 민감하다. 벡터 이용 가능 여부를 기관에 문의할 후보 |
| 국가유산조사구역 (WMS `TB_ERHT_MID`) | 위와 같음. 지표·발굴·입회조사 구역이 보인다. 2026-12-31에 다시 보니 그림은 받아지고 벡터는 여전히 찾지 못했다 | 조사 이력을 신뢰도에 반영할 **가장 중요한 후속 자료** |
| 국가유산청 지표조사 신청현황([15131876](https://www.data.go.kr/data/15131876/fileData.do), 2023-12-31) | 2026-12-31에 받아 보았다. 전국 1,561건 가운데 경주시는 37건, 번지가 적힌 것은 19건이다 | 너무 적다. "사업시행" 회신은 더 조사하지 않아도 된다는 뜻이지 유적이 없다는 뜻이 아니어서 "없는 곳"으로 쓸 수 없다([ADR-0016](DECISIONS/0016-evaluation-design.md)) |
| geoBoundaries 경주시 경계 | CC BY 3.0, 꼭짓점 117개 | 해안과 시 경계가 눈에 띄게 어긋난다. OSM 경계를 쓴다 |

## 3. 아직 확보하지 못한 데이터

지질·토양, 옛 물길·도로·취락의 벡터 자료, 조사 이력 벡터. 해당 피처는 `missing`으로 기록하고 값을 채우지 않는다. 옛 지형도는 그림으로만 있어([1.7](#17-stanford_topo50k_1936--150000-옛-지형도-겹쳐-보기-자동-위치-맞춤-땅-쓰임-읽기-선택)) 피처로 쓰지 않는다.

## 4. 수집과 기록

- 명령: `uv run chigis fetch [--only <dataset_id>...] [--force]` (backend 폴더). `--only` 없이 실행하면 1.1–1.5와 1.9–1.11의 여덟 데이터셋을 순서대로 준비한다(속성은 유산 코드를, 표고·토지피복은 OSM 경계의 범위를 앞 결과에서 가져온다). 주소 찾기의 세 자료(1.9–1.11)는 저장소의 스냅샷을 검사해 옮기며 서버에 요청하지 않는다. 스냅샷은 받아 둔 원본에서 `uv run python -m chigis.address.snapshot`으로 다시 만든다. 옛 지형도(1.7), 위성 임베딩(1.8)과 후속 기능의 네 자료(1.13–1.16)는 `--only`로 지정할 때만 받는다. 설명문(1.14)은 처음 받을 때 약 13분 걸리고, 논문(1.16)은 출판사마다 5초 넘게 띄워 요청한다. 국가유산청 서버에는 한 번에 하나씩 1.5초 이상 간격으로만 요청하고, 거부하면 즉시 멈춘다. 이미 받은 파일은 다시 요청하지 않으므로 중단된 뒤 같은 명령을 다시 실행하면 이어서 받는다.
- 바뀐 자료 확인: `uv run chigis check-updates [--again]`. 경계 ZIP과 국가유산 목록만 `data/updates/<UTC 시각>/`에 새로 받아(요청 2건) 수집할 때와 같은 품질 검사를 거친 뒤 받아 둔 자료와 견준다. 경계는 유산 코드와 구역 종류별로 새로 생김, 없어짐, 모양(겹치지 않는 면적이 1㎡를 넘음), 이름과 지정 종류를 본다. 목록은 쓰는 유산의 갱신 시각과 존재 여부, 새로 나타난 경주시 항목을 본다. 결과(`data/updates/latest.json`)에는 이름·코드·면적·건수만 적고 좌표는 적지 않는다. 마지막 확인에서 20시간이 지나지 않았으면 요청하지 않고 지난 결과를 보인다. `data/raw`와 분석은 바꾸지 않는다.
- 갱신 시각이 달라진 유산은 `chigis fetch --force`만으로는 상세 정보를 다시 받지 않는다(보관한 상세 응답을 그대로 쓴다). `check-updates`가 알려 주는 `detail/<유산 코드>.xml`의 이름을 바꾼 뒤 `uv run chigis fetch --only khs_heritage_attributes --force`를 실행하면 목록과 그 유산만 다시 요청한다.
- OSM(`osm_gyeongju`)은 저장소의 스냅샷(`data/snapshots/osm_gyeongju/`)으로 만들며 서버에 요청하지 않는다. `--force`일 때만 Overpass API에 두 번(경계, 하천) 질의하고, 품질 검사를 통과한 자료만 스냅샷을 바꾼다. 서버가 실패하거나 자료가 검사에 걸리면 기존 스냅샷을 쓰고 경고와 기록(`details.fallback_reason`)을 남긴다. 거부(403·429)하면 대신하지 않고 즉시 멈춘다. 요청 간격은 10초 이상이다.
- 표고·토지피복은 공개 S3의 COG 타일에서 필요한 범위만 GDAL(`/vsicurl/`)로 읽는다. 이 요청은 명령 출력의 `요청 N건`에 들어가지 않는다. 타일 화소 격자를 그대로 잘라 옮기며(다시 표본화하지 않음), 요청 범위(경계의 경위도 범위 ±0.05°)가 바뀌거나 결과 파일이 달라졌을 때, 또는 `--force`일 때만 다시 읽는다.
- 사람이 관리하는 설명: `data/catalog/datasets.json`(커밋). 필드는 `dataset_id`, `title`, `source_org`, `source_url`, `license`, `license_status`(`confirmed`/`unconfirmed`), `attribution`, `valid_time`, `crs`, `geometry_type`, `record_unit`(수량의 단위. 건·화소·장), `spatial_resolution`, `data_status`, `sensitive_level`, `spatial_extent`(덮는 범위), `processing_crs`(처리할 때의 좌표계. 좌표를 쓰지 않는 자료는 `null`), `processing`(처리 과정), `position_error`(위치 오차나 제공 기관이 밝힌 정확도. 밝혀지지 않았으면 `null`), `in_analysis`(위험도·신뢰도·불확실성 계산에 쓰는지), `purpose`(쓰임), `exclusion_reason`(계산에 쓰지 않는 까닭. 쓰는 자료는 `null`), `notes`이며 값이 없으면 키를 빼지 않고 `null`로 둔다. `in_analysis`가 참인 자료가 분석이 실제로 읽는 자료와 같은지는 시험이 확인한다.
- 서버에 원본 폴더가 없을 때 쓰는 `data/catalog/status.json`에서는 `dataset_id`와 수집 상태만 읽는다. `dataset_id`가 겹치면 읽지 않는다.
- 수집 기록: `data/raw/<dataset_id>/manifest.json`(커밋하지 않음). 받은 시각, 파일별 SHA-256·크기·주소·`origin`(`downloaded`/`inherited`), 건수, 품질 검사 결과, 도구 버전을 담고 수집이 끝났을 때 마지막에 한 번 쓴다.
- 품질 검사(국가유산): `not_empty`, `required_fields`, `unique_code`, `code_format`, `crs`, `geometry_valid`, `bounds`, `area_consistency`, `count_change`, `attribute_join`.
- 품질 검사(OSM): `boundary_geometry`(유효한 MultiPolygon), `boundary_area`(1,350–1,450㎢), `heritage_inside_boundary`(지정·보호구역이 경계와 겹치지 않으면 경고와 목록), `waterway_count`(1,000건 이상), `waterway_names`(형산강·남천·북천), `waterway_length_inside`(경계 안 총 길이 기록), `count_change`.
- 품질 검사(표고): `coverage`(요청 범위를 모두 덮음), `margin_3km`(격자 계산이 읽는 범위에 값이 있음), `empty_values`, `value_range`(−50–1,500m), `cheomseongdae`(첨성대 둘레 30–60m). 토지피복: `coverage`, `known_codes`(WorldCover 코드와 0만), `nodata_ratio`(비율 기록).
- 품질 검사(후속 기능의 자료): 시가지 `values`, `coverage`, `overlap`, `built_up_inside`. 설명문 `korean_text`, `english_text`, `detail_no`, `boundary_listed`. 허용기준 `single_layer`, `required_fields`, `group_consistency`, `zone_name`, `heritage_code`, `boundary_criteria`. 논문 `papers_present`, `pdf_shape`, `list_match`.
- 각 검사는 `pass`/`warn`/`fail`이며 종합 점수는 만들지 않는다. `fail`이면 새 결과를 저장하지 않고 명령이 실패한다. `warn`은 저장하되 `GET /api/v1/datasets`와 명령 출력에 보인다.
- 화면과 보고서의 출처란은 `GET /api/v1/meta`의 `sources`(이름, 필수 고지, 수집일)를 그대로 보여 준다. 이용 조건을 확인했는지(`license_status`)와 품질 검사 결과(`quality`)는 `GET /api/v1/datasets`에 있으며, 화면의 "자료 품질과 이용 조건"(`/quality/`)이 그대로 보여 준다. 이용 조건을 확인하지 못한 데이터(`unconfirmed`)와 `warn`이 있는 데이터를 확인된 것처럼 표시하지 않는다.

## 5. 파생 데이터 (수집하지 않고 만드는 것)

`uv run python -m chigis.geo.build --data-dir <자료 폴더>`가 `data/raw`의 입력으로 `data/build/`에 만든다. `data/catalog/datasets.json`에는 넣지 않으며, 입력의 해시·결과의 해시·건수·피처 정의는 `data/build/features.json`에 있다.

### 5.1 `chigis_features_100m` — 100m 격자 피처

| 항목 | 내용 |
|---|---|
| 파일 | `data/build/features.parquet` (격자 하나가 한 행) |
| 입력 | `osm_gyeongju`, `cop_dem_glo30`, `esa_worldcover_2021` |
| 격자 | EPSG:5179의 100m 배수 격자. 중심이 경주시 경계 안이고 수면(WorldCover 80)이 절반 미만인 칸 |
| 열 | `cell_id`, `easting`·`northing`(왼쪽 아래 모서리, EPSG:5179), `lon`·`lat`(중심, EPSG:4326), 피처 10개: `elevation_m`, `slope_deg`, `relief_500m`, `tpi_500m`, `dist_water_m`, `dist_river_m`, `tree_fraction`, `crop_fraction`, `built_fraction`, `water_fraction`. 지질·토양·과거 하천·옛길·고지도·조사 이력은 `missing`(`features.json`)이며 값을 채우지 않는다 |
| 해상도 | 격자 100m. 표고에서 나온 값은 약 30m 표면 모형, 토지피복 비율은 10m 자료, 거리는 OSM 선에서 잰다. 격자 크기는 정확도를 보증하지 않는다 |
| 라이선스 | 입력의 라이선스와 고지를 따른다(1.3–1.5) |
| 상태·민감도 | `real`(실제 자료에서 계산한 파생값이며 관측값이 아니다) · 문화유산 좌표를 담지 않는다 |

### 5.2 `chigis_excluded_cells_100m` — 분석에서 뺀 격자

| 항목 | 내용 |
|---|---|
| 파일 | `data/build/excluded_cells.parquet` |
| 내용 | 경계 안이지만 수면이 절반 이상이라 분석에서 뺀 격자: `cell_id`, `easting`, `northing`, `reason`(`water`), `water_fraction` |
| 뜻 | 분석하지 않았다는 뜻이며 유적이 없다는 뜻이 아니다 |
| 라이선스·상태 | 입력을 따른다 · `real`(파생) |

### 5.3 `chigis_model_comparison` — 모델 비교 결과

| 항목 | 내용 |
|---|---|
| 파일 | `data/build/model_comparison.json` (`chigis compare-models`) |
| 입력 | `data/raw`의 자료와 `data/build`의 분석 결과. 분석 ID가 같을 때만 서버가 제공한다 |
| 내용 | 지금 방식, 랜덤 포레스트, XGBoost, 두 모델 평균의 공간 블록 검증 비율과 차이, 채택 기준의 결과. 집계 수치만 있고 좌표와 유산 이름은 없다 |
| 라이선스·상태 | 입력을 따른다 · `experimental`(실제 자료로 해 본 비교이며 위험도에는 쓰지 않는다) |

### 5.4 `chigis_heritage_graph` — 유산 관계 그래프

| 항목 | 내용 |
|---|---|
| 파일 | `data/graph/graph.json` (`python -m chigis.graph`) |
| 입력 | 국가유산청의 이름·설명문(1.2)과 지정·보호구역(1.1), 저장소의 이름 사전(`backend/src/chigis/graph/dictionary.json`) |
| 내용 | 유산 242건, 인물·절·문헌 199개, 설명문에 나온 언급 614건과 근거 문장, 구역이 겹치거나 500m 안에 있는 유산 쌍 716개([ADR-0010](DECISIONS/0010-heritage-graph.md)) |
| 해상도 | 위치는 지정구역 안의 한 점이다. 이미 공개된 지정유산만 담는다 |
| 라이선스·상태 | 입력을 따른다(설명문은 1.2) · `real`(실제 자료에서 규칙으로 뽑은 파생값. 이름을 잘못 이은 곳이 있을 수 있다) |

### 5.5 `chigis_georef_trial` — 옛 지도 자동 위치 맞춤 시험판

| 항목 | 내용 |
|---|---|
| 파일 | `data/georef/georef.json`, `georef.pmtiles` (`python -m chigis.georef`) |
| 입력 | 옛 지형도(1.7), 표고(1.4), 시 경계. 확인 지점 99곳은 저장소의 `backend/src/chigis/georef/summits.py`에 있다(AI가 그림에서 읽은 기호와 높이, 표고 자료의 봉우리) |
| 내용 | 자동 기준점, 일곱 변환의 비교, 확인 지점의 판정, 1km 오차 지도, 시험판 타일([ADR-0009](DECISIONS/0009-automatic-georeferencing.md)) |
| 라이선스·상태 | 입력을 따른다 · `experimental`(지도 화면의 과거 지도와 위험도에는 쓰지 않는다) |

### 5.6 `chigis_embedding_comparison` — 위성 임베딩 비교 결과

| 항목 | 내용 |
|---|---|
| 파일 | `data/embedding/embedding.json` (`python -m chigis.embedding`) |
| 입력 | 위성 임베딩(1.8), `data/raw`의 유산 경계, `data/build`의 분석 결과 |
| 내용 | 지금 방식, 둘레 값, 자기 칸 값의 공간 블록 검증 비율과 차이, 채택 기준의 결과. 집계 수치만 있고 좌표와 유산 이름은 없다 |
| 라이선스·상태 | 입력을 따른다 · `experimental`(위험도에는 쓰지 않는다) |

### 5.7 `chigis_address_places` — 주소마다의 자리

| 항목 | 내용 |
|---|---|
| 파일 | `data/address/address.json`, `addresses.parquet`, `lots.parquet` (`python -m chigis.address`) |
| 입력 | 주소와 지번(1.9), 건물 위치(1.10), 도로 모양과 번지(1.11), 시 경계(1.3). 사용자가 받은 위치정보요약DB가 있으면 그 출입구 좌표를 먼저 쓴다 |
| 내용 | 주소 77,855건의 자리와 그 근거(건물 출입구, 건물 근처, 어림, 범위만 앎), 열에 아홉이 드는 거리(100·150·300·500m), 확인한 시험의 결과([ADR-0013](DECISIONS/0013-address-search.md)) |
| 해상도 | 건물 근처 14.3%, 어림 65.5%, 동·리의 범위만 20.2%. 어림한 자리는 정확한 위치가 아니다 |
| 라이선스·상태 | 입력을 따른다. 도로 모양에서 나온 자리는 ODbL의 파생물이다 · `real`(실제 자료에서 규칙으로 계산한 파생값) · 위험도에는 쓰지 않는다 |

### 5.8 `chigis_oldmap_landuse` — 옛 지도에서 읽은 땅 쓰임

| 항목 | 내용 |
|---|---|
| 파일 | `data/oldmap/oldmap.json`, `oldmap.pmtiles`, `oldmap-symbols.pmtiles` (`python -m chigis.oldmap`) |
| 입력 | 옛 지형도(1.7)와 자동 위치 맞춤 시험판(5.5), 격자 피처(5.1), 토지피복(1.5) |
| 내용 | 100m 칸마다 옛 땅 쓰임 여섯 가지와 확실함, 지금의 땅, 변화. 논·황무지·작은 소나무·침엽수 기호의 자리. 시험 칸의 결과와 무작위 칸 500곳으로 잰 시 전체의 비율([ADR-0012](DECISIONS/0012-oldmap-reading.md)) |
| 저장소에 함께 둔 것 | `backend/src/chigis/oldmap/assets/`: 기호를 찾는 신경망의 가중치(0.7MB), 칸을 나누는 계수, 라벨. 라벨은 AI가 지도를 보고 읽었고 전문가의 검수를 받지 않았다 |
| 해상도 | 격자 100m. 옛 지도의 위치가 수십 m 어긋날 수 있어 칸 하나하나보다 넓은 모습을 본다 |
| 라이선스·상태 | 입력을 따른다 · `experimental`(위험도에는 쓰지 않는다) · 공개. 절, 왕릉, 성터 같은 유산의 기호는 찾지 않는다 |

### 5.9 `chigis_timeline` — 연도별 지수와 시가지

| 항목 | 내용 |
|---|---|
| 파일 | `data/timeline/timeline.json`, `timeline.pmtiles` (`python -m chigis.timeline`) |
| 입력 | 공식 분석이 읽는 다섯 자료(1.1–1.5)와 `data/build`, 연도별 시가지(1.13) |
| 내용 | 기준 해 일곱(1965, 1975, 1985, 1995, 2005, 2015, 2026)마다 그해까지 지정된 유산만으로 다시 계산한 점수, 해 사이의 차이, 지금 지수와의 순위상관, 그해 뒤에 지정된 유산이 있던 자리, 지금의 등급마다 시가지가 차지한 비율([ADR-0020](DECISIONS/0020-timeline-and-3d.md)) |
| 확인 | 만들 때마다 셋을 확인하고 하나라도 다르면 멈춘다: 2026년의 점수가 공식 지수와 모든 격자에서 같음, 연도 시험의 값이 공개한 `validation.json`과 같음, 분석 ID가 같음 |
| 해상도 | 격자 100m. 시가지의 원본 화소는 약 30m다 |
| 라이선스·상태 | 입력을 따른다 · `experimental`(위험도에는 쓰지 않는다) · 공개. 그해에 실제로 쓰던 지도가 아니다 |

### 5.10 `chigis_terrain` — 3D 지형 타일

| 항목 | 내용 |
|---|---|
| 파일 | `data/terrain/terrain.json`, `terrain.pmtiles` (`python -m chigis.terrain`) |
| 입력 | 표고(1.4) |
| 내용 | 화면 좌표의 높이 타일(줌 8–12, 높이는 0.25m 간격, 손실 없는 WebP). 자료가 덮지 않은 곳은 0m다 |
| 해상도 | 가장 큰 줌의 화소가 약 31m다. 원본보다 잘게 만들지 않는다 |
| 라이선스·상태 | 1.4를 따르며 화면에 1.4의 고지를 적는다 · `real`(실제 자료를 옮겨 담은 파생값) · 위험도에는 쓰지 않는다 |
