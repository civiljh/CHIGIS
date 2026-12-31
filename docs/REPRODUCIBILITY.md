# 재현 절차

> **Summary (English).** The analysis `R1-cae9fed240` can be rebuilt from public data with locked package versions and a fixed random seed. The analysis ID is a hash of the input content, all parameters and the model version, so the same ID means the same scores. We rebuilt it twice from an empty folder and 11 result files were identical byte for byte. The heritage data has no fixed version at its source, so a later download may give a different ID; the hashes below let you check. We have not tried another PC, macOS or Windows without WSL.

CHIGIS의 숫자를 다른 사람이 다시 만들고, 같은지 확인하는 방법이다. 재현된다는 것은 **같은 자료와 같은 프로그램이면 같은 숫자가 나온다**는 뜻이고, 그 숫자가 맞다는 뜻이 아니다. 위험도가 얼마나 맞는지는 [모델 카드](MODEL_CARD.md)에 있다.

## 1. 무엇이 고정돼 있나

| 항목 | 고정하는 방법 |
|---|---|
| 서버 패키지 | `backend/uv.lock`. `uv sync --locked`는 잠금 파일과 다르면 멈춘다. Python은 3.13 |
| 화면 패키지 | `frontend/package-lock.json`. `npm ci`는 잠금 파일 그대로 설치한다 |
| 계산 방법 | 모델 `risk-1.0`, 피처 `features-1.0`. 매개변수는 모두 `data/build/risk_model.json`에 적힌다([모델 카드](MODEL_CARD.md)) |
| 난수 | 시작값 `20261218` 하나 |
| 좌표계와 격자 | EPSG:5179, 100m([ADR-0002](DECISIONS/0002-crs-and-grid.md)) |
| 행정경계·하천, 주소 찾기 자료 | 저장소의 스냅샷 `data/snapshots/` |
| 표고, 토지피복 | 판이 정해진 공개 파일(Copernicus DEM GLO-30, ESA WorldCover 2021 v200) |
| 유산 경계와 속성 | **고정돼 있지 않다.** 국가유산청 서버가 지금의 자료를 준다. 받은 시각과 해시로 확인한다(3장) |

**분석 ID**(`R1-` 뒤의 10자리)는 분석에 쓰는 내용(격자 피처, 뺀 격자, 유산, 시 경계), 모든 매개변수, 모델 버전을 합쳐 만든 SHA-256의 앞부분이다. 받은 시각처럼 결과와 무관한 것은 넣지 않는다. ID가 같으면 점수도 같다.

## 2. 다시 만들기

준비물은 [README](../README.ko.md#준비물)에 있다. 선택 기능 없이 분석만 다시 만들 때의 순서다.

```bash
git clone https://github.com/civiljh/CHIGIS.git
cd CHIGIS/backend
uv sync --locked            # 잠금 파일 그대로 설치
uv run chigis fetch         # 자료 받기(처음에는 약 8분)
uv run chigis build         # 분석(확인한 PC에서 약 3분, 메모리 최대 1.3GB)
```

끝에 분석 ID가 나온다. `R1-cae9fed240`이면 공개 사이트와 같은 분석이다. 다르면 3장의 해시로 어느 자료가 달라졌는지 본다.

문서의 숫자가 결과 파일과 같은지는 다시 계산하지 않고 확인할 수 있다.

```bash
uv run chigis model-card --check        # docs/MODEL_CARD.md
uv run chigis compare-models --check    # docs/MODEL_COMPARISON.md (비교를 만들었을 때)
```

분석을 만든 날이 다르면 모델 카드에서 실행 날짜가 적힌 줄이 다르다고 나온다. 그 줄만 다르면 숫자는 모두 같은 것이다.

## 3. 입력 자료의 해시

2026-12-22의 분석이 읽은 파일이다. 원본을 다시 나누어 주지 않는 대신 받은 시각과 SHA-256을 적는다. 출처, 이용 조건, 처리 방법은 [데이터 카탈로그](DATA_CATALOG.md)에 있다.

| 파일 (`data/raw/`) | 받은 시각 (UTC) | SHA-256 |
|---|---|---|
| `khs_designated_boundary/boundary.gpkg` | 2026-12-20T07:03:49Z | `f72158f3137c541badc99bf1e59fa461bf3742775f61640db30359166a1f27a6` |
| `khs_heritage_attributes/attributes.json` | 2026-12-20T07:07:01Z | `14b6886948aed70b2722878747998c2b1e5ae4cb34f59331a3a08ac353be4a73` |
| `osm_gyeongju/boundary.gpkg` | 2026-12-22T00:46:37Z | `d3dffca4ad6fdadb3c86767057d660ff64a1b9cf93c618a8e3a2d203dadc971d` |
| `osm_gyeongju/waterways.gpkg` | 2026-12-22T00:46:37Z | `438196f047bee7f75730b866c71856a08a87b546b341203515fa0bd1e8583251` |
| `cop_dem_glo30/dem.tif` | 2026-12-22T00:47:20Z | `efbeb6cce87d26b7a5b9d3d4aa7c1706383cc97cdab37d1fc14b27906b517fd5` |
| `esa_worldcover_2021/landcover.tif` | 2026-12-22T00:47:29Z | `0c4bc435e97675114353056b89669797e6a6bfad3db0035f1a97e319dafc41e8` |

- `.gpkg` 파일에는 만든 시각이 들어 있어, 내용이 같아도 다시 만들면 해시가 달라질 수 있다. 분석 ID는 파일이 아니라 내용으로 만들기 때문에 영향을 받지 않는다.
- 국가유산청의 원본은 경계 ZIP `3f03370e96a974d418ddefd73f9e17aab497bd7f0062c9e1aaa14a6d75b9fc31`(397,055바이트)과 유산 목록 XML(경상북도 전체), 유산별 상세 XML 242개다. 받을 때마다 파일별 해시가 `data/raw/<dataset_id>/manifest.json`에 적힌다.
- 유산 자료가 그 뒤로 바뀌었는지는 `uv run chigis check-updates`로 확인한다. 바뀌었으면 새 분석은 다른 ID를 갖는다. 틀린 것이 아니라 다른 자료로 만든 다른 분석이다.

## 4. 결과 파일의 해시

같은 입력으로 다시 만들면 아래 11개 파일은 바이트까지 같다. `context.gpkg`, `features.json`, `manifest.json`은 만든 시각이 들어 있어 달라진다.

| 파일 (`data/build/`) | SHA-256 |
|---|---|
| `features.parquet` | `7eb36cba66f3f334a6e01c1196e5cf570f39f31bd45e813b6db31871ad385ce2` |
| `excluded_cells.parquet` | `416b1b3f3a781ee0bb08dd993bc40c3ad86c30edf82aa93538b8bc58f1feda88` |
| `risk.parquet` | `f8782f72cc2943c51a0200ca47a9b14f984629206335fcb6817746609afd1824` |
| `risk_model.json` | `9b1f810e90e3b153bb518cbf65ef5d7aec88722184f5c06d6a1e930aff9cc700` |
| `validation.json` | `9775700a9aedd62d1bd6312e8e531bd951f993924f4f8ecef3e9576f25092713` |
| `tiles/grid.pmtiles` | `aa87fdcf0873cbd659865455136530eb0211e343a4660bae28d8a4fa8615bd75` |
| `tiles/boundary.geojson` | `a461beb9a83ccb6feb876d17c3dbca0e67388066c2adcb0fedeee32790a58e2d` |
| `tiles/excluded.geojson` | `26493eb732932757a98df1accd07a563f44c1d8b3daed22153258811708bc7f4` |
| `tiles/waterways.geojson` | `c003714bbb5bb3c709ba722512163a16409e4a26684cb33af189c2edfb7dce48` |
| `tiles/heritage.geojson` | `2e55b5f80fa6c74785d18136f399db7aef47b3b8f1b99c355a20de10f4804166` |
| `tiles/heritage_points.geojson` | `f7eb0b345b48dffda85c60f15ee40f41882b760ab3c150990a195cc660255b7c` |

## 5. 확인한 것과 확인하지 못한 것

| 만든 것 | 확인한 결과 |
|---|---|
| `chigis build` | 빈 폴더에 세 번(2026-12-24, 2026-12-27, 2027-01-01) 다시 만들어 분석 ID와 위의 11개 파일이 같았다 |
| `chigis compare-models` | 다시 만든 비교 결과 파일이 바이트까지 같았다(2026-12-24) |
| `python -m chigis.histmap` | 타일 527개와 설명 파일이 바이트까지 같았다(2026-12-24) |

모두 받아 둔 원본으로, 한 PC(Windows의 WSL2, Ubuntu 26.04, x86-64)에서 확인했다. 자세한 기록은 [시험 결과](TEST_RESULTS.md)에 있다.

**확인하지 못한 것**

- 국가유산청 자료를 처음부터 다시 받아 같은 ID가 나오는지. 공공 서버에 같은 자료를 되풀이해 요청하지 않으려고 받아 둔 파일을 썼다.
- 다른 PC, macOS, WSL 없는 Windows, ARM 프로세서. 부동소수점 계산의 마지막 자리가 달라지면 격자 피처 파일의 해시가 달라지고, 그러면 분석 ID도 달라진다. 그때는 점수가 거의 같아도 ID로는 같은 분석인지 알 수 없다.
- 옛 지도 읽기, 위성 임베딩 비교처럼 학습한 모델을 쓰는 선택 기능을 다른 PC에서 다시 만드는 것.

## 6. 분석마다 남는 기록

`data/build/manifest.json`에 분석 ID, 만든 시각(UTC), 모델과 피처의 버전, 자료 상태, 격자 수, 입력 자료의 받은 시각과 해시, 결과 파일의 해시와 크기, 한계가 적힌다. 매개변수는 `risk_model.json`에, 검증 결과는 `validation.json`에 있다. 서버를 켜면 파일의 해시를 뺀 요약을 `GET /api/v1/meta`가 답한다.
