# API와 지도 자료 형식 (v1)

> 화면과 서버가 주고받는 형식을 정한다. 형식을 바꿀 때는 이 문서를 먼저 고친다.  
> 예시에 나온 값은 형식을 설명하기 위한 것이며 실제 분석 결과가 아니다.

## 1. 공통 규칙

- 좌표는 EPSG:4326이고 **경도, 위도** 순서다. 길이는 m, 면적은 ㎡다.
- 점수는 0–100이고 소수 첫째 자리까지 준다. 둘째 자리 아래는 **버린다.** 반올림하면 84.96점이 "85.0 보통"으로 보여 등급과 어긋난다. 면적과 거리는 반올림한다.
- 값이 없으면 키를 빼지 않고 `null`을 준다. `null`이 될 수 있는 항목은 [이 장 끝의 표](#null이-될-수-있는-항목)에 있는 것뿐이다.
- 등급은 1(매우 낮음)부터 5(매우 높음)까지다. 경계값은 위 등급에 속한다.
- 위험도, 신뢰도, 불확실성은 언제나 서로 다른 항목이다.
- `environment`(종합 환경 유사도)는 위험도를 이루는 요소 가운데 **지형 조건만** 따로 본 상대 순위다. 알려진 유산과의 거리는 쓰지 않는다. 네 번째 지표가 아니므로 등급 이름과 경계는 위험도의 것을 쓴다. 알려진 유산에서 먼 곳을 볼 때 위험도와 함께 보여 준다([ADR-0004](DECISIONS/0004-risk-index.md)).
- 유형 코드: `tomb`(고분·묘), `buddhist`(불교유산), `fortress`(성곽·관아), `living`(생활·생산·기타)
- 오류 형식은 [아키텍처 5장](ARCHITECTURE.md)과 같다.

| 상태 | `code` | 언제 |
|---|---|---|
| 404 | `outside_study_area` | 경주시 경계 밖의 위치 |
| 404 | `water_cell` | 경계 안이지만 수면이라 분석하지 않은 위치 |
| 404 | `cell_not_found` | 없는 격자 ID |
| 404 | `not_found` | 없는 지도 파일 |
| 416 | `range_not_satisfiable` | 지도 파일 밖을 가리키거나 형식이 틀린 범위 요청 |
| 422 | `validation_error` | 요청 형식 오류(경도 ±180, 위도 ±90 밖의 값 포함) |
| 503 | `data_not_ready` | 분석 결과를 아직 만들지 않음. `meta`는 모델 비교 결과(`model_comparison.json`)를 읽을 수 없을 때도, `history-map`은 과거 지도 파일이 깨졌을 때도 이 코드를 쓰며, 안내 문구가 다르다 |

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
| `datasets` | `source_url`, `license`, `attribution`, `valid_time`, `crs`, `geometry_type`, `spatial_resolution`, `notes` | 카탈로그에 적지 않음(모르는 값) |
| `datasets` | `retrieved_at`, `record_count`, `quality`, `problem` | [5장](#5-get-apiv1datasets) 참고 |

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

카탈로그(`data/catalog/datasets.json`)에 등록된 모든 데이터셋과 수집 상태. 자료의 뜻과 한계는 [데이터 카탈로그](DATA_CATALOG.md)에 있다. 아직 받지 않은 데이터셋도 목록에 나오며 오류가 아니다.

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
      "data_status": "real", "sensitive_level": "public", "notes": "…",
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
