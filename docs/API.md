# API와 지도 자료 형식 (v1)

> 화면과 서버가 주고받는 형식을 정한다. 형식을 바꿀 때는 이 문서를 먼저 고친다.  
> 예시에 나온 값은 형식을 설명하기 위한 것이며 실제 분석 결과가 아니다.

## 1. 공통 규칙

- 좌표는 EPSG:4326이고 **경도, 위도** 순서다. 길이는 m, 면적은 ㎡다. 자세한 것은 [좌표계](#좌표계)에 있다.
- 점수는 0–100이고 소수 첫째 자리까지 준다. 둘째 자리 아래는 **버린다.** 반올림하면 84.96점이 "85.0 보통"으로 보여 등급과 어긋난다. 면적과 거리는 반올림한다.
- 값이 없으면 키를 빼지 않고 `null`을 준다. `null`이 될 수 있는 항목은 [이 장 끝의 표](#null이-될-수-있는-항목)에 있는 것뿐이다.
- 등급은 1(매우 낮음)부터 5(매우 높음)까지다. 경계값은 위 등급에 속한다.
- 위험도, 신뢰도, 불확실성은 언제나 서로 다른 항목이다.
- `environment`(종합 환경 유사도)는 위험도를 이루는 요소 가운데 **지형 조건만** 따로 본 상대 순위다. 알려진 유산과의 거리는 쓰지 않는다. 네 번째 지표가 아니므로 등급 이름과 경계는 위험도의 것을 쓴다. 알려진 유산에서 먼 곳을 볼 때 위험도와 함께 보여 준다([ADR-0004](DECISIONS/0004-risk-index.md)).
- 유형 코드: `tomb`(고분·묘), `buddhist`(불교유산), `fortress`(성곽·관아), `living`(생활·생산·기타)
- 오류 형식은 [아키텍처 5장](ARCHITECTURE.md)과 같다.
- 글은 `Accept-Language`에 따라 한국어나 영어로 온다. 규칙은 [12장](#12-언어)에 있고, 이 문서의 예시는 한국어다.

| 상태 | `code` | 언제 |
|---|---|---|
| 404 | `outside_study_area` | 경주시 경계 밖의 위치 |
| 404 | `water_cell` | 경계 안이지만 수면이라 분석하지 않은 위치 |
| 404 | `cell_not_found` | 없는 격자 ID |
| 404 | `not_found` | 없는 지도 파일 |
| 413 | `request_too_large` | 요청 본문이 `CHIGIS_MAX_BODY_KB`(기본 512KB)보다 큼. 모든 요청에 적용한다 |
| 416 | `range_not_satisfiable` | 지도 파일 밖을 가리키거나 형식이 틀린 범위 요청 |
| 422 | `validation_error` | 요청 형식 오류(경도 ±180, 위도 ±90 밖의 값 포함). `details`는 앞의 100개까지만 적는다 |
| 429 | `too_many_requests` | 이미 `CHIGIS_MAX_CALCULATIONS`(기본 2)건을 계산하고 있음. `zones/analyze`, `alternatives/analyze`, `georef/fit`을 합쳐 센다. 기다리지 않고 바로 답하며 `Retry-After: 5`가 붙는다 |
| 503 | `data_not_ready` | 분석 결과를 아직 만들지 않음. `meta`는 모델 비교 결과(`model_comparison.json`)를 읽을 수 없을 때도, `history-map`은 과거 지도 파일이 깨졌을 때도, [10장](#10-후속-기능의-결과)의 결과 주소와 그 타일은 결과 파일을 쓸 수 없을 때도 이 코드를 쓰며, 안내 문구가 다르다 |

### 좌표계

| 어디 | 좌표계 | 적는 법 |
|---|---|---|
| 요청과 응답의 좌표(`lon`·`lat`, `geometry`, `polygon`, `center`, `bounds`) | EPSG:4326 | 도. 경도, 위도 순서 |
| 면적과 거리(`_m2`, `_m`으로 끝나는 값) | EPSG:5179에서 계산 | ㎡, m |
| 격자 ID, 격자 타일의 `e`·`n` | EPSG:5179 | 격자 왼쪽 아래의 m 좌표(타일은 100으로 나눈 값) |
| 참고 레이어(GeoJSON), 구역 파일 | EPSG:4326(RFC 7946) | 도. 경도, 위도 순서 |
| 벡터 타일과 그림 타일 | EPSG:3857 | 화면에 그릴 때만 쓴다. 이 좌표로 면적이나 거리를 재지 않는다 |
| 옛 지도의 화소(`pixel`) | 원본 도엽 | 좌표계가 아니라 그림의 자리다 |

- 요청에는 좌표계를 적는 칸이 없다. 언제나 경위도로 읽고, 좌표계를 짐작해 바꾸지 않는다. `geometry`에 `crs`를 넣거나 m 단위 좌표를 보내면 422 `validation_error`다.
- 구역의 면적과 겹침은 서버가 경위도의 변을 잘게 나눈 뒤 EPSG:5179로 바꿔 계산한다. 화면이 그리는 동안 보여 주는 면적은 참고용이다.
- 100m 격자는 **계산하는 단위**이지 자료나 결과의 위치가 100m까지 맞는다는 뜻이 아니다. 자료마다 알려진 위치 오차는 [데이터 카탈로그](DATA_CATALOG.md)와 `datasets`의 `position_error`에 있다.

### 서버 설정

환경변수나 저장소 루트의 `.env`에 적는다. 주소·포트·폴더 설정은 `.env.example`에 있다.

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `CHIGIS_MAX_BODY_KB` | 512 | 요청 본문의 크기 한도(KB, 1 이상). 길이를 알리지 않고 보내면(chunked) 받은 바이트를 센다 |
| `CHIGIS_MAX_CALCULATIONS` | 2 | 동시에 도는 계산의 수(1 이상) |
| `CHIGIS_PRELOAD` | `false` | `true`면 요청을 받기 전에 분석 결과와 주소 색인을 읽는다. 읽지 못해도 서버는 켜진다. `false`면 처음 필요할 때 읽는다 |
| `CHIGIS_WORKFLOW_DB` | 비움 | 검토 업무 기록을 담을 데이터베이스 파일. 비우면 업무 흐름 기능이 꺼진다. 상대 경로는 서버를 실행한 폴더가 기준이다 |
| `CHIGIS_DATABASE_URL` | 비움 | PostgreSQL 접속 주소. 지식 그래프를 PostGIS로 만들 때와 문헌 검색을 pgvector로 할 때 쓴다. 비밀번호가 들어가며 로그와 오류 문장에 드러내지 않는다 |
| `CHIGIS_LITERATURE_PGVECTOR` | `false` | `true`이고 `CHIGIS_DATABASE_URL`이 있으면 문헌 검색을 데이터베이스로 한다 |

### `null`이 될 수 있는 항목

여기에 없는 항목은 언제나 값이 있다. 화면은 표에 있는 항목이 `null`이어도 정상 응답으로 다룬다.

| 주소 | 항목 | 언제 |
|---|---|---|
| `meta` | `validation` | 검증을 건너뛰고 만든 분석 |
| `meta` | `validation` 안의 모든 `site_percent`, `low`, `high` | 셀 유산이 없으면 셋 다, `comparisons`의 `random`은 `low`와 `high` |
| `meta` | `sources[].retrieved_at` | 수집 기록이 없음 |
| `meta` | `model_comparison` | 모델 비교(`chigis compare-models`)를 실행하지 않았거나, 비교 결과가 지금 분석의 것이 아님 |
| `meta` | `model_comparison` 안의 `site_percent`, `low`, `high` | 셀 유산이 없음 |
| `cells` | `types[].components[].factors[]`의 `range_min`, `range_max` | 첫 구간은 아래 끝이, 마지막 구간은 위 끝이 없음 |
| `cells` | `types[].components[].factors[]`의 `site_percent`, `area_percent` | 비율을 셀 유산이나 면적이 없음 |
| `cells`, `zones` | `heritage.nearest` | 지정·보호구역 자료가 하나도 없음 |
| `cells`, `zones` | `heritage`의 `overlaps[]`, `nearby[]`, `nearest`에 있는 `type`, `era` | 자연유산처럼 유형을 정하지 않은 유산, 시대가 적히지 않은 유산 |
| `zones` | `surroundings`의 `risk`, `environment`, `types`, `confidence`, `uncertainty` | 둘레에 분석할 육지가 없음(다섯 항목이 함께 `null`) |
| `zones` | `impact.conditions`의 면적·층수·깊이 5개 | 입력하지 않음 |
| `zones` | `impact.excavation_volume_m3` | 굴착 깊이를 입력하지 않음 |
| `zones` | `impact.avoidable_by_layout` | '높음' 이상 구간이 없음 |
| `datasets` | `source_url`, `license`, `attribution`, `valid_time`, `crs`, `geometry_type`, `spatial_resolution`, `position_error`, `notes` | 카탈로그에 적지 않음(모르는 값) |
| `datasets` | `processing_crs` | 좌표를 쓰지 않는 자료 |
| `datasets` | `exclusion_reason` | 계산에 쓰는 자료(`in_analysis`가 `true`) |
| `datasets` | `retrieved_at`, `record_count`, `quality`, `problem` | [5장](#5-get-apiv1datasets) 참고 |
| `georef`, `graph`, `oldmap`, `embedding`, `timeline`, `terrain`, `literature`, `laws`, `runs` | `result` | 결과를 아직 만들지 않음([10장](#10-후속-기능의-결과)) |
| `addresses` | `result`, `result.official`, `result.places[].within_m`, `result.sources[].valid_time` | 주소 자료를 만들지 않음, 공식 파일을 쓰지 않음, 거리를 밝히지 않는 근거, 기준일을 모름([11장](#11-주소로-위치-찾기)) |
| `addresses/search` | `query`, `query.number`, `matches[].matched_lot`, `matches[].building_name`, `matches[].place`의 `lon`·`lat`·`within_m`·`area_name` | [11장](#11-주소로-위치-찾기)의 설명대로 |

## 2. 지도 자료

`GET /tiles/{파일}`. 주소는 `meta.layers`에서 얻고, 화면에서 직접 만들지 않는다. 주소 뒤의 `?v=`는 **그 파일 내용의 SHA-256 앞 12자리**다. 내용이 바뀌면 주소도 바뀌어 화면이 새 파일을 받고, 바뀌지 않은 파일은 브라우저에 저장된 것을 그대로 쓴다. 분석 ID를 쓰지 않는 이유는 지도 자료만 다시 만들면 분석 ID가 그대로이기 때문이다. `v`가 지금 파일과 다르거나 없으면 저장하지 않고 매번 확인하게 한다(`no-cache`).

PMTiles를 읽는 데 필요한 범위 요청은 구간 하나를 지원한다(206). 구간이 여러 개면 전체를 보낸다(200).

### `grid.pmtiles` · 벡터 타일 레이어 `grid` · 줌 8–13

HTTP 범위 요청(206)을 지원한다.

| 속성 | 형식 | 내용 |
|---|---|---|
| `e`, `n` | 정수 | 격자 왼쪽 아래 좌표 ÷ 100. 격자 ID는 `100m_E{e×100}_N{n×100}` |
| `risk`, `confidence`, `uncertainty` | 정수 0–100 | 소수점 아래를 **버린** 값 |
| `environment` | 정수 0–100 | 종합 환경 유사도. 소수점 아래를 버린 값 |
| `tomb`, `buddhist`, `fortress`, `living` | 정수 0–100 | 유형별 위험도. 소수점 아래를 버린 값 |

등급 경계가 모두 정수라서, 버린 값으로 등급을 나눠도 서버의 등급과 같다. 반올림하면 달라진다.

### 참고 레이어 · GeoJSON

| 파일 | 기하 | 속성 |
|---|---|---|
| `boundary.geojson` | 선 | 없음 |
| `excluded.geojson` | 면 | `reason`(`water`). 경계 안이지만 분석하지 않은 격자를 합친 면. '매우 낮음'과 헷갈리지 않도록 빗금으로 표시한다 |
| `waterways.geojson` | 선 | `kind`(`river`, `stream`, `canal`), `name` |
| `heritage.geojson` | 면 | `code`, `name`, `designation`(국보, 사적 등), `zone`(`designated`, `protection`), `type`(유형 코드. 자연유산 등은 `null`) |
| `heritage_points.geojson` | 점 | 위와 같음. 유산마다 1개. 절반이 900㎡보다 작아 넓은 축척에서 면이 보이지 않으므로 점으로 표시할 때 쓴다 |

지정·보호구역만 담는다. 비지정 유적의 위치는 넣지 않는다.

### `history.pmtiles` · 과거 지도 · 래스터 타일 · 줌 9–14

`GET /tiles/history.pmtiles`. 분석 결과가 아니라 따로 만드는 배경 그림이며, 주소는 [9장](#9-get-apiv1history-map)의 `tiles.url`에서 얻는다. 한 장이 512px인 회색 WebP이고 시 경계 밖과 바다는 투명하다. 범위 요청, ETag, `?v=`의 규칙은 다른 지도 자료와 같다. 만들지 않았으면 404 `not_found`, 파일이 깨졌거나 기록과 다르면 503 `data_not_ready`다.

## 3. `GET /api/v1/meta`

```json
{
  "analysis": {
    "analysis_id": "R1-0a1b2c3d4e",
    "created_at": "2026-12-20T03:00:00Z",
    "model_version": "risk-1.0",
    "feature_set_version": "features-1.0",
    "data_status": "experimental"
  },
  "study_area": { "name": "경주시", "bounds": [128.97, 35.633, 129.555, 36.08], "land_area_m2": 1313580000 },
  "grid": { "cell_size_m": 100, "crs": "EPSG:5179", "cell_count": 131358 },
  "layers": {
    "grid": { "url": "/tiles/grid.pmtiles?v=7c1e09b2d4f6", "min_zoom": 8, "max_zoom": 13 },
    "boundary": { "url": "/tiles/boundary.geojson?v=2b8d5e3f1a90" },
    "excluded": { "url": "/tiles/excluded.geojson?v=e40a7f92c6b1" },
    "waterways": { "url": "/tiles/waterways.geojson?v=95d3c8a1f07e" },
    "heritage": { "url": "/tiles/heritage.geojson?v=0f6b2e7d9c34" },
    "heritage_points": { "url": "/tiles/heritage_points.geojson?v=a81c4d5e6f72" }
  },
  "metrics": [
    {
      "key": "risk",
      "name": "종합 위험도",
      "description": "경주시 안에서 문화유산 관련 신호가 강한 순서",
      "classes": [{ "level": 1, "label": "매우 낮음", "min": 0, "max": 35 }]
    }
  ],
  "heritage_types": [
    { "key": "tomb", "name": "고분·묘", "site_count": 43, "weight": 0.2,
      "components": ["environment", "proximity"], "small_sample": false }
  ],
  "validation": {
    "method": "5km 블록을 하나씩 빼고 다시 계산",
    "site_count": 236, "block_count": 36, "buffer_m": 1000, "interval_percent": 90,
    "captured": [{ "area_percent": 15, "site_percent": 51.0, "low": 31.1, "high": 64.3 }],
    "comparisons": [
      { "key": "proximity_only", "name": "근접도만 쓴 경우", "captured": [{ "area_percent": 15, "site_percent": 55.0, "low": 33.0, "high": 68.0 }] }
    ],
    "by_distance": [
      {
        "buffer_m": 3000,
        "full": [{ "area_percent": 15, "site_percent": 26.0, "low": 17.0, "high": 33.0 }],
        "proximity_only": [{ "area_percent": 15, "site_percent": 17.0, "low": 4.0, "high": 29.0 }],
        "environment_only": [{ "area_percent": 15, "site_percent": 29.0, "low": 23.0, "high": 36.0 }]
      }
    ],
    "by_year": [
      {
        "known_until": 1985, "known_count": 147,
        "later": { "site_count": 85, "full": [{ "area_percent": 15, "site_percent": 57.0, "low": 35.0, "high": 72.0 }], "proximity_only": [], "environment_only": [] },
        "later_apart": { "min_distance_m": 1000, "site_count": 27, "full": [], "proximity_only": [], "environment_only": [] }
      }
    ],
    "findings": ["1985년까지 지정된 147건만으로 계산하면 …"],
    "caveats": ["구조를 고를 때 같은 유산을 사용했으므로 독립된 검증이 아니다."]
  },
  "limitations": ["위험도는 유적 발견 확률이 아니다."],
  "sources": [
    { "dataset_id": "cop_dem_glo30", "title": "표고", "attribution": ["…"], "retrieved_at": "2026-12-20T07:03:49Z" }
  ],
  "missing_inputs": [
    { "key": "geology", "name": "지질", "reason": "지질 자료를 확보하지 못했다. 값을 만들지 않는다." }
  ],
  "model_comparison": {
    "analysis_id": "R1-0a1b2c3d4e",
    "created_at": "2026-12-23",
    "site_count": 232, "block_count": 36, "interval_percent": 90, "bootstrap_runs": 2000, "seed": 20261218,
    "models": [{ "key": "current", "name": "지금 방식(구간별 비율)", "settings": { "model_version": "risk-1.0", "alpha": 5.0 } }],
    "by_buffer": [
      {
        "buffer_m": 1000,
        "full": { "current": [{ "area_percent": 15, "site_percent": 51.0, "low": 31.1, "high": 64.3 }], "random_forest": [], "xgboost": [], "ensemble": [] },
        "environment_only": { "current": [], "random_forest": [], "xgboost": [], "ensemble": [] },
        "differences": {
          "full": { "random_forest": [{ "area_percent": 15, "difference": 1.0, "low": -2.0, "high": 4.0 }], "xgboost": [], "ensemble": [] },
          "environment_only": { "random_forest": [], "xgboost": [], "ensemble": [] }
        }
      }
    ],
    "adoption": { "rule": "1km 완충에서 …", "models": [{ "key": "random_forest", "met": false, "reasons": ["…"] }] },
    "findings": ["…"],
    "caveats": ["…"]
  }
}
```

- `metrics`는 `risk`, `confidence`, `uncertainty` 세 개이고 `classes`는 각각 5개다. 마지막 등급의 `max`는 100이다.
- 색은 화면이 정한다. 서버는 등급 이름과 경계만 준다.
- `sources`는 분석에 쓴 데이터셋이다. `retrieved_at`은 5장과 같은 형식(UTC)이고, 수집 기록이 없으면 `null`이다. 카탈로그에 없는 데이터셋도 빼지 않고 `title`에 `dataset_id`를, `attribution`에 빈 목록을 준다.
- `missing_inputs`는 분석에 넣지 못한 입력과 그 이유다. `key`·`name`·순서는 격자 상세(4장)의 `missing_inputs`와 같고, `reason`은 분석 결과의 `features.json`에 적힌 설명 그대로다. 넣지 못한 입력이 없으면 빈 목록이다. 두 파일의 목록이 서로 다르면 섞인 결과로 보고, 다른 산출물이 어긋날 때처럼 분석 결과를 쓰는 주소가 모두 503 `data_not_ready`로 답한다.
- `validation`은 검증을 건너뛰고 만든 분석(`chigis build --skip-validation`)이면 `null`이다.
- `validation.block_count`는 유산이 있는 블록의 수다. 유산이 없는 블록은 뺄 것이 없어 세지 않는다.
- `validation.captured`는 상위 5·15·35·65% 면적 순서이고 항상 4개다. `low`–`high`는 블록을 복원 추출해 구한 90% 범위다. 수치를 보여 줄 때는 범위를 함께 보여 준다.
- `validation.comparisons`의 `key`: `random`, `proximity_only`, `environment_only`, `without_rule`. `random`은 `low`와 `high`가 `null`이다.
- `validation.by_distance`는 빠진 유산에서 `buffer_m` 안에 있는 유산까지 뺐을 때의 결과다. 0·1,000·2,000·3,000·5,000m 순서로 항상 5개이고, 세 결과에는 각각 네 면적 비율이 모두 있다. 알려진 유산이 가까이 없는 곳에서 위험도가 얼마나 덜 맞는지 보여 준다.
- `validation.by_year`는 어느 해까지 지정된 유산만으로 계산했을 때 그 뒤에 지정된 유산이 들어온 비율이다. 1975·1985·1995·2005년 순서로 항상 4개다. `later`는 그 뒤에 지정된 전체, `later_apart`는 그 가운데 계산에 쓴 유산에서 1km 넘게 떨어진 것이다. 비율 목록의 형식은 `captured`와 같다.
- `validation.findings`는 위 수치로 만든 해석 문장이다. 화면의 검증 안내는 그대로 보여 주고, 보고서에는 방법과 대표 수치의 요약만 싣는다.
- `model_comparison`은 환경 유사도를 기계학습 모델로 바꿔 같은 방법으로 확인한 결과다([모델 비교](MODEL_COMPARISON.md)). `chigis compare-models`가 만든 `model_comparison.json`에서 민감도(`sensitivity`)와 패키지 버전만 뺀 것이다. **위험도에는 쓰지 않으며**, 채택 기준을 충족한 모델이 있어도 위험도는 바뀌지 않는다. `full`은 환경 유사도만 바꾼 전체 지수, `environment_only`는 환경 요소만 쓴 점수다. `current`의 값은 `validation.by_distance`와 같다. `differences`는 모델에서 지금 방식을 뺀 값(%p)과 그 90% 범위다. 파일을 읽을 수 없으면 `null`로 숨기지 않고 503 `data_not_ready`로 알리며, 안내 문구는 `chigis compare-models`를 다시 실행하거나 이 파일을 지우라고 한다.

## 4. 격자 상세

- `GET /api/v1/cells/{cell_id}`
- `GET /api/v1/cells/at?lon=129.21903&lat=35.8347`

두 주소의 응답은 같다.

```json
{
  "cell_id": "100m_E1155200_N1761100",
  "analysis": { "analysis_id": "R1-0a1b2c3d4e", "…": "meta와 같음" },
  "center": { "lon": 129.21886, "lat": 35.83489 },
  "polygon": { "type": "Polygon", "coordinates": [] },
  "risk": { "score": 87.2, "level": 4, "label": "높음", "dominant_type": "tomb" },
  "environment": { "score": 71.3, "level": 3, "label": "보통" },
  "confidence": {
    "score": 66.4, "level": 4, "label": "높음",
    "deductions": [
      { "key": "survey_history", "label": "지표·발굴조사 이력 자료가 없다", "points": 15.0, "scope": "city" },
      { "key": "geology", "label": "지질·토양 자료가 없다", "points": 10.0, "scope": "city" },
      { "key": "history_map", "label": "과거 지도와 옛길을 계산에 반영하지 않았다", "points": 5.0, "scope": "city" },
      { "key": "tree", "label": "표고 자료가 나무 높이를 포함한다", "points": 0.6, "scope": "cell" },
      { "key": "built", "label": "표고 자료가 건물 높이를 포함하고 지형이 바뀌었을 수 있다", "points": 3.0, "scope": "cell" },
      { "key": "distance", "label": "가까운 곳에 비교할 유산이 적다", "points": 0.0, "scope": "cell" }
    ]
  },
  "uncertainty": { "score": 12.3, "level": 3, "label": "보통" },
  "types": [
    {
      "key": "living", "name": "생활·생산·기타",
      "score": 91.0, "level": 4, "label": "높음",
      "site_count": 84, "small_sample": false,
      "components": [
        {
          "key": "environment", "name": "환경 유사도", "score": 78.1,
          "factors": [
            { "feature": "elevation_m", "name": "표고", "value": 43.9, "unit": "m",
              "range_min": null, "range_max": 50, "site_percent": 31.0, "area_percent": 12.4 }
          ]
        },
        { "key": "proximity", "name": "근접도", "score": 99.0, "nearest_site_m": 120.0, "decay_m": 2000 },
        {
          "key": "rule", "name": "입지 규칙", "score": 88.0,
          "grades": [{ "feature": "elevation_m", "name": "표고", "value": 43.9, "unit": "m", "grade": 4 }],
          "source": { "title": "이한동·김교원(2012)", "url": "https://koreascience.kr/article/JAKO201232155111276.pdf" }
        }
      ]
    }
  ],
  "terrain": [{ "key": "elevation_m", "name": "표고", "value": 43.9, "unit": "m", "source_id": "cop_dem_glo30" }],
  "missing_inputs": [{ "key": "geology", "name": "지질" }],
  "heritage": {
    "overlaps": [
      { "code": "00000000000000000", "name": "…", "designation": "사적", "zone": "designated", "type": "tomb", "era": "신라" }
    ],
    "nearest": { "code": "00000000000000000", "name": "…", "designation": "국보", "zone": "designated", "type": "living", "era": null, "distance_m": 85.0 }
  },
  "warnings": [{ "code": "far_from_known_sites", "message": "…" }],
  "limitations": ["…"],
  "source_ids": ["khs_designated_boundary", "cop_dem_glo30"]
}
```

- `types`는 점수가 높은 순서이고 항상 4개다. 쓰지 않는 요소는 `components`에 넣지 않는다.
- `deductions`는 항상 위의 6개이고 감점이 없으면 0이다. 감점의 합은 `100 − score`와 정확히 같다.
- `factors`의 `site_percent`는 그 유형 유산 가운데 같은 구간에 있는 비율, `area_percent`는 시 면적 가운데 같은 구간의 비율이다.
- `nearest`는 자연유산을 포함한 모든 지정·보호구역 가운데 가장 가까운 것이다. 거리는 격자 중심에서 구역 경계까지이며, 구역 안이면 0이다. 지정·보호구역 자료가 하나도 없으면 `null`이다.
- `warnings`는 결과를 읽을 때 주의할 점이며 없으면 빈 목록이다. 지금은 `far_from_known_sites` 하나다. `nearest`까지의 거리가 3,000m를 넘으면 나온다. 이런 곳의 위험도는 알려진 유산이 멀다는 이유로 낮게 나올 수 있어 환경 유사도를 함께 보도록 안내한다([ADR-0004](DECISIONS/0004-risk-index.md)).

## 5. `GET /api/v1/datasets`

카탈로그(`data/catalog/datasets.json`)에 등록된 모든 데이터셋과 수집 상태. 자료의 뜻과 한계는 [데이터 카탈로그](DATA_CATALOG.md)에 있다. 아직 받지 않은 데이터셋도 목록에 나오며 오류가 아니다. 원본 폴더(`data/raw`)가 아예 없는 서버는 `python -m chigis.catalog.export`로 만든 `data/catalog/status.json`에서 수집 상태(`fetched`, `retrieved_at`, `record_count`, `quality`, `problem`)를 읽는다. 이 파일에서는 `dataset_id`와 이 다섯 칸만 읽고 다른 키는 보지 않는다. 그래서 설명 칸이 늘기 전에 만든 파일도 그대로 읽힌다. 설명은 언제나 지금의 `datasets.json`에서 온다. 이 변경 전의 서버 코드는 새 칸이 든 파일을 읽지 못하므로 서버에는 코드를 먼저(또는 함께) 올린다.

```json
{
  "datasets": [
    {
      "dataset_id": "khs_designated_boundary",
      "title": "국가유산 지정구역·보호구역 경계 (경주시)",
      "source_org": "국가유산청",
      "source_url": "https://gis-heritage.go.kr/newMain/heritageDownload.do",
      "license": "…", "license_status": "confirmed",
      "attribution": ["출처: 국가유산청"],
      "valid_time": null, "crs": "EPSG:5179",
      "geometry_type": "Polygon, MultiPolygon", "record_unit": "건", "spatial_resolution": null,
      "data_status": "real", "sensitive_level": "public",
      "spatial_extent": "경주시에 있는 지정·등록 유산 전체", "processing_crs": "EPSG:5179",
      "processing": "레이어 6개를 하나로 합쳤다. 원본이 EPSG:5179라 좌표는 바꾸지 않았다.",
      "position_error": null, "in_analysis": true,
      "purpose": "…", "exclusion_reason": null, "notes": "…",
      "fetched": true, "retrieved_at": "2026-12-20T07:03:49Z", "record_count": 309,
      "quality": {
        "checks": [{ "check_id": "area_consistency", "status": "warn", "value": 54, "expected": "차이 10% 이하", "message": "…", "items": ["…"] }],
        "summary": { "pass": 8, "warn": 1, "fail": 0 }
      },
      "problem": null
    }
  ]
}
```

- `license_status`: `confirmed`(이용 조건 확인), `unconfirmed`(확인하지 못함). 확인하지 못한 자료는 화면에도 그렇게 표시한다.
- `data_status`: `real`, `simulated`, `experimental`, `unknown`. `sensitive_level`: `public`, `restricted`.
- `crs`는 원본의 좌표계, `processing_crs`는 계산하거나 그릴 때의 좌표계다. `crs`는 좌표계가 알려지지 않았거나 좌표가 없을 때, `processing_crs`는 좌표를 쓰지 않을 때 `null`이다.
- `in_analysis`는 위험도·신뢰도·불확실성 계산에 쓰는지다. `false`이면 `exclusion_reason`에 쓰지 않은 까닭이 있고, `true`이면 `null`이다. 목록과 실제 계산의 입력이 다르면 시험이 실패한다.
- `position_error`는 제공 기관이 밝혔거나 이 프로젝트가 잰 위치 오차다. `null`은 오차가 없다는 뜻이 아니라 **모른다**는 뜻이다.
- `fetched`가 `false`이면 `retrieved_at`, `record_count`, `quality`는 `null`이다.
- `record_unit`은 `record_count`의 단위다. 경계·속성·하천은 `건`, 표고와 토지피복은 `화소`, 과거 지도는 `장`이다. 카탈로그에 적은 값이라 받기 전에도 있다.
- `quality.summary`는 검사 결과별 건수이며 점수가 아니다. `items`는 문제가 된 항목이고 50개까지만 준다. 더 있으면 마지막에 "… 외 N건" 한 줄을 덧붙인다. `value`와 `expected`는 검사마다 문장, 숫자, 객체, `null` 가운데 하나다.
- `problem`은 수집 기록을 읽을 수 없거나 결과 파일이 없을 때의 설명이다. 정상이거나 아직 받지 않았으면 `null`이다.
- 카탈로그 파일을 읽을 수 없으면 500 `catalog_unavailable`이다.

## 6. `POST /api/v1/zones/analyze`

계산 방법과 근거는 [ADR-0006](DECISIONS/0006-zone-analysis.md)에 있다. 서버는 구역을 저장하지 않는다.

### 요청

```json
{
  "name": "검토 구역 1",
  "geometry": { "type": "Polygon", "coordinates": [[[129.21, 35.83], [129.22, 35.83], [129.22, 35.84], [129.21, 35.83]]] },
  "buffer_m": 500,
  "conditions": {
    "development_type": "housing",
    "building_area_m2": 12000,
    "infrastructure_area_m2": 3000,
    "floors_above": 15,
    "floors_below": 2,
    "excavation_depth_m": 8
  }
}
```

| 항목 | 조건 |
|---|---|
| `name` | 1–50자 |
| `geometry` | `Polygon`. 위치는 `[경도, 위도]` 두 값. 구멍 허용, 고리는 닫혀 있어야 함, 꼭짓점 2,000개 이하(고리마다 마지막 점은 세지 않음), 선의 전체 길이 약 300km 이하(구멍의 둘레 포함), 면적 100㎡–100㎢, 자기 교차 금지 |
| `buffer_m` | 100–1,000 정수. 생략하면 500 |
| `development_type` | `housing`, `commercial`, `industrial`, `road`, `public`, `energy`, `other` |
| `building_area_m2`, `infrastructure_area_m2` | 생략하거나 `null` 가능. 0–100,000,000㎡(그릴 수 있는 구역의 최대 면적) |
| `excavation_depth_m` | 생략하거나 `null` 가능. 0–1,000m |
| `floors_above`, `floors_below` | 생략하거나 `null` 가능. 0–200 정수. 계산에 쓰지 않고 보고서에만 적는다 |

| 상태 | `code` | 언제 |
|---|---|---|
| 422 | `zone_invalid_geometry` | 자기 교차, 닫히지 않은 고리, 꼭짓점이나 길이 초과 등 올바르지 않은 도형. `details.reason`에 이유 |
| 422 | `zone_too_small`, `zone_too_large` | 면적이 허용 범위 밖 |
| 422 | `zone_outside_study_area` | 구역 전체가 경주시 경계 밖(다른 지역의 좌표 포함) |
| 422 | `zone_not_analyzable` | 구역에 분석할 육지가 없음(수면뿐이거나, 수면과 경계 밖에만 걸침) |

### 응답

```json
{
  "analysis": { "analysis_id": "R1-0a1b2c3d4e", "…": "meta와 같음" },
  "analyzed_at": "2026-12-26T03:00:00Z",
  "zone": {
    "name": "검토 구역 1",
    "area_m2": 52340.5, "perimeter_m": 980.2,
    "center": { "lon": 129.2167, "lat": 35.8333 }, "bounds": [129.21, 35.83, 129.22, 35.84],
    "analyzed_area_m2": 51000.0, "excluded_area_m2": 1340.5, "outside_area_m2": 0.0,
    "cell_count": 9
  },
  "inside": {
    "area_m2": 51000.0,
    "risk": {
      "mean": 71.2, "max": 93.4, "max_cell_id": "100m_E1155200_N1761100",
      "classes": [{ "level": 1, "label": "매우 낮음", "area_m2": 0.0, "percent": 0.0 }]
    },
    "environment": { "mean": 62.0, "max": 88.1, "classes": [] },
    "types": [{ "key": "tomb", "name": "고분·묘", "mean": 65.0, "max": 90.1, "classes": [] }],
    "confidence": { "mean": 58.0, "min": 51.0, "classes": [] },
    "uncertainty": { "mean": 14.0, "max": 22.0, "classes": [] }
  },
  "surroundings": { "buffer_m": 500, "area_m2": 1200000.0, "risk": {}, "environment": {}, "types": [], "confidence": {}, "uncertainty": {} },
  "heritage": {
    "overlaps": [{ "code": "…", "name": "…", "designation": "사적", "zone": "designated", "type": "tomb", "era": "신라", "overlap_area_m2": 120.0 }],
    "nearby": [{ "code": "…", "name": "…", "designation": "보물", "zone": "protection", "type": "buddhist", "era": null, "distance_m": 230.0 }],
    "nearest": { "code": "…", "name": "…", "designation": "보물", "zone": "protection", "type": "buddhist", "era": null, "distance_m": 230.0 }
  },
  "terrain": [{ "key": "elevation_m", "name": "표고", "unit": "m", "mean": 44.1, "min": 41.0, "max": 47.5 }],
  "impact": {
    "conditions": { "development_type": "housing", "…": "요청과 같음" },
    "excavation_area_m2": 15000.0, "excavation_area_assumed": false, "excavation_volume_m3": 120000.0,
    "high_risk_area_m2": 21000.0,
    "excavation_in_high_risk_m2": { "min": 0.0, "max": 15000.0 },
    "avoidable_by_layout": true
  },
  "checks": [
    {
      "key": "area_threshold", "status": "may_apply",
      "title": "영향진단 대상 면적 기준", "detail": "그린 구역이 52,340㎡로 3만㎡ 이상입니다. …",
      "laws": [{ "title": "국가유산영향진단법 제9조제1항제1호", "url": "https://www.law.go.kr/법령/국가유산영향진단법" }]
    }
  ],
  "recommendation": { "key": "onsite_review_first", "text": "…", "notes": ["…"] },
  "warnings": [{ "code": "zone_smaller_than_cell", "message": "…" }],
  "limitations": ["…"],
  "law_checked_on": "2026-12-20",
  "source_ids": ["khs_designated_boundary"]
}
```

- `inside`와 `surroundings`는 같은 모양이다. `classes`는 항상 5개이고 면적의 합은 `area_m2`와 같다.
- `surroundings`는 구역 바깥 띠이며 구역 자체는 뺀다. 분석할 육지가 없으면 `area_m2`가 0이고 `risk`, `environment`, `types`, `confidence`, `uncertainty`는 `null`이다.
- `percent`는 그 부분의 `area_m2`에 대한 비율이다. 소수 첫째 자리까지이고 다섯 값의 합이 정확히 100.0이 되게 맞춘다(`area_m2`가 0이면 모두 0.0).
- 문장(`recommendation.notes`, `checks[].detail`, `warnings[].message`)의 숫자는 함께 보이는 값과 같다. '높음' 이상과 '보통' 이상의 비율은 `inside.risk.classes`의 `percent`를 더한 값이고, 25%와 50% 기준도 이 값으로 판정한다. 자료가 부족한 면적의 비율은 신뢰도나 불확실성 등급표의 합과 같으면 그 합을, 두 조건이 일부만 겹치면 계산한 값의 소수 둘째 자리 아래를 버려 쓴다. 면적은 응답 값의 소수점 아래를 버린 것이고(굴착 면적 경고의 입력값만 올려 적는다) 3만㎡ 기준도 응답 값으로 판정한다.
- `impact`의 면적도 응답에 보이는 값으로 계산한다. `high_risk_area_m2`는 `inside.risk.classes`에서 '높음'과 '매우 높음'의 `area_m2`를 더한 값이다. 입력한 굴착 면적에 소수 둘째 자리가 있으면 `excavation_in_high_risk_m2`는 응답 값으로 다시 계산한 것과 0.1㎡까지 다를 수 있다.
- 최고 점수가 같은 격자가 여럿이면 `max_cell_id`는 북쪽, 그다음 서쪽에 있는 격자다.
- `terrain`은 `elevation_m`(표고), `slope_deg`(경사), `dist_water_m`(가장 가까운 하천까지 거리) 순서로 3개다. 하천 거리는 격자 중심에서 잰 값이다.
- `checks[].status`는 `may_apply`(해당할 수 있음), `not_indicated`(지금 자료로는 해당하지 않음), `unknown`(자료가 없어 확인 필요) 가운데 하나다. 해당한다고 단정하는 값은 없다.
- `checks`의 `key`: `area_threshold`, `designated_overlap`, `preservation_area`, `buried_heritage_area`
- `recommendation.key`: `consult_first`, `onsite_review_first`, `onsite_review_with_layout`, `no_strong_signal`
- `impact.excavation_volume_m3`는 깊이를 입력했을 때만 값이 있고, 아니면 `null`이다. `avoidable_by_layout`은 '높음' 이상 구간이 없으면 `null`이다.
- 유산까지의 거리는 지정구역과 보호구역을 합친 모양에서 잰다. `zone`은 그중 더 가까운 쪽이고, 거리가 같으면 `designated`다.
- `nearby`에는 `overlaps`에 있는 유산을 넣지 않는다. 가까운 순서이고, 거리가 같으면 코드 순서다. `nearest`는 겹치는 유산까지 포함해 가장 가까운 한 건이다. 겹치면 `distance_m`이 0이고, 여러 건이 겹치면 겹친 면적이 가장 넓은 것이다.

| `warnings[].code` | 언제 |
|---|---|
| `zone_smaller_than_cell` | 구역이 격자 한 칸(1만㎡)보다 작다 |
| `zone_partly_water` | 구역에 분석하지 않은 수면이 있다 |
| `zone_partly_outside` | 구역 일부가 분석 범위(경주시) 밖이다. 문장의 비율은 100%에서 분석한 부분과 수면의 비율(소수 첫째 자리까지 버림)을 뺀 값이다 |
| `excavation_exceeds_zone` | 입력한 굴착 면적이 분석한 육지보다 넓어 줄여서 계산했다 |
| `far_from_known_sites` | 가장 가까운 지정·보호구역이 구역에서 3,000m보다 멀다 |

`warnings`는 위 표의 순서로 준다.

## 7. `GET /api/v1/health`

서버가 떠 있는지와 분석 결과가 준비됐는지 알려 준다. 분석 결과가 없어도 200이다.

```json
{ "status": "ok", "app": "CHIGIS", "version": "0.1.0", "data_ready": true, "time": "2026-12-23T00:00:00Z" }
```

- `data_ready`는 `data/build/manifest.json`에 분석 ID가 있을 때만 `true`다. 다른 결과 파일까지 확인하지는 않으므로, 분석 결과를 읽을 수 있는지는 [3장](#3-get-apiv1meta)의 응답으로 판단한다.
- `time`은 서버 시각(UTC)이다.

## 8. 구역 파일 (GeoJSON)

서버의 주소가 아니라 화면이 만들고 읽는 파일의 형식이다. "이 구역 내보내기"와 "모든 구역 내보내기"가 `chigis-zones-<날짜>.geojson`을 만든다. RFC 7946을 따르는 `FeatureCollection`이고, 구역마다 `Polygon` 하나다. 좌표는 경위도(소수 8자리)이며 `crs`를 적지 않는다. 속성은 QGIS의 속성표에서 바로 읽히도록 한 단계로만 둔다.

| 속성 | 뜻 |
|---|---|
| `name` | 구역 이름 |
| `source` | 언제나 `CHIGIS`. 이 값이 있는 파일을 다시 가져오면 개발 조건도 되살린다 |
| `development_type` | 개발 유형([6장](#6-post-apiv1zonesanalyze)의 요청과 같은 값). 고르지 않았으면 `null` |
| `building_area_m2`, `infrastructure_area_m2`, `floors_above`, `floors_below`, `excavation_depth_m` | 입력한 개발 조건. 비웠거나 올바르지 않은 값이면 `null` |
| `buffer_m` | 주변 거리(m) |

아래 속성은 지금 모양과 조건으로 분석한 결과가 있을 때만 들어간다. 값은 서버의 응답 그대로이고, 세 지표를 합친 값은 없다.

| 속성 | 뜻 |
|---|---|
| `analysis_id`, `model_version`, `data_status`, `analyzed_at` | 어느 분석의 결과이고 언제 계산했는지 |
| `area_m2`, `analyzed_area_m2` | 구역의 면적과 그 가운데 분석한 육지의 면적 |
| `risk_mean`, `risk_max` | 위험도(경주시 안의 상대 지수)의 평균과 최고 |
| `confidence_mean`, `confidence_min` | 데이터 신뢰도의 평균과 가장 낮은 값 |
| `uncertainty_mean`, `uncertainty_max` | 예측 불확실성의 평균과 가장 높은 값 |
| `high_risk_area_m2` | 위험도가 '높음' 이상인 면적 |
| `overlapping_heritage_count` | 구역과 겹치는 지정유산의 수. 한 유산의 지정구역과 보호구역이 함께 겹쳐도 하나로 센다 |
| `limitations`, `notice` | 분석의 한계와 참고 자료라는 안내 |

가져올 때는 `name`, `NAME`, `이름`, `명칭`, `title` 순서로 처음 있는 글자 값을 구역 이름으로 쓴다. 분석 수치는 읽지 않는다. 읽지 않는 파일의 종류는 [알려진 제약](KNOWN_LIMITATIONS.md#구역-파일geojson)에 있다.

## 9. `GET /api/v1/history-map`

지금 지도 위에 겹쳐 보는 옛 1:50,000 지형도의 정보다. **위험도·신뢰도·불확실성 계산에는 쓰지 않는다.** 분석 결과(`data/build`)가 없어도 응답한다.

```json
{
  "available": true,
  "map": {
    "title": "1:50,000 지형도 (1914–1915년 측도, 1936–1937년 수정)",
    "tiles": { "url": "/tiles/history.pmtiles?v=0123456789ab", "min_zoom": 9, "max_zoom": 14, "tile_size": 512, "bounds": [129.0, 35.67, 129.51, 36.0] },
    "sheets": [{ "id": "jx966fj0824", "name": "慶州", "name_ko": "경주", "surveyed": 1915, "revised": 1936, "source_url": "https://purl.stanford.edu/jx966fj0824" }],
    "position_check": { "points": 11, "median_m": 32, "max_m": 68 },
    "land_covered_percent": 91.1,
    "attribution": ["스탠퍼드대학교 도서관 (원자료: 조선총독부·육지측량부)"],
    "license": "Public Domain Mark 1.0",
    "retrieved_at": "2026-12-23T00:00:00Z",
    "notes": ["위치 차이는 산봉우리 11곳에서 잰 값입니다. 옛 지도의 위치는 수십 m 어긋날 수 있습니다."]
  }
}
```

- 과거 지도를 만들지 않았으면 오류가 아니라 `{ "available": false, "map": null }`이다(200). 화면은 이때 과거 지도 항목을 보이지 않는다.
- 파일이 깨졌거나 `history.json`의 기록과 다르면 503 `data_not_ready`다. `uv run python -m chigis.histmap`으로 다시 만든다.
- `position_check`는 옛 지도의 삼각점·표고점 11곳과 표고 자료(약 30m 해상도)에서 찾은 같은 봉우리 꼭대기 사이의 거리(m)다. 표고 자료의 오차도 들어 있다.
- `land_covered_percent`는 분석한 육지 격자 가운데 중심에 옛 지도가 그려진 격자의 비율이다.

## 10. 후속 기능의 결과

아래 표의 기능([ADR-0008](DECISIONS/0008-follow-up-features.md), [ADR-0018](DECISIONS/0018-remaining-follow-up-features.md))은 저마다 명령 하나가 결과 파일 하나를 만들고, 서버는 그 파일을 읽어 준다. **위험도·신뢰도·불확실성 계산에는 쓰지 않는다.**

| 주소 | 내용 | 결과 파일 |
|---|---|---|
| `GET /api/v1/georef` | 옛 지도의 자동 위치 맞춤과 변환 비교 | `data/georef/georef.json` |
| `GET /api/v1/graph` | 유산의 공간 관계와 역사 지식 그래프 | `data/graph/graph.json` |
| `GET /api/v1/oldmap` | 옛 지도의 탐지·분할과 변화 비교 | `data/oldmap/oldmap.json` |
| `GET /api/v1/embedding` | 위성 임베딩 전이학습 비교 | `data/embedding/embedding.json` |
| `GET /api/v1/timeline` | 연도별 변화. 타일은 `/tiles/timeline.pmtiles` | `data/timeline/timeline.json` |
| `GET /api/v1/terrain` | 3D 지형. 타일은 `/tiles/terrain.pmtiles` | `data/terrain/terrain.json` |
| `GET /api/v1/literature` | 문헌 검색 | `data/literature/literature.json` |
| `GET /api/v1/laws` | 법령·고시 변경과 규제 공간정보 | `data/laws/laws.json` |
| `GET /api/v1/runs` | 분석 기록(명령은 `python -m chigis.ops`) | `data/runs/runs.json` |

```json
{ "available": false, "result": null }
```

- 분석 결과(`data/build`)가 없어도 응답한다.
- 결과 파일이 없으면 오류가 아니라 200과 `available: false`다. 화면은 이때 그 기능을 보이지 않는다.
- 결과 파일이 있으면 `available: true`이고 `result`는 파일의 문서다. 모르는 항목이 있거나 형식이 다르면 503 `data_not_ready`이며, 안내 문구에 다시 실행할 명령(`python -m chigis.<이름>`)을 적는다. 원인은 서버 로그에 남기고 서버의 파일 경로는 응답과 로그에 적지 않는다.
- 각 기능의 항목은 그 기능을 만들 때 이 장에 적는다. 결과를 만드는 명령이 아직 없는 기능은 언제나 `available: false`다.
- `literature`, `laws`, `runs`의 `result`에는 지금 `schema_version`(1)과 `created_at`만 있다.

### `GET /api/v1/features`

아래 키의 기능이 있는지만 알린다. 화면은 이 답으로 그 기능의 링크를 보이거나 숨긴다. 개발 대안은 요청할 때 계산하므로 여기에 없다.

```json
{ "georef": "available", "graph": "missing", "oldmap": "missing", "embedding": "broken",
  "timeline": "missing", "terrain": "missing", "literature": "missing", "laws": "missing",
  "runs": "missing", "workflow": "missing" }
```

| 값 | 뜻 |
|---|---|
| `available` | 결과 파일을 읽었다(`workflow`는 `CHIGIS_WORKFLOW_DB`를 주었다) |
| `missing` | 결과 파일이 없다(`workflow`는 설정을 주지 않았다) |
| `broken` | 파일은 있지만 쓸 수 없다(그 기능의 주소는 503). `workflow`에는 나오지 않는다 |

- 결과가 없거나 깨져도 200이다. 하나가 깨져도 나머지는 그대로 답한다.
- 분석 결과(`data/build`)가 없어도 응답한다.
- 결과 문서(JSON)만 본다. `georef`·`oldmap`·`timeline`·`terrain`의 타일이 깨진 것은 여기에 드러나지 않고 타일 주소가 503으로 답한다. `workflow`는 파일을 열어 보지 않는다.
- 응답에 서버의 파일 경로나 원인을 넣지 않는다. 원인은 서버 로그에 남는다.

### `GET /api/v1/georef`의 `result`

`python -m chigis.georef`가 `data/georef/georef.json`으로 만든다([ADR-0009](DECISIONS/0009-automatic-georeferencing.md)). 경위도는 `[경도, 위도]`(WGS84, 소수 7자리), 거리는 m(소수 1자리), 화소는 원본 도엽의 화소(소수 1자리)다.

| 항목 | 내용 |
|---|---|
| `schema_version`, `title` | 1, 화면 제목 |
| `settings` | 화면의 설명에 쓰는 값: `window_m`, `step_m`, `search_m`, `min_contrast`, `min_ratio`, `block_px`, `exclusion_px` |
| `sheets[]` | `id`, `name`, `name_ko`, `windows`(창 수), `used`(쓴 기준점 수), `outline`(도곽 네 모서리. 지금 방식, 서북부터 시계 방향) |
| `points[]` | 창마다 하나: `id`(`도엽 차례-행-열`), `sheet`, `pixel`, `old`(지금 방식의 자리), `target`(맞춰 찾은 자리), `contrast`, `used`, `reason`(`weak`·`ambiguous`·`outlier`, 쓰면 `null`), `residual`(`[동, 북]`: 시험판의 교차검증에서 놓인 자리 − `target`. 재지 않았으면 `null`) |
| `transforms[]` | `id`(`corners`·`similarity`·`affine`·`projective`·`poly2`·`poly3`·`tps`), `name`, `overall`, `sheets{도엽 ID: …}`. 값은 `{points, median_m, p90_m, rmse_m}`이며, 어느 블록에서 그 변환을 맞출 수 없거나 잰 점이 없으면 `null`. **자동 기준점과의 어긋남**이고 정확도가 아니다 |
| `trial` | `{transform, name}`: 교차검증 중앙값이 가장 작은 변환(`corners` 제외) |
| `verification` | 따로 고른 확인 지점의 판정. `clear`(분명한 55곳)·`all`(99곳): `{points, blocks, now, trial, change}`(`now`·`trial`은 `{median_m, p90_m, mean_m}`, `change`는 (시험판 − 지금)의 평균과 90% 범위 `{mean_m, low_m, high_m}`), `better`, `statement`, `note`(두 묶음의 판정이 다를 때만) |
| `summits[]` | 확인 지점: `sheet`, `printed_m`(인쇄된 높이), `old`, `target`(표고 자료의 봉우리), `clear`, `now_m`, `trial_m` |
| `error_map` | `cell_m`(1000), `unknown_beyond_m`(2000), `cells[]`{`corners`, `now_m`, `trial_m`}. 2km 안에 기준점이 없으면 `null`(모름) |
| `tiles` | 시험판 타일의 `sha256`, `size_bytes`, `count`, `min_zoom`, `max_zoom`, `tile_size`, `bounds` |
| `notes[]`, `attribution[]`, `license` | 한계 문구(화면에 그대로 보인다), 출처, 이용 조건 |

### `GET /tiles/georef.pmtiles`

시험판 지도의 타일이다(줌 9–14, 과거 지도와 같은 범위와 화질). 주소의 `v`는 `tiles.sha256`의 앞 12자리다. 결과가 없으면 404, 파일이 없거나 `georef.json`에 적힌 크기·SHA-256과 다르면 503 `data_not_ready`다. 범위 요청과 캐시는 다른 지도 파일과 같다.

### `POST /api/v1/georef/fit`

고친 기준점으로 일곱 변환의 비교표를 다시 계산한다. **아무것도 저장하지 않고, 결과 파일이 없어도 동작한다.** 받은 좌표는 로그와 오류 문장에 남기지 않는다.

```json
{ "sheet": "jx966fj0824", "transform": "affine",
  "points": [ { "old": [129.2000000, 35.8000000], "target": [129.2003000, 35.8001000] } ] }
```

- `old`는 지금 방식으로 놓인 옛 지도 위의 자리(서버가 거꾸로 화소를 구한다), `target`은 그 자리가 실제로 가야 할 곳이다. `points`는 1–400개, `transform`은 일곱 ID 가운데 하나다.

응답(값은 모양을 보이기 위한 예다):

```json
{
  "sheet": "jx966fj0824", "transform": "affine",
  "points": [ { "pixel": [1959.5, 1219.5], "residual": [1.5, -2.0], "fitted": [0.8, -1.1] } ],
  "transforms": [ { "id": "affine", "name": "아핀", "usable": true, "reason": null,
                    "cv": { "points": 100, "median_m": 30.0, "p90_m": 90.0, "rmse_m": 50.0 } } ],
  "best": "affine",
  "grid": [ { "from": [129.21, 35.81], "to": [129.2103, 35.8101] } ]
}
```

| 항목 | 내용 |
|---|---|
| `points[]` | 보낸 차례대로. `residual`은 고른 변환의 교차검증 어긋남 `[동, 북]`(m)이며 건너뛴 블록이거나 맞추지 못하면 `null`. `fitted`는 모든 점으로 맞춘 뒤 남은 어긋남 |
| `transforms[]` | 일곱 개 모두. `usable`은 모든 점으로 맞출 수 있는지이고, `false`면 `reason`에 까닭이 있다("기준점이 N곳 이상 필요합니다(지금 M곳)." 등). `usable`이 `true`여도 교차검증을 잴 수 없으면 `cv`는 `null`이다 |
| `best` | 교차검증 중앙값이 가장 작은 변환(`corners` 포함). 잴 수 없으면 `null` |
| `grid[]` | 도곽 안 1,000화소 간격의 자리. `from`은 지금 방식, `to`는 고른 변환의 자리(가장 가까운 기준점이 2km보다 멀거나, 맞추지 못하거나, 옮긴 자리가 경주 둘레를 벗어나면 `null`) |

오류는 422이며 `error.details.point`는 문제가 있는 점의 번호(0부터)다: `georef_unknown_sheet`, `georef_point_outside_sheet`(`old`가 도곽 밖), `georef_target_too_far`(`target`이 지금 자리에서 2km 넘게 떨어짐), `georef_point_out_of_range`(경위도가 경주 둘레 밖). 형식 오류는 `validation_error`다.

### `GET /api/v1/graph`의 `result`

`python -m chigis.graph`가 `data/graph/graph.json`으로 만든다([ADR-0010](DECISIONS/0010-heritage-graph.md)). 선은 "설명문이나 유산 이름에 그 이름이 나온다"와 "지정·보호구역이 겹치거나 500m 안에 있다"는 뜻일 뿐, 역사적 관계·인과·같은 시기를 증명하지 않는다. 모든 목록은 코드·ID 순이고 값이 없는 항목도 `null`로 담는다.

| 항목 | 내용 |
|---|---|
| `schema_version` | 1 |
| `created_at` | 만든 날짜(UTC, `YYYY-MM-DD`) |
| `analysis_id` | 도형을 읽은 분석(`data/build/manifest.json`)의 ID |
| `inputs` | `context_sha256`, `attributes_sha256`, `descriptions_sha256`(설명문을 코드 순으로 이은 것), `dictionary_sha256`, `dictionary_version` |
| `spatial` | `near_distance_m`(500), `method`(`postgis`·`shapely`), `postgis_version`(PostGIS로 계산했을 때만), `verified`(PostGIS와 Shapely의 결과를 비교해 같았다) |
| `heritage[]` | `code`, `name`, `designation`, `type`(`tomb`·`buddhist`·`fortress`·`living`·`null`), `era`, `lon`, `lat`(지정구역, 없으면 보호구역 안의 점. 소수 여섯째 자리), `relocated` |
| `entities[]` | `id`(`person:…`·`temple:…`·`text:…`), `kind`, `name`, `role`·`dynasty`·`reign_start`(인물), `in_gyeongju`·`place`(절), `category`(문헌). 어느 유산에도 나오지 않는 이름은 담지 않는다 |
| `sentences` | 유산 코드 → 근거 문장(설명문의 태그를 지우고 공백만 정리). 근거로 쓴 문장만 담는다 |
| `mentions[]` | `heritage`, `entity`, `via`(목록. `name`은 유산 이름, `text`는 설명문에 나옴), `occurrences[]`(이름에만 나오면 빈 목록){`sentence`(그 유산의 문장 번호, 0부터), `start`·`end`(글자 위치, 끝은 제외), `regnal_year`(글에 적힌 재위 연도), `year`(함께 적힌 서기), `ok`(연표로 계산한 해와 서기가 맞는지)} |
| `relations[]` | `a`, `b`, `kind`(`overlap`·`inside`(a가 b 안)·`same`·`near`), `value`(`overlap`은 겹친 넓이 ㎡, `near`는 거리 m, 소수 첫째 자리. 나머지는 `null`). `method`가 `postgis`여도 적는 값은 검산이 끝난 Shapely의 값이다 |
| `summary` | `heritage_count`, `entity_count`, `mention_count`, `relation_count`, `ambiguous_names[]`{`name`, `count`}(누구인지 가를 수 없어 잇지 않은 이름), `regnal_checked`, `regnal_mismatched`, `heritage_without_mention`(대상이 없는 유산), `heritage_without_relation`(대상도 도형 관계도 없는 유산) |
| `notes[]` | 읽는 법과 한계(한국어). 화면에 그대로 보인다 |

글자 위치는 유니코드 코드 포인트 단위다. 지금 자료에는 기본 평면(BMP) 밖의 글자가 없어 JavaScript의 `slice`로 그대로 쓸 수 있다.

### `GET /api/v1/embedding`의 `result`

`python -m chigis.embedding`이 `data/embedding/embedding.json`으로 만든다([ADR-0011](DECISIONS/0011-satellite-embedding-comparison.md)). 비율은 빼 놓은 유산 가운데 그 면적에 들어온 비율(%)이며 확률이 아니다. 서버는 이 결과가 지금 분석의 것인지 검사하지 않으므로, 화면은 `analysis_id`가 `GET /api/v1/meta`와 다르면 알려야 한다.

| 항목 | 내용 |
|---|---|
| `schema_version`, `created_at`, `analysis_id`, `model_version` | 1, 만든 날짜(UTC), 비교한 분석 |
| `site_count`, `block_count`, `block_size_m`, `interval_percent`, `bootstrap_runs`, `seed`, `package_versions` | 비교 조건 |
| `source` | `dataset_id`, `title`, `year`, `license`, `attribution[]`, `source_url`, `resolution_m`, `dimensions`, `file_sha256` |
| `features` | `cells`, `ring_inner_m`, `ring_outer_m`, `zone_share_limit_percent`, `zone_not_excluded_cells`, `ring_valid_pixels_min`, `ring_valid_pixels_median`, `zone_pixel_percent` |
| `models[]` | `key`(`current`·`ring`·`own`), `name`, `description`, `judged`(채택 기준을 적용했는지), `settings` |
| `by_buffer[]` | `buffer_m`, `full`(전체 지수)·`environment_only`(환경 요소만): 모델마다 `[{area_percent, site_percent, low, high}]`. `differences.full`·`differences.environment_only`: `ring`·`own`마다 `[{area_percent, difference, low, high}]`(지금 방식과의 차이 %p) |
| `adoption` | `rule`, `models[]`(`ring`: `met`, `reasons[]`), `not_applied[]`(`own`: `reason`) |
| `findings[]`, `caveats[]` | 결과 문장과 주의할 점(화면에 그대로 보인다) |

### `GET /api/v1/oldmap`의 `result`

`python -m chigis.oldmap`이 `data/oldmap/oldmap.json`으로 만든다([ADR-0012](DECISIONS/0012-oldmap-reading.md)). 비율은 `[값, 아래 끝, 위 끝]`(0–100, 소수 1자리, 90% 범위)이다. 라벨은 AI가 읽었으므로 이 비율을 정확도라고 부르지 않는다.

| 항목 | 내용 |
|---|---|
| `schema_version`, `created_at`, `title` | 1, 만든 시각, 화면 제목 |
| `cell_m`, `levels` | 100, 확실함 단계의 경계 `[0.5, 0.7]` |
| `classes[]` | 옛 땅 쓰임: `id`(`paddy`·`dry`·`village`·`forest`·`waste`·`sand`), `name`, `legend`(지도 범례의 원래 이름과 뜻), `cells`(지도에 보인 칸), `few_tests`(시험 칸이 15곳보다 적음) |
| `symbols[]` | 기호: `id`(`paddy`·`waste`·`pine`·`conifer`·`broadleaf`·`trig`), `name`, `count`(찾은 수), `shown`(점으로 보임), `labels`, `found`, `matched`, `precision`, `recall`. 라벨이 30개보다 적으면 두 비율은 `null` |
| `test` | `sure`·`known`(확실한 칸, 읽은 칸 모두): `{cells, matched, share, kappa}`, `terrain_only`, `most_common`(읽은 칸 모두에서 두 기준선의 비율), `unread`, `matrix`(줄 = 라벨, 칸 = 지도, 차례는 `classes`), `levels[]`(`level` 1–3, `name`, `cells`, `matched`) |
| `sample` | 무작위 칸의 라벨로 잰 시 전체: `cells`, `read`, `ambiguous`, `old[]`(`class`, `cells`, `share`), `now[]`(`class`, `cells`, `to[]`{`cover`, `cells`, `share`}). 옛 쓰임의 칸이 30곳보다 적으면 `to[].share`는 `null` |
| `covers[]` | 지금의 땅: `id`(`forest`·`cropland`·`built`·`water`·`other`), `name` |
| `changes[]` | 변화 지도의 종류: `id`(0–4), `name`, `cells` |
| `land_tiles`, `symbol_tiles` | 타일 파일의 `sha256`, `size_bytes`, `count`, `min_zoom`, `max_zoom`, `layer`, `bounds` |
| `labels` | 라벨을 누가 읽었는지: `reader`(`ai`), `expert_review`(`false`), `train_cells`, `test_cells`, `test_windows`, `random_cells` |
| `model` | `name`, `parameters`, `weights_sha256`, `classifier_sha256` |
| `notes[]`, `attribution[]`, `license` | 한계 문구(화면에 그대로 보인다), 출처, 이용 조건 |

### `GET /tiles/oldmap.pmtiles`, `GET /tiles/oldmap-symbols.pmtiles`

벡터 타일이다. 주소의 `v`는 각 `sha256`의 앞 12자리이고, 없거나 깨진 파일의 처리와 캐시는 `georef.pmtiles`와 같다.

- `oldmap`: 레이어 `land`, 100m 격자의 면. 속성 `k`(옛 쓰임, `classes`의 차례 0–5), `l`(확실함 1–3), `n`(지금의 땅, `covers`의 차례 0–4), `c`(변화 0–4, 확실함이 3일 때만)
- `oldmap-symbols`: 레이어 `symbols`, 점. 속성 `k`(`symbols`의 차례 0–5, `shown`인 것만). 줌 12부터 나온다

### `GET /api/v1/timeline`의 `result`

`python -m chigis.timeline`이 `data/timeline/timeline.json`으로 만든다([ADR-0020](DECISIONS/0020-timeline-and-3d.md)). 어느 해의 점수는 **그해까지 지정된 유산만 남기고 지금의 계산식을 다시 돌린 것**이다. 그해에 쓰던 지도가 아니며, 확률이나 정확도가 아니다.

| 항목 | 내용 |
|---|---|
| `schema_version`, `created_at` | 1, 만든 시각 |
| `analysis_id`, `model_version`, `data_status` | 견준 공식 분석의 ID와 계산식의 버전, 언제나 `experimental` |
| `cell_count` | 분석한 100m 격자의 수 |
| `levels[]` | `level`, `name`, `min`, `max`. `meta`의 위험도 등급과 같은 값이다 |
| `change_classes[]` | 두 해의 **정수 점수** 차이(고른 해 − 견줄 해)를 나눈 다섯 가지: `id`(`up_large`·`up`·`similar`·`down`·`down_large`), `name`, `min`, `max`(두 끝을 포함) |
| `years[]` | 1965, 1975, 1985, 1995, 2005, 2015, 2026년. 항목은 아래 표에 있다 |
| `sites[]` | 계산에 쓴 유산: `code`, `name`, `type`, `year`(발견된 해가 아니라 법으로 지정된 해), `lon`, `lat`(지도의 유산 점과 같은 자리). 해와 코드의 순서다 |
| `tiles` | 타일 파일의 `sha256`, `size_bytes`, `count`, `min_zoom`, `max_zoom`, `layer`, `bounds` |
| `sources[]` | `dataset_id`, `title`, `attribution` |
| `limitations[]` | 화면에 그대로 보이는 한계 |

| `years[]`의 항목 | 내용 |
|---|---|
| `year`, `is_official` | 해, 지금의 공식 지수인지. 2026년만 `true`이고 모든 격자의 점수가 공식 지수와 같다 |
| `known` | 그해까지 지정된 유산: `total`, `by_type[]`{`type`, `name`, `count`, `few`}. `few`는 20건보다 적어 유산 몇 건에 점수가 크게 달라질 수 있다는 표시다. 환경 요소를 쓸지는 그해가 아니라 지금의 건수로 정하므로(성곽·관아만 쓰지 않는다) `few`가 환경 요소를 뺐다는 뜻은 아니다 |
| `added` | 앞의 기준 해보다 뒤에, 그해까지 지정된 유산: `total`, `by_type[]`. 1965년은 그해까지의 전부다 |
| `changes[]` | 앞선 기준 해마다 하나, 가까운 해부터: `from_year`, `counts`(`change_classes` 차례의 격자 수) |
| `against_official` | 지금 지수와 견준 것: `rank_correlation`(순위상관. 점수가 모두 같으면 `null`), `same_level_cells`, `matrix`(줄 = 그해의 등급, 칸 = 지금의 등급). 2026년은 `null` |
| `later` | 그해 뒤에 지정된 유산이 그해의 지수에서 어디에 있었는지: `later`와, 그해까지 지정된 유산에서 `min_distance_m`보다 멀리 떨어진 것만 본 `later_apart`. 저마다 `site_count`, `block_count`, `captured[]`{`area_percent`, `site_percent`, `low`, `high`}. 셀 유산이 없으면 뒤의 세 값은 `null`이다. 2026년은 `null` |
| `settled` | 그해까지 시가지로 잡힌 땅: `area_km2`, `share_percent`, `by_level[]`{`level`, `name`, `cells`, `settled_km2`, `share_percent`}. 등급은 그해가 아니라 **지금의 공식 등급**이다. 격자가 없는 등급의 `share_percent`는 `null`이다. 1985·1995·2005·2015년에만 있고 나머지는 `null` |

### `GET /tiles/timeline.pmtiles`

벡터 타일이다. 레이어 `timeline`, 100m 격자의 면, 줌 8–12. 속성은 `e`와 `n`([2장](#2-지도-자료)의 `grid`와 같음), `s1965`부터 `s2026`까지(해마다의 정수 점수, 소수점 아래를 버림), `b1985`·`b1995`·`b2005`·`b2015`(그해까지 시가지로 잡힌 10m 화소의 비율, %)다. 주소의 `v`, 없거나 깨진 파일의 처리와 캐시는 `georef.pmtiles`와 같다.

### `GET /api/v1/terrain`의 `result`

`python -m chigis.terrain`이 `data/terrain/terrain.json`으로 만든다([ADR-0020](DECISIONS/0020-timeline-and-3d.md)). 지도를 3D로 볼 때만 쓴다.

| 항목 | 내용 |
|---|---|
| `schema_version`, `created_at` | 1, 만든 시각 |
| `encoding`, `tile_size` | `terrarium`(높이 = R·256 + G + B/256 − 32768 m), 256 |
| `vertical_step_m` | 담은 높이의 간격(0.25m) |
| `elevation_range_m` | 자료가 덮은 곳의 `[가장 낮은 높이, 가장 높은 높이]` |
| `coverage` | 자료가 덮은 범위 `[서, 남, 동, 북]`. 밖은 0m다 |
| `source` | 원본 표고 자료의 `dataset_id`, `title`, `attribution`, `file_sha256` |
| `tiles` | 타일 파일의 `sha256`, `size_bytes`, `count`, `min_zoom`, `max_zoom`, `bounds` |
| `notes[]` | 화면에 그대로 보이는 한계 |

### `GET /tiles/terrain.pmtiles`

높이를 색에 담은 그림 타일(손실 없는 WebP, 줌 8–12)이다. 주소의 `v`, 없거나 깨진 파일의 처리와 캐시는 `georef.pmtiles`와 같다.

## 11. 주소로 위치 찾기

`python -m chigis.address`가 만든 `data/address/`를 읽는다([ADR-0013](DECISIONS/0013-address-search.md)). 분석 결과가 없어도 응답하고, 위험도 계산에는 쓰지 않는다. 입력한 글자는 로그에 남기지 않는다.

### `GET /api/v1/addresses/search?q=&limit=`

`q`는 1–100자, `limit`는 1–20(기본 10)이다.

```json
{
  "available": true,
  "outcome": "found",
  "query": { "kind": "road", "name": "시험로", "number": "14-2" },
  "total": 1,
  "matches": [
    {
      "id": "471300000001-14-2",
      "road_address": "시험로 14-2",
      "lot_address": "가상동 12-3",
      "matched_lot": null,
      "building_name": null,
      "postal_code": "00000",
      "place": {
        "source": "estimate",
        "basis": "road_shape",
        "lon": 129.2,
        "lat": 35.8,
        "within_m": 150,
        "bounds": [129.19834, 35.79865, 129.20166, 35.80135],
        "area_name": null
      }
    }
  ],
  "roads": []
}
```

(지어낸 예다)

| 항목 | 내용 |
|---|---|
| `available` | 주소 자료를 만들지 않았으면 `false`이고 `outcome`은 `none`, 목록은 비어 있다. 파일이 깨졌으면 503 `data_not_ready` |
| `outcome` | `found`: 적은 것과 맞는 주소. `near`: 도로나 동·리는 맞지만 그 번호가 없어 가까운 번호를 준다(5건까지, `total`은 준 수). `none`: 없음 |
| `query` | 서버가 알아들은 것. `kind`는 `road`(도로명), `lot`(지번), `building`(건물 이름). `number`는 적지 않았으면 `null`. `none`이면 `query`도 `null`일 수 있다 |
| `total` | 맞는 주소의 전체 수. `matches`는 `limit`까지만 담는다 |
| `matches[].road_address` | "경상북도 경주시"를 뺀 도로명주소. 읍·면은 앞에 붙인다(`감포읍 …`). 지하나 공중의 주소는 번호 앞에 `지하`, `공중`을 적는다 |
| `matches[].lot_address` | 대표 지번(`안강읍 산대리 산 12-3`). `matched_lot`은 대표 지번이 아닌 관련 지번으로 찾았을 때 그 지번, 아니면 `null` |
| `place.source` | `official`(출입구 좌표), `building`(상가정보의 건물 좌표), `estimate`(어림), `area`(범위만 앎) |
| `place.basis` | `entrance`, `shops`, `same_number`(같은 번호의 다른 건물), `road_shape`(도로 모양), `neighbours`(앞뒤 번호), `lots`(가까운 지번), `town`(법정동·리의 범위), `district`(읍·면·동의 범위), `withheld`(공식 자료가 위치를 공개하지 않음) |
| `place.lon`, `lat` | WGS84, 소수 6자리. `area`면 `null` |
| `place.within_m` | 시험에서 열에 아홉 넘게 든 거리: `building` 100, `estimate` 150·300·500. `official`과 `area`는 `null` |
| `place.bounds` | `[서, 남, 동, 북]`. 점이면 `within_m`(`official`은 100m)의 네모, `area`면 범위 |
| `place.area_name` | `area`일 때 그 범위의 이름(`인왕동`), 아니면 `null` |
| `roads[]` | 번호 없이 도로 이름의 앞부분만 적었을 때, 그 글자로 시작하는 도로 이름(8개까지) |

알아듣는 모양: `첨성로 140-25`, `첨성로140-25`, `경상북도 경주시 감포읍 감포로2길 5`, `원효로 181번길 5`, `첨성로 140-25 (황남동)`, `첨성로 140-25, 2층`, `황남동 118-4`, `산대리 산 12-3`, 건물 이름의 일부(두 글자부터).

### `GET /api/v1/addresses`

자료의 규모, 근거별 비율, 시험 결과, 출처를 담은 요약이다. 틀은 10장과 같다(`available`, `result`).

| 항목 | 내용 |
|---|---|
| `schema_version`, `created_at` | 1, 만든 날짜 |
| `address_count` | 주소 수 |
| `places[]` | `source`, `within_m`, `count`, `percent`. 근거와 거리마다 하나, `official`부터 `area`까지 여섯 줄 |
| `checks.hidden` | `trials`와 `bands[]`{`within_m`, `count`, `inside_percent`}: 아는 주소를 숨기고 다시 찾은 시험. `count`가 0이면 `inside_percent`는 `null` |
| `checks.independent` | `count`와 `groups[]`{`source`, `within_m`, `count`, `inside_count`, `median_m`}: OSM 번지와 견준 결과. `count`가 0이면 `median_m`은 `null` |
| `official` | 공식 파일을 썼으면 `{ "matched", "withheld", "unmatched", "sha256" }`, 아니면 `null` |
| `sources[]` | `dataset_id`, `title`, `source_org`, `license`, `valid_time`, `attribution` |
| `notes[]` | 화면에 그대로 보일 한계 |

## 12. 언어

설계와 이유는 [ADR-0014](DECISIONS/0014-two-languages.md)에 있다.

- `/api/v1/`의 JSON 응답(오류 포함)은 `Accept-Language`에 따라 한국어나 영어로 온다. 타일과 정적 파일은 언어와 관계없다.
- 고르는 법: `ko`·`ko-*`와 `en`·`en-*` 가운데 q값이 가장 큰 것, 같으면 먼저 적힌 것이다. 머리글이 없거나, 다른 언어나 `*`뿐이거나, 200자를 넘으면 한국어다.
- 응답에는 `Content-Language: ko` 또는 `en`과 `Vary: Accept-Language`가 붙는다.
- 모양, 수, 코드, 순서는 같고 글만 다르다. 한국어 응답은 이 기능이 생기기 전과 바이트까지 같다. 영어 글의 음수 부호는 `−`(U+2212)다.
- 영어 이름으로 바뀐 유산·인물·절·문헌에는 `name_ko`(원래 이름)가 더해진다. 한국어 응답에는 없다.
- 영어 응답에서도 한국어로 남는 것: 사용자가 붙인 구역 이름, 주소와 주소 찾기의 답 전체, 국가유산청 설명문의 원문과 인용, 법령 링크가 가리키는 글, `id`
- 번역 표에 없는 글(새로 지정된 유산, 새 문장)은 한국어로 오고, 서버 기록에 그 자리의 이름만 남는다. 옮기다 문제가 생기면 요청을 실패시키지 않고 한국어를 `Content-Language: ko`로 보낸다.
- 유산과 법령의 영어 이름은 참고용이며 공식 이름이 아니다.

### `GET /api/v1/heritage-names`

지도 타일처럼 유산 코드만 있는 곳에 영어 이름을 붙일 때 쓴다. 분석 결과가 없으면 503 `data_not_ready`다.

```json
{
  "names": { "<유산 코드>": "<영어 이름>" },
  "note": "영어 이름은 참고용이며 공식 이름이 아닙니다."
}
```

`names`는 어느 언어로 요청해도 같다. 영어 이름이 없는 유산은 빠지므로 화면은 한국어 이름을 쓴다. `note`는 요청한 언어로 온다.

## 13. `POST /api/v1/alternatives/analyze`

개발 대안 하나(구역 1–10개)의 영향을 구역을 **합친 모양**으로 계산한다. 결정은 [ADR-0019](DECISIONS/0019-development-alternatives.md)에 있고, 계산은 6장의 구역 분석과 같은 함수로 한다. 서버는 대안을 저장하지 않으며, 대안의 순위·합계 점수·추천은 만들지 않는다.

### 요청

```json
{
  "name": "대안 A",
  "buffer_m": 500,
  "zones": [
    {
      "name": "1단계",
      "geometry": { "type": "Polygon", "coordinates": [[[129.21, 35.83], [129.213, 35.83], [129.213, 35.832], [129.21, 35.832], [129.21, 35.83]]] },
      "conditions": { "development_type": "housing", "excavation_depth_m": 4 }
    },
    {
      "name": "2단계",
      "geometry": { "type": "Polygon", "coordinates": [[[129.2125, 35.8305], [129.2145, 35.8305], [129.2145, 35.8325], [129.2125, 35.8325], [129.2125, 35.8305]]] },
      "conditions": { "development_type": "road" }
    }
  ]
}
```

| 항목 | 조건 |
|---|---|
| `name` | 1–50자 |
| `buffer_m` | 6장과 같음(100–1,000 정수, 기본 500). 대안 전체에 하나 |
| `zones` | 1–10개 |
| `zones[].name` | 1–50자. 서로 같아도 된다(순서 번호가 구역을 가리킨다) |
| `zones[].geometry`, `zones[].conditions` | 6장의 `geometry`, `conditions`와 같은 조건 |

대안 전체의 한도는 꼭짓점 합계 2,000개, 선의 길이 합계 약 300km, 합친 면적 100㎢다. 꼭짓점과 길이는 좌표를 바꾸기 전에 본다. 구역이 둘 이상이면 합친 모양(닫기 전)의 점이 2만 개를 넘는 것도 거절한다.

| 상태 | `code` | 언제 |
|---|---|---|
| 422 | 6장의 구역 오류 | 구역 하나의 문제. 코드와 문장은 6장과 같고 `details.zone_index`(0부터)를 더한다. 여러 구역이 틀렸으면 앞선 구역의 것 |
| 422 | `alternative_too_complex` | 모든 구역의 꼭짓점 합이 2,000개를 넘거나 선의 길이 합이 약 300km를 넘음. 구역 하나만으로 넘으면 그 구역의 오류(`zone_invalid_geometry`)를 낸다. 또는 구역들이 잘게 겹쳐 합친 모양의 점이 2만 개를 넘음(문장이 다르다) |
| 422 | `alternative_too_large` | 합친 면적이 100㎢를 넘음 |
| 422 | `validation_error` | 모르는 항목, 이름 길이, 구역 수 등 |
| 503 | `data_not_ready` | 분석 결과가 없음 |

### 응답

예시의 값은 위 요청을 2026-12-31의 분석 결과로 계산한 것이다. 긴 부분은 줄였고 `zones`는 첫 구역만 적었으며, `analysis_id`와 `analyzed_at`은 자리표시다.

```json
{
  "analysis": { "analysis_id": "R1-0a1b2c3d4e", "…": "meta와 같음" },
  "analyzed_at": "2026-12-31T03:00:00Z",
  "alternative": {
    "name": "대안 A", "zone_count": 2,
    "area_m2": 92716.1, "sum_area_m2": 100233.6, "overlap_area_m2": 7517.5,
    "perimeter_m": 1367.8, "center": { "lon": 129.212264, "lat": 35.831196 }, "bounds": [129.21, 35.83, 129.2145, 35.8325],
    "analyzed_area_m2": 92716.1, "excluded_area_m2": 0.0, "outside_area_m2": 0.0, "cell_count": 18
  },
  "inside": { "…": "6장의 inside와 같음" },
  "surroundings": { "…": "6장의 surroundings와 같음" },
  "heritage": { "…": "6장의 heritage와 같음" },
  "terrain": [{ "…": "6장의 terrain과 같음" }],
  "impact": {
    "excavation_area_m2": 92716.1, "zones_assumed": 2,
    "excavation_volume_m3": 240561.2, "zones_without_depth": 1,
    "high_risk_area_m2": 92716.1,
    "excavation_in_high_risk_m2": { "min": 92716.1, "max": 92716.1 },
    "avoidable_by_layout": false
  },
  "opinion": { "key": "consult_first", "text": "계획을 확정하기 전에 관할 기관과 먼저 협의하는 것이 좋겠습니다.", "zone_indexes": [0, 1] },
  "checks": [{ "…": "6장의 checks와 같음" }],
  "zones": [
    {
      "index": 0, "name": "1단계", "area_m2": 60140.3, "analyzed_area_m2": 60140.3,
      "risk_mean": 95.9, "risk_max": 97.6, "high_risk_percent": 100.0,
      "confidence_mean": 69.6, "uncertainty_mean": 8.9, "heritage_overlap_count": 1,
      "recommendation": { "key": "consult_first", "text": "…", "notes": ["…"] },
      "impact": { "…": "6장의 impact와 같음" },
      "warnings": []
    }
  ],
  "warnings": [
    { "code": "zones_overlap", "message": "구역끼리 7,517㎡ 겹칩니다. 합친 면적에는 한 번만 넣었지만, 굴착 예상 면적과 부피에는 두 번 들어갈 수 있습니다." },
    { "code": "depth_missing", "message": "굴착 깊이를 적지 않은 구역 1개는 굴착 부피에서 빠졌습니다." }
  ],
  "limitations": ["…"],
  "law_checked_on": "2026-12-20",
  "source_ids": ["khs_designated_boundary"]
}
```

- `inside`, `surroundings`, `heritage`, `terrain`, `checks`는 6장과 같은 모양이며, 합친 모양 하나를 구역으로 보고 계산한다. 두 구역 사이의 땅은 주변 띠에 한 번만, 두 구역에 걸친 유산은 한 번만 센다.
- 구역이 하나면 합치지 않으며 값이 6장의 구역 분석과 같다.
- 구역이 둘 이상이면 구역마다 좌표를 바꾼 도형을 합친 뒤 5mm 넓혔다가 줄인다. 따로 바꾼 두 변이 맞닿아 생기는 아주 작은 틈을 없애기 위한 것이며, 1cm보다 좁은 틈은 메운 것으로 본다.
- `sum_area_m2`는 `zones[].area_m2`의 합이고 `overlap_area_m2 = sum_area_m2 − area_m2`(0 이상)다.
- `impact`는 구역마다 6장처럼 계산해 모은다(ADR-0019 결정 2). `L`은 합친 육지(`inside.area_m2`), `H`는 합친 '높음' 이상 면적, `eᵢ`, `lᵢ`, `minᵢ`, `maxᵢ`는 구역의 굴착 면적, 육지, 범위의 두 끝이다. `excavation_area_m2 = min(Σeᵢ, L)`, 겹쳐 센 육지 `D = max(0, Σlᵢ − L)`, `min = max(가장 큰 minᵢ, Σminᵢ − D, 0)`, `max = min(Σmaxᵢ, H, excavation_area_m2)`이며 `min`은 `max`를 넘지 않는다. `excavation_volume_m3`는 깊이를 적은 구역의 부피 합이고(하나도 없으면 `null`), 겹친 땅의 부피는 구역마다 더해진다. `zones_assumed`는 굴착 면적을 적지 않아 육지 전체로 본 구역 수, `zones_without_depth`는 깊이를 적지 않은 구역 수다. `avoidable_by_layout`은 `H`가 없으면 `null`이다.
- `opinion`은 구역마다의 의견 가운데 `consult_first` → `onsite_review_first` → `onsite_review_with_layout` → `no_strong_signal` 순서에서 가장 앞선 것이고, `zone_indexes`는 그 의견이 나온 구역 모두(오름차순)다. 합친 비율로 새 의견을 만들지 않는다.
- `checks`는 합친 면적과 유산으로 판정한다. 구역이 둘 이상이면 `area_threshold`의 설명이 합친 면적을 말하며, 구역마다는 3만㎡보다 좁은데 합치면 넘을 때는 그 사실을 앞에 적는다.
- `zones[]`의 `area_m2`, `analyzed_area_m2`, `recommendation`, `impact`, `warnings`는 그 구역 하나를 6장으로 분석한 것과 같다. `risk_mean`, `risk_max`, `high_risk_percent`(위험도 등급표의 '높음' 이상 비율 합), `confidence_mean`, `uncertainty_mean`은 그 구역 `inside`의 값이고 `heritage_overlap_count`는 겹치는 유산의 수다.

| `warnings[].code` | 언제 |
|---|---|
| `zone_smaller_than_cell`, `zone_partly_water`, `zone_partly_outside` | 6장과 같은 기준을 합친 모양에 적용. 구역이 둘 이상이면 문장이 "대안의 구역"을 말한다 |
| `zones_overlap` | `overlap_area_m2`가 1㎡를 넘음 |
| `depth_missing` | 깊이를 적은 구역과 적지 않은 구역이 섞임 |
| `far_from_known_sites` | 6장과 같은 기준 |

`warnings`는 위 표의 순서로 준다. `excavation_exceeds_zone`은 `zones[].warnings`에만 있다. 영어 응답(`Accept-Language: en`)은 12장을 따르며, 대안과 구역의 이름은 옮기지 않는다.
