# CHIGIS 아키텍처

> 최종 수정: 2026-12-24 · 근거가 되는 결정은 [`DECISIONS/`](DECISIONS/)에 있다.

## 1. 한눈에 보기

```text
 공개 데이터                       backend/ (Python)                                  frontend/ (Next.js)
 ─────────────                     ──────────────────────────────────────────────     ────────────────────
 국가유산청 경계·속성 ─┐
 OSM 경계·수계        ─┼─ fetch ─▶ data/raw ─ build ─▶ data/build ─ serve ─┬─ /api/v1/*  ─▶ 상세 패널·구역 분석·보고서
 Copernicus DEM       ─┤   (저속·캐시·해시)   (격자·피처·점수)  (타일·표)  ├─ /tiles/*   ─▶ 지도 레이어(PMTiles)
 ESA WorldCover       ─┘                                                  └─ /          ─▶ 정적 화면(frontend/out)

 OpenFreeMap 배경지도 ────────────────────────────────────────────────────────────────▶ 화면에서만 사용, 실패 시 로컬 배경으로 대체
```

세 단계(`fetch` → `build` → `serve`)는 서로 독립적으로 실행한다. 외부 서비스는 `fetch`에서만 호출하며, 사용자 요청을 처리하는 중에는 호출하지 않는다.

## 2. 구성 요소

| 구성 | 기술 | 역할 |
|---|---|---|
| 화면 | Next.js 16(정적 내보내기), React 19, TypeScript 6.0, Tailwind 4 | QGIS 스타일 레이아웃, 레이어·상세·구역·보고서 화면 |
| 지도 | MapLibre GL JS 6, PMTiles, Terra Draw | 13만 격자 벡터 타일 표시, 구역 그리기와 편집(그릴 때만 불러옴) |
| 상태 | Zustand | 레이어 표시, 선택 격자, 개발 구역 |
| API | Python 3.13, FastAPI, Pydantic | 조회·분석 API, 타일과 화면 제공 |
| 공간 처리 | GeoPandas, Shapely, pyproj, Rasterio, NumPy, SciPy | 수집, 품질 검사, 격자, 피처, 점수 |
| 저장 | 파일(원본 + 해시 목록, 격자 표, PMTiles) | 서버는 데이터베이스 없이 파일만 읽는다. PostGIS는 관계 그래프를 만들 때만 선택해서 쓴다([ADR-0010](DECISIONS/0010-heritage-graph.md)) |

## 3. 디렉터리

```text
backend/            Python 패키지 chigis (address, alternatives, api, catalog, compare, embedding, geo, georef, graph, histmap, i18n, ingest, laws, literature, mapdata, oldmap, ops, region, risk, store, terrain, timeline, workflow, zone, cli)
frontend/           Next.js 앱 (src/app, src/components, src/lib)
data/catalog/       데이터셋 메타데이터                         커밋함
data/snapshots/     경계·하천, 주소·건물 위치·도로 스냅샷       커밋함
data/raw/           내려받은 원본과 해시 목록                   커밋하지 않음
data/build/         격자·점수·타일 등 파생 산출물               커밋하지 않음
data/address/       주소마다의 자리(주소 찾기)                  커밋하지 않음
data/histmap/       과거 지도 타일(선택)                        커밋하지 않음
data/graph/         유산 관계 그래프(선택)                      커밋하지 않음
data/georef/        옛 지도 자동 위치 맞춤 시험판(선택)         커밋하지 않음
data/oldmap/        옛 지도에서 읽은 땅 쓰임(선택)              커밋하지 않음
data/embedding/     위성 임베딩 비교 결과(선택)                 커밋하지 않음
data/timeline/      연도별 변화 결과(선택)                      커밋하지 않음
data/terrain/       3D 지형 결과와 타일(선택)                   커밋하지 않음
data/literature/    문헌 검색 결과(선택)                        커밋하지 않음
data/laws/          법령·고시 확인 결과(선택)                   커밋하지 않음
data/runs/          분석 기록(선택)                             커밋하지 않음
data/workflow/      검토 업무 기록(선택)                        커밋하지 않음
data/updates/       자료 변경 확인이 새로 받은 파일과 결과     커밋하지 않음
docs/               설계·데이터·모델·한계·시연 문서
```

화면의 공통 모듈은 여섯 가지다. 화면마다 따로 만들지 않고 함께 쓴다.

| 모듈 (`frontend/src`) | 역할 |
|---|---|
| `lib/api` | 서버 요청, 응답의 형식 확인, 오류 구분(연결 실패, 시간 초과, 서버 오류, 형식 오류) |
| `lib/metrics` | 세 지표의 색과 점무늬, 점수가 들어가는 등급, 범례 문구 |
| `lib/format` | 점수, 면적, 거리, 날짜 표기 |
| `components/ui` | 등급 표시, 막대, 접는 항목, 안내 상자 같은 표시 요소 |
| `components/screen-map` | 첫 지도 말고 다른 화면(개발 대안, 옛 지도)이 쓰는 지도 틀. 배경지도, 눌러 고르기, 키보드, 범위 맞추기 |
| `lib/map/overlays` | 지도에 그림을 더하는 곳. 배경지도를 바꾸면 레이어가 모두 지워지므로 등록한 그림을 다시 넣는다([ADR-0007](DECISIONS/0007-screen-structure-and-location-privacy.md)) |

화면마다 계산과 문구는 `lib/`에, 표시는 `components/`에 같은 이름의 폴더로 둔다: `cell-evidence`(점수의 근거), `zone`(개발 구역), `compare`(구역 비교. 백엔드의 `chigis.compare`는 모델 비교라 서로 다르다), `alternatives`(개발 대안. 계획과 버전은 브라우저 저장소와 파일에만 있다), `report`(보고서), `histmap`(과거 지도), `quality`(자료 품질과 이용 조건). 그린 구역은 이 브라우저의 저장소(localStorage)에만 있고, 서버에는 분석을 요청할 때만 보낸다. 구역 파일(GeoJSON)을 읽고 쓰는 일도 화면이 하며(`lib/zone/geojson/`) 서버를 거치지 않는다.

`data/build/`의 격자 파일은 `chigis.geo.build`가 세 개를 함께 만든다.

| 파일 | 내용 |
|---|---|
| `features.parquet` | 분석 격자 131,358개의 위치와 지형·하천·토지피복 피처 10개 |
| `excluded_cells.parquet` | 수면이 절반 이상이라 분석에서 뺀 격자 8,668개 |
| `features.json` | 피처 정의, 처리 방식, 입력 파일과 위 두 표의 SHA-256 |

입력이 같으면 두 표는 바이트까지 같다. 다음 단계는 읽기 전에 `verify_outputs`로 세 파일이 한 번의 실행 결과인지 확인한다.

나머지 파일은 다음 단계가 만든다.

| 파일 | 만드는 곳 | 내용 |
|---|---|---|
| `risk.parquet` | `chigis.risk` | 격자별 세 지표, 유형별 점수, 요소와 감점, 가까운 유산 |
| `risk_model.json` | `chigis.risk` | 매개변수, 등급 정의, 유산 목록, 한계, 입력 파일의 SHA-256 |
| `validation.json` | `chigis.risk` | 공간 블록 검증 결과. 검증을 건너뛰면 없다 |
| `model_comparison.json` | `chigis.compare` | 기계학습 모델과의 비교. `chigis compare-models`를 따로 실행할 때만 생기고, `chigis build`는 만들지도 지우지도 않는다. manifest에 없다 |
| `tiles/grid.pmtiles`, `tiles/*.geojson` | `chigis.mapdata` | 격자 벡터 타일과 참고 레이어 5개([API 2장](API.md)) |
| `context.gpkg` | `chigis.mapdata` | 서버가 계산에 쓰는 시 경계와 지정·보호구역(EPSG:5179, 원본 정밀도) |
| `manifest.json` | 마지막 단계 | 모든 파일의 SHA-256. 산출물을 바꾸기 전에 지우고 모두 끝난 뒤에 쓴다 |

**분석 ID**(`R1-`와 10자리)는 결과를 정하는 것만으로 만든다. 격자 표 두 개의 SHA-256, 지정유산과 시 경계에서 읽은 내용, 모든 매개변수, 모델 버전이다. GeoPackage는 다시 저장하기만 해도 파일이 달라지므로 파일이 아니라 읽은 내용을 쓴다. 그래서 자료를 다시 받아도 내용이 같으면 ID, `risk.parquet`, `validation.json`이 같다. 원본 파일의 SHA-256과 수집일은 출처를 확인할 수 있게 `manifest.json`과 `risk_model.json`에 따로 남긴다.

[모델 카드](MODEL_CARD.md)는 `chigis model-card`가 분석 결과로 만든다. 손으로 고치지 않는다. `chigis model-card --check`는 문서가 지금 결과와 같은지 확인한다. 점수가 같아도 결과를 다른 날 다시 만들었으면 실행 날짜가 적힌 줄이 다르다고 알린다.

[모델 비교](MODEL_COMPARISON.md)는 `chigis compare-models`가 만든다. 비교를 시작하기 전에 지금 방식의 값이 `validation.json`과 모든 자리에서 같은지 확인하고, 다르면 멈춘다. `scikit-learn`과 `xgboost-cpu`는 `models` 의존성 묶음에 있고 이 명령에서만 가져오므로 서버와 `chigis build`에는 필요 없다.

서버는 분석 결과를 `data/build`와 `data/catalog`에서만 읽는다. manifest가 없거나 파일의 해시가 다르면 섞인 결과를 보여 주지 않고 "분석 데이터가 아직 없습니다"(503)로 답한다. 결과를 다시 만들면 서버를 다시 켜지 않아도 새 결과로 바뀐다. 분석은 그대로 두고 지도 자료만 다시 만들 때는 `backend`에서 `uv run python -m chigis.mapdata`를 쓴다.

과거 지도(`data/histmap/`)는 `chigis.histmap`이 따로 만드는 보기 전용 그림이다. 분석의 입력이 아니어서 분석 ID와 manifest에 들어가지 않고, 없어도 나머지는 그대로 동작한다. 서버는 `history.json`에 적힌 크기와 SHA-256이 타일 파일과 같을 때만 내준다.

주소 찾기(`data/address/`)는 `python -m chigis.address`가 스냅샷 세 개로 만든다. 위치를 정하는 데만 쓰고 분석의 입력이 아니어서 분석 ID와 manifest에 들어가지 않는다. 서버는 처음 찾을 때 표를 메모리에 올리고(약 0.6초), 파일이 바뀌면 다시 읽는다. 찾는 글자는 서버 안에서만 쓰며 로그에서 가린다([ADR-0013](DECISIONS/0013-address-search.md)).

### 도시 프로필

자료를 받고 확인하고 분석할 때 쓰는 값 가운데 경주시에만 맞는 것은 `backend/src/chigis/region/profiles/gyeongju.json` 한 파일에 있다([ADR-0018](DECISIONS/0018-remaining-follow-up-features.md) 결정 3). 화면의 지도 범위, 옛 지도, 문헌 이름표처럼 경주시의 자료에 딸린 것은 저마다의 자리에 있다.

| 묶음 | 내용 |
|---|---|
| `names` | 문장에 넣는 이름과 소속 시·도 |
| `khs` | 국가유산청의 시·군·구 코드와 시·도 코드, 옮겨 둔 유물로 보는 박물관 이름 |
| `osm` | 행정경계의 번호, 하천을 요청하는 범위 |
| `tiles` | 표고, 토지피복, 위성 임베딩에서 받을 타일 |
| `checks` | 받은 자료를 확인하는 기준: 경위도 범위, 면적, 하천 수와 이름, 표고를 견줄 지점 |

- 읽을 때 형식을 확인하고, 모르는 칸이나 앞뒤가 맞지 않는 범위가 있으면 멈춘다. 값은 분석 ID의 계산에 넣지 않는다. 넣으면 이미 공개한 ID가 바뀐다.
- 코드는 쓰는 때마다 `region.current()`로 읽는다. 문장에 이름을 넣을 때는 `region.particle()`로 받침에 맞는 조사를 고른다.
- `CHIGIS_REGION`(기본 `gyeongju`)으로 고른다. `.env`는 읽지 않고 환경변수만 읽는다. 모르는 이름이면 서버와 `chigis build`는 이전 결과를 건드리기 전에 멈춘다. 지금은 경주시의 프로필만 있다.

### 후속 기능의 결과

아래 표의 기능은 저마다 명령 하나가 결과 파일 하나를 만들고 서버는 읽기만 한다([ADR-0008](DECISIONS/0008-follow-up-features.md)). 요청할 때 계산하거나 기록하는 세 가지 예외(개발 대안, 문헌 검색의 질문, 업무 흐름)는 [ADR-0018](DECISIONS/0018-remaining-follow-up-features.md)에 있다. 위험도·신뢰도·불확실성에는 쓰지 않으며, 결과가 없으면 그 기능의 화면만 나오지 않는다.

| 명령 | 만드는 것 | 내용 |
|---|---|---|
| `python -m chigis.graph` | `data/graph/graph.json` | 설명문에 나온 인물·절·문헌, 가까운 유산의 관계([ADR-0010](DECISIONS/0010-heritage-graph.md)). PostGIS가 있으면 공간 관계를 SQL로 계산하고 Shapely의 결과와 같은지 확인한다 |
| `python -m chigis.georef` | `data/georef/georef.json`, `georef.pmtiles` | 옛 지도의 자동 기준점, 일곱 변환의 비교, 오차 지도, 시험판 타일([ADR-0009](DECISIONS/0009-automatic-georeferencing.md)) |
| `python -m chigis.oldmap` | `data/oldmap/oldmap.json`, `oldmap.pmtiles`, `oldmap-symbols.pmtiles` | 옛 지도의 기호를 찾아 100m 칸의 땅 쓰임을 읽고 지금의 토지피복과 견줌([ADR-0012](DECISIONS/0012-oldmap-reading.md)). `georef`의 결과가 먼저 있어야 한다. 신경망의 계산은 NumPy로 하므로 딥러닝 도구가 필요 없다 |
| `python -m chigis.embedding` | `data/embedding/embedding.json`, [위성 임베딩 비교](EMBEDDING_COMPARISON.md) | 사전학습 위성 임베딩의 전이학습을 지금 방식과 비교([ADR-0011](DECISIONS/0011-satellite-embedding-comparison.md)) |
| `python -m chigis.timeline` | `data/timeline/timeline.json`, `timeline.pmtiles` | 그해까지 지정된 유산만으로 다시 계산한 일곱 해(1965–2026)의 지수, 두 해의 차이, 연도별 시가지([ADR-0020](DECISIONS/0020-timeline-and-3d.md)). 2026년의 계산이 공식 지수와 격자 하나라도 다르면 결과를 쓰지 않는다 |
| `python -m chigis.terrain` | `data/terrain/terrain.json`, `terrain.pmtiles` | 표고 자료를 높이 타일로 바꾼 것. 지도의 3D 보기에만 쓴다([ADR-0020](DECISIONS/0020-timeline-and-3d.md)) |

- 결과 파일을 읽는 코드는 하나(`chigis/results.py`)를 함께 쓴다. 파일이 없으면 `available: false`, 있는데 형식이 다르면 503이다.
- 타일이 함께 있는 결과(`timeline`, `terrain`)는 `chigis/results_tiles.py`를 함께 쓴다. 문서에 적은 크기·SHA-256과 타일 파일이 다르면 타일을 내주지 않는다.
- 명령은 임시 파일에 다 쓴 뒤 바꿔 넣는다. 도중에 멈추면 이전 결과가 남는다. 같은 입력으로 다시 만들면 계산한 값이 같다.

## 4. 좌표계

| 용도 | CRS | 비고 |
|---|---|---|
| 분석·격자·거리·면적 | EPSG:5179 (KGD2002 / Unified CS, 미터) | 국가유산청 공식 경계와 동일. 경주시 면적이 측지 계산과 0.02% 차이 |
| API·GeoJSON 교환 | EPSG:4326 | 경도, 위도 순서 |
| 지도 표시 | EPSG:3857 | MapLibre와 타일이 처리 |
| 옛 지형도의 원본 | EPSG:4301(도쿄 측지계) | `chigis.histmap`이 타일을 만들 때 EPSG:3857로 바꾼다. 분석에는 쓰지 않는다 |
| 위성 임베딩의 원본 | EPSG:32652 (UTM 52N) | 화소를 옮기지 않고 격자 중심을 이 좌표로 바꿔 둘레의 화소를 고른다 |

## 5. API 개요 (v1)

요청과 응답의 자세한 형식은 [API.md](API.md)에 있다.

| 메서드·경로 | 내용 | 작업 |
|---|---|---|
| `GET /api/v1/health` | 서버 상태, 버전, 분석 데이터 준비 여부 | ENV-001 |
| `GET /api/v1/datasets` | 데이터 카탈로그(출처·라이선스·수집일·CRS·상태) | DATA-001 |
| `GET /api/v1/meta` | 분석 ID·시점·모델 버전, 격자, 레이어, 등급 정의, 한계 | API-001B |
| `GET /api/v1/cells/{cell_id}` | 격자 상세: 세 지표, 유형별 점수, 요인별 근거 | API-001B |
| `GET /api/v1/cells/at?lon=&lat=` | 좌표로 격자 상세 조회 | API-001B |
| `POST /api/v1/zones/analyze` | 개발 구역과 조건을 받아 면적·내부·주변 요약 ([ADR-0006](DECISIONS/0006-zone-analysis.md)) | 계산 ZONE-001A, 제공 API-001B |
| `GET /api/v1/addresses`, `GET /api/v1/addresses/search?q=` | 주소 자료의 요약, 도로명주소·지번·건물 이름으로 자리 찾기 | ADDR-001 |
| `GET /tiles/grid.pmtiles` | 격자 벡터 타일(범위 요청 지원) | 생성 API-001A, 제공 API-001B |
| `GET /tiles/{경계·하천·지정유산}.geojson` | 지도에 겹쳐 보는 참고 레이어 | 생성 API-001A, 제공 API-001B |
| `GET /api/v1/history-map`, `GET /tiles/history.pmtiles` | 옛 지형도의 정보와 타일(보기 전용) | HIST-001 |
| `GET /api/v1/graph` | 유산 관계 그래프 | GRAPH-001 |
| `GET /api/v1/heritage-names` | 유산 코드별 영어 이름(비공식) | I18N-002 |
| `GET /api/v1/georef`, `GET /tiles/georef.pmtiles`, `POST /api/v1/georef/fit` | 자동 위치 맞춤의 결과와 타일, 고친 기준점으로 다시 계산(저장하지 않음) | GEOREF-001 |
| `GET /api/v1/oldmap`, `GET /tiles/oldmap.pmtiles`, `GET /tiles/oldmap-symbols.pmtiles` | 옛 지도에서 읽은 땅 쓰임, 변화, 시험의 결과와 타일 두 개 | MAPAI-001 |
| `GET /api/v1/embedding` | 위성 임베딩 비교 결과 | EMBED-001 |
| `GET /api/v1/timeline`, `GET /tiles/timeline.pmtiles` | 연도별 변화의 결과와 타일 | SCAF-003A |
| `GET /api/v1/terrain`, `GET /tiles/terrain.pmtiles` | 3D 지형의 결과와 타일 | SCAF-003A |
| `GET /api/v1/literature`, `GET /api/v1/laws`, `GET /api/v1/runs` | 문헌 검색, 법령과 규제, 분석 기록의 결과 | SCAF-003A |

오류 응답은 모든 경로에서 같은 형식이다. `message`는 한국어가 기본이고 요청이 영어를 먼저 원하면 영어다. 실패를 빈 성공 응답으로 돌려주지 않는다.

서버가 만드는 글은 응답을 보낼 때 `Accept-Language`에 따라 영어로 옮긴다(`chigis/i18n`). 결과 파일과 분석 ID는 언어와 관계없다([ADR-0014](DECISIONS/0014-two-languages.md)).

```json
{ "error": { "code": "outside_study_area", "message": "선택한 위치는 경주시 분석 범위 밖입니다.", "details": null } }
```

## 6. 세 지표의 분리

위험도, 데이터 신뢰도, 예측 불확실성은 계산 코드, 저장 필드, API 필드, 지도 레이어, 범례가 모두 따로 있다. 하나의 값으로 합치지 않는다. 산출 방식은 [ADR-0004](DECISIONS/0004-risk-index.md)를 따른다.

지도에서도 한 번에 한 지표만 보인다. 색, 위치 정보 처리, 보고서를 여는 방식은 [ADR-0007](DECISIONS/0007-screen-structure-and-location-privacy.md)에 있다.

## 7. 장애 대응

| 상황 | 동작 |
|---|---|
| 배경지도(OpenFreeMap) 응답 없음 | 로컬 단색 배경과 자체 경계·수계 레이어로 계속 동작하고 안내를 표시 |
| 분석 데이터 미생성 | `health.data_ready=false`, 조회 API는 503과 생성 방법 안내 |
| 공공 데이터 서버의 연결 거부 | 수집기가 즉시 멈추고 받은 데이터까지 보존, 다음 실행에서 이어받기 |
