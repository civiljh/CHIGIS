<div align="center">

<h1>CHIGIS</h1>

<p><b>Cultural Heritage Intelligence Geographic Information System</b><br>경주시 문화유산 사전 검토 GIS</p>

<p>실험 단계 · 공개 시연 · 연구용 시제품</p>

<p><a href="README.md" lang="en">English</a> · <a href="README.ko.md">한국어</a></p>

<p><b><a href="https://chigis-deploy.onrender.com">사이트 열기</a></b></p>

<p><sub>무료 서버라 한동안 쓰지 않았으면 처음 열 때 1분쯤 걸립니다. 영어로 열리며 오른쪽 위에서 한국어로 바꿉니다.</sub></p>

</div>

<img alt="경주시 전체의 종합 위험도를 다섯 단계 색으로 보인 첫 화면" src="docs/images/map.ko.webp" width="100%">

<p align="center">
<a href="#무엇을-하는-도구인가">하는 일</a> ·
<a href="#알아-둘-한계">한계</a> ·
<a href="#빠른-시작">빠른 시작</a> ·
<a href="#문서">문서</a> ·
<a href="#자료-출처와-라이선스">자료와 라이선스</a>
</p>

CHIGIS는 경주시에서 문화유산을 어디부터 조사하면 좋을지 검토하도록 돕는 실험용 웹 GIS입니다. 공개된 지도 자료를 모아 경주시 안에서 견주는 상대 지표로 만들고, 데이터 신뢰도와 모형의 민감도를 따로 보여 줍니다. 미리 살펴보는 검토와 연구를 위한 것이며, 유적의 위치를 확정하거나 발견 확률을 추정하지 않고, 공식 조사와 법적·행정적 결정을 대신하지 않습니다.

색은 경주시 안에서 조사 우선순위를 견주는 상대 순위이며, 유적이 발견될 확률이 아닙니다.

## 화면

<table>
<tr>
<td width="50%" valign="top"><img alt="감포의 격자 하나를 골라 위험도, 신뢰도, 불확실성을 따로 보인 화면" src="docs/images/cell-detail.ko.webp" width="100%"><br><b>격자 하나, 서로 다른 세 지표.</b> 위험도, 데이터 신뢰도, 예측 불확실성을 합치지 않고, 근거가 부족한 곳은 그렇다고 알립니다.</td>
<td width="50%" valign="top"><img alt="가상의 개발 구역을 그려 결과를 본 화면" src="docs/images/zone-review.ko.webp" width="100%"><br><b>개발 구역 검토.</b> 구역을 그리고 계획을 넣으면 먼저 확인할 것을 보여 줍니다. 그림의 구역은 지어낸 것입니다.</td>
</tr>
</table>

<img alt="가상의 구역으로 만든 예시 계획의 세 대안을 나란히 놓은 화면" src="docs/images/alternatives.ko.webp" width="100%">

**개발 대안 비교.** 구역을 묶어 대안을 만들고 나란히 봅니다. 작은 글씨는 기준안과의 차이입니다. 순위는 매기지 않습니다. 그림은 화면에 들어 있는 예시 계획이며, 구역은 지어낸 것입니다.

<img alt="1936년 지도에서 읽은 땅 쓰임과 지금을 견준 변화 화면" src="docs/images/oldmap-change.ko.webp" width="100%">

**옛 지도 읽기.** AI가 1936–1937년에 고친 지형도의 기호를 읽어 지금의 땅과 견주었습니다. 전문가의 검수를 받지 않았고 위험도 계산에는 쓰지 않습니다.

<sub>그림의 지도와 자료: 국가유산청, © OpenStreetMap 기여자, © OpenMapTiles(OpenFreeMap), Copernicus WorldDEM-30, ESA WorldCover 2021, 스탠퍼드대학교 도서관(원자료: 조선총독부·육지측량부). 자세한 조건은 <a href="#자료-출처와-라이선스">자료 출처와 라이선스</a>에 있습니다.</sub>

## 무엇을 하는 도구인가

- **지도**: 경주시를 이동·확대하며 배경지도를 고르고, 좌표와 축척을 봅니다. 배경지도 서버가 끊기면 단색 배경으로 바꾸고 계속 동작합니다.
- **주소로 찾기**: 도로명주소, 지번, 건물 이름을 적으면 그 자리로 갑니다. 건물의 자리를 모르는 주소는 어림한 원이나 동·리의 범위로 보이고 그렇게 알립니다. [주소 자료를 만들어야](#주소로-위치-찾기) 씁니다.
- **분석 결과**: 종합·유형별 위험도, 환경 유사도, 데이터 신뢰도, 예측 불확실성을 하나씩 골라 5단계나 연속 색으로 보고, 지정구역·하천·시 경계를 겹쳐 봅니다. 지도를 누르면 그 격자(100m)의 세 지표를 따로 보여 줍니다.
- **점수의 근거**: 유형별 점수에 쓰인 조건과 그 조건에 유산이 얼마나 있는지, 신뢰도가 깎인 이유, 계산에 쓰지 못한 자료, 한계와 출처를 선택한 격자 패널에서 펼쳐 봅니다. 검증 방법과 결과, 기계학습 모델이나 사전학습 위성 모델로 바꿔 본 결과는 "정보"의 "한계점"에 있습니다.
- **개발 구역**: 지도에 다각형·원·자유형으로 그리거나 주소나 좌표로 만들고, 모양을 고치고, 개발 조건을 넣어 분석합니다. 구역 안과 주변의 세 지표, 굴착될 수 있는 면적, 겹치는 지정유산, 법령에서 확인할 사항을 따로 보입니다. 구역은 **이 브라우저에만** 저장됩니다.
- **구역 파일**: QGIS 등에서 경위도(EPSG:4326) GeoJSON으로 저장한 면을 개발 구역으로 가져오고, 만든 구역의 모양·개발 조건·분석 요약을 GeoJSON으로 내보냅니다. 가져온 파일은 서버로 보내지 않고 브라우저 안에서만 읽습니다. 속성의 뜻은 [구역 파일 형식](docs/API.md#8-구역-파일-geojson)에 있습니다.
- **과거 지도(선택)**: 1936–1937년에 고친 1:50,000 지형도를 지금 지도 위에 불투명도를 바꿔 가며 겹쳐 봅니다. 보기만 하며 위험도 계산에는 쓰지 않습니다. 따로 [만들어야](#과거-지도-겹쳐-보기선택) 보입니다.
- **옛 지도 위치 맞춤(선택, 시험판)**: 옛 지도를 지금 지도에 맞추는 지금 방식과 자동 맞춤을 한 화면(`/georef/`)에서 바꿔 보고, 어긋남과 오차 지도를 봅니다. 기준점을 끄고 옮기고 더해 다시 계산할 수 있습니다. 따로 [만들어야](#옛-지도-자동-위치-맞춤선택-시험판) 보입니다.
- **옛 지도 읽기(선택)**: AI가 읽은 1936년 지도의 땅 쓰임, 지금의 땅, 그 사이의 변화를 한 화면(`/oldmap/`)에서 바꿔 봅니다. 시 전체가 어떻게 바뀌었는지와 읽기가 라벨과 얼마나 같은지를 90% 범위와 함께 보입니다. 위험도 계산에는 쓰지 않습니다. 따로 [만들어야](#옛-지도-읽기선택) 보입니다.
- **유산의 관계(선택)**: 유산의 설명문에 나오는 인물·절·문헌과 가까이 있는 유산을 한 화면(`/graph/`)에서 봅니다. 따로 [만들어야](#지식-그래프선택) 보입니다.
- **구역 비교**: 분석한 구역 2–3개의 세 지표, 지정유산, 개발 영향, 확인할 사항을 표 하나에 나란히 놓습니다. 순위나 추천은 만들지 않습니다.
- **개발 대안 비교**: 구역 여러 개와 개발 조건을 묶어 대안을 만들고(계획 하나에 여섯까지) 한 화면(`/alternatives/`)에서 나란히 봅니다. 겹친 땅과 같은 유산은 한 번만 셉니다. 기준안을 정해 차이를 보고, 어느 때의 상태를 버전으로 남기고, 계획을 파일로 주고받습니다. 계획은 **이 브라우저에만** 저장됩니다. 순위, 합계 점수, 추천은 만들지 않습니다. 먼저 지도에서 구역을 만든 뒤 개발 구역 패널이나 "다른 화면" 메뉴에서 엽니다. 아직 구역이 없으면 가상의 구역으로 만든 예시 계획을 열어 볼 수 있습니다.
- **보고서**: 분석한 구역의 사전 검토 보고서를 새 탭에서 열어 작성자 의견을 적고, 브라우저의 인쇄에서 PDF로 저장합니다.
- **자료 품질과 이용 조건**: 분석에 쓴 자료의 출처, 받은 날짜, 이용 조건, 검사 결과와 분석에 넣지 못한 자료를 한 화면(`/quality/`)에서 봅니다. 합친 품질 점수는 만들지 않습니다.
- **다른 화면**: 지도 말고 볼 수 있는 화면을 메뉴 하나로 모았습니다. 도구 막대와 각 화면의 머리글에 있고, 결과가 없는 화면은 나오지 않습니다.
- **정보**: 안내(하는 일과 쓰는 방법), 유의사항, 한계점, 지도 정보(옛 지형도·배경지도·표고), 자료 출처를 한 패널에 모았습니다.
- **영어와 한국어**: 화면은 **영어로 열리고**, 오른쪽 위의 스위치(EN/KO)로 한국어와 바꿉니다. 지도 위치와 만든 구역은 그대로 남고, 고른 언어는 이 브라우저가 기억합니다. 유산과 법령의 영어 이름은 공식 이름이 아닙니다. 이 문서들은 한국어 화면에 보이는 이름으로 적었습니다.

위험도, 데이터 신뢰도, 예측 불확실성은 **서로 다른 값**이며 합치지 않습니다. 계산 방법과 검증 결과는 [모델 카드](docs/MODEL_CARD.md)에 있습니다.

## 하지 않는 것

- 미발굴 문화유산의 **위치를 확정하지 않습니다.**
- 인허가, 보존, 법적 판단을 하지 않습니다. 최종 판단은 관계 기관과 전문가가 합니다.
- 위험도는 조사 우선순위를 가늠하는 **참고 자료**이지 유적 발견 확률이나 예측 정확도가 아닙니다. 점수가 낮다고 해서 "유적이 없다"는 뜻은 아닙니다.

## 알아 둘 한계

- **검증에서 단순한 방법보다 낫다고 할 수 없었습니다.** 일부 유산을 빼고 다시 계산하면 위험도 상위 15% 면적에 빠진 유산의 48.3%(90% 범위 27.7–61.8%)가 들어옵니다. 무작위(15%)보다 높지만, 알려진 유산과의 거리만 쓴 방법은 54.1%(26.3–70.4%)였습니다. 낮은 등급을 가려내는 데에는 도움이 됩니다(상위 65% 면적에서 95.0%, 거리만 쓰면 85.4%).
- **알려진 유산에서 먼 곳은 잘 맞지 않습니다.** 5km 안에 알려진 유산이 없는 상황을 만들면 상위 15% 면적에 4.4%(2.0–8.2%)만 들어와 무작위보다 낮습니다.
- **근거가 지정·등록 유산뿐입니다.** 지정되지 않은 유적과 발굴 조사 자료는 들어 있지 않습니다. 조사하지 않은 곳을 유적이 없는 곳으로 다루지 않습니다.
- **100m 격자는 계산 단위**이며 위치 정확도가 아닙니다.
- **로그인이 없습니다.** 요청의 크기와 동시에 도는 계산의 수만 제한합니다.

수치는 분석 `R1-cae9fed240`의 결과이며, 검증 방법과 전체 표는 [모델 카드](docs/MODEL_CARD.md)에 있습니다. 나머지 한계는 [알려진 제약](docs/KNOWN_LIMITATIONS.md)에 모았습니다.

## 준비물

- git
- [uv](https://docs.astral.sh/uv/): 백엔드의 Python 3.13 환경과 패키지를 관리합니다. Python은 따로 설치하지 않아도 uv가 받아 씁니다.
- Node.js 22.22.2, 24.15 또는 26 이상(npm 포함): 화면을 빌드할 때 씁니다.
- 인터넷: 설치와 자료 받기에 필요합니다. 배경지도는 외부 서비스입니다.
- 디스크: 약 1.7GB(백엔드 패키지 0.9GB, 화면 패키지 0.7GB, 자료와 결과 0.1GB). uv·npm의 내려받기 캐시와 시험용 Chromium(약 0.7GB)은 따로 듭니다.

**확인한 환경**은 Windows의 WSL2 Ubuntu 26.04.1(12코어, WSL 메모리 12GB), uv 0.13.10, Node.js 26.13.1, npm 11.20.0입니다. 이 PC에는 uv, Node.js, 시험용 Chromium이 이미 설치돼 있었습니다. **확인하지 않은 환경**: Windows에서 바로 실행(PowerShell), macOS, 다른 리눅스 배포판, Firefox·Safari, 실제 휴대전화.

## 빠른 시작

```bash
git clone https://github.com/civiljh/CHIGIS.git
cd CHIGIS/backend
uv sync --locked            # 백엔드 설치
uv run chigis fetch         # 자료 받기
uv run chigis build         # 분석 결과 만들기
uv run python -m chigis.address  # 주소 찾기 자료 만들기
cd ../frontend
npm ci                      # 화면 패키지 설치
npm run build               # 화면 빌드
cd ../backend
uv run chigis serve         # 서버 실행. 끝낼 때는 Ctrl+C
```

브라우저에서 <http://127.0.0.1:8000>을 엽니다. 경주시 지도에 위험도 색이 보이고, 아래 상태 표시줄에 분석 ID와 "분석 데이터 준비됨"이 뜨면 됩니다.

걸린 시간은 2026-12-23에 새로 받은 폴더(리눅스 파일 시스템)에서 쟀습니다.

| 명령 | 시간 | 조건 |
|---|---|---|
| `uv sync --locked` | 1초 안 | 패키지가 uv 캐시에 있을 때 |
| `uv run chigis fetch` | 26초 | 유산 상세 242건을 미리 받아 둔 상태. 처음부터 받으면 약 8분([자료 받기](#자료-받기)) |
| `uv run chigis build` | 3분 5초 | 메모리 최대 약 1.3GB |
| `uv run python -m chigis.address` | 39초 | 2026-12-24, CPU 4개로 제한 |
| `npm ci` | 10초 | 패키지가 npm 캐시에 있을 때 |
| `npm run build` | 9초 | |
| `uv run chigis serve` | 2초 안에 접속 | |

처음 설치하는 PC에서는 패키지를 내려받는 시간이 더 걸립니다. 그 시간은 재지 못했습니다.

## 설치

`backend` 폴더의 `uv sync --locked`는 잠금 파일(`uv.lock`) 그대로, `frontend` 폴더의 `npm ci`는 `package-lock.json` 그대로 설치합니다. 화면의 개발 서버와 폴더 구조는 [frontend/README.md](frontend/README.md)를 보세요.

## 자료 받기

`backend` 폴더에서 실행합니다.

```bash
uv run chigis fetch                              # 받지 않은 자료만 받기
uv run chigis fetch --only khs_designated_boundary
uv run chigis fetch --help                       # 모든 옵션
```

- 국가유산청의 지정·보호구역 경계와 유산 분류, 행정경계·하천, 표고, 토지피복, 주소 찾기 자료를 받아 검사하고 출처를 기록합니다. `data/raw/`에 저장하며 저장소에 커밋하지 않습니다.
- 처음에는 유산 242건의 상세 정보를 한 건씩 요청합니다. 국가유산청 서버에 부담을 주지 않으려고 요청 사이에 1.5초 이상 쉽니다. 요청 한 건에 약 1.9초로 재어 전체는 약 8분으로 계산됩니다. 받은 응답은 보관하므로 다시 실행하면 없는 것만 요청합니다.
- 서버가 거부하면 바로 멈춥니다. 받은 자료는 남아 있으니 30분 이상 지난 뒤 같은 명령을 다시 실행하면 이어서 받습니다.
- 행정경계와 하천, 주소 찾기에 쓰는 주소·건물 위치·도로는 저장소에 담은 스냅샷(`data/snapshots/`)으로 만들고, 표고와 토지피복은 공개 저장소에서 경주시 범위만 읽습니다(약 19MB).
- 이용 조건과 품질 검사 결과는 [데이터 카탈로그](docs/DATA_CATALOG.md)와 화면의 "자료 품질과 이용 조건"(`/quality/`), `GET /api/v1/datasets`에서 봅니다.

### 자료가 바뀌었는지 확인하기

```bash
uv run chigis check-updates                      # 국가유산청의 경계와 목록이 받아 둔 것과 달라졌는지 확인
uv run chigis check-updates --again              # 마지막 확인에서 20시간이 지나지 않았어도 다시 확인
```

- `chigis fetch`로 받은 자료와 견줍니다. 국가유산청 서버에 두 번만 요청합니다(경계 약 400KB, 목록 약 1.6MB).
- 달라진 유산의 이름과 코드, 다음에 할 일을 알려 줍니다. **받아 둔 자료와 분석은 바꾸지 않습니다.** 새 자료로 다시 분석하면 분석 ID와 점수가 바뀔 수 있어, 반영할지는 사람이 정합니다.
- 끝내는 코드는 0(바뀐 것 없음), 3(바뀐 것 있음), 2(서버가 거부함), 1(그 밖의 오류)입니다.
- 받은 파일과 결과는 `data/updates/`에 남습니다(한 번에 약 2MB). 필요 없으면 지워도 됩니다.
- 표고·토지피복은 판이 정해진 파일이고 행정경계·하천과 주소 찾기 자료는 저장소에 담은 사본을 쓰므로 확인하지 않습니다.

매일 확인하려면 예약 실행에 등록합니다. `<저장소>`는 실제 위치로 바꿉니다. 아래 두 예는 예약으로 등록해 돌려 보지는 않았습니다.

리눅스와 WSL의 cron(`crontab -e`에 한 줄):

```
0 9 * * * cd <저장소>/backend && $HOME/.local/bin/uv run chigis check-updates >> $HOME/chigis-check-updates.log 2>&1
```

Windows 작업 스케줄러로 WSL의 명령을 실행(PowerShell에서 한 번):

```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-e bash -lc "cd <저장소>/backend && uv run chigis check-updates >> ~/chigis-check-updates.log 2>&1"'
$trigger = New-ScheduledTaskTrigger -Daily -At 09:00
Register-ScheduledTask -TaskName 'CHIGIS check-updates' -Action $action -Trigger $trigger
```

## 분석

`backend` 폴더에서 실행합니다.

```bash
uv run chigis build                              # 격자, 위험도, 검증 결과, 지도 자료를 data/build/에 만들기
uv run chigis build --help                       # 모든 옵션
uv run chigis model-card                         # 결과의 수치로 모델 카드(docs/MODEL_CARD.md)를 다시 만들기
uv run chigis compare-models                     # 선택: 랜덤 포레스트·XGBoost와 같은 조건으로 비교해 docs/MODEL_COMPARISON.md 만들기
```

- 확인한 PC에서 3분 5초가 걸렸습니다. 진행 상황은 다섯 단계로 표시됩니다.
- `chigis fetch`로 받은 자료 가운데 다섯 가지(경계, 유산 속성, 행정경계·하천, 표고, 토지피복)가 모두 필요합니다. 빠진 파일이 있으면 이름을 알리고 멈추며, 이때 이전 결과는 그대로 남습니다.
- 같은 자료와 설정으로 다시 만들면 분석 ID와 점수가 같습니다. 2026-12-23 기준 분석 ID는 `R1-cae9fed240`이며, 원본 자료가 바뀌면 달라질 수 있습니다.
- `chigis compare-models`는 실행하지 않아도 됩니다. 위험도를 바꾸지 않고, 비교 결과를 [모델 비교](docs/MODEL_COMPARISON.md) 문서와 화면의 "정보" 가운데 "한계점"에 보입니다(실행하지 않았으면 화면에 나오지 않습니다). 확인한 PC에서 다른 작업과 함께 돌렸을 때 약 8분이 걸렸고, 메모리는 최대 약 2.5GB(모든 프로세스의 합)였습니다.

### 주소로 위치 찾기

도로명주소, 지번, 건물 이름으로 자리를 찾는 표를 만듭니다. 위험도 계산에는 쓰지 않으며, 만들지 않으면 찾을 때 만드는 방법이 나옵니다. `chigis fetch`를 한 뒤 `backend` 폴더에서 실행합니다.

```bash
uv run python -m chigis.address                  # data/address/에 주소 77,855건의 자리 만들기
uv run python -m chigis.address --entrances <파일>  # 위치정보요약DB를 받았을 때
```

- **건물의 자리를 아는 주소는 14%뿐입니다.** 누구나 받을 수 있는 자료에 좌표가 있는 건물이 그만큼입니다. 65%는 도로의 모양과 번호로 어림해 150·300·500m 원으로 보이고, 20%는 동이나 리의 범위만 압니다. 어림한 자리에서는 지도에서 실제 자리를 눌러 확인하세요.
- **모든 주소의 자리를 정확히 알려면** [주소기반산업지원서비스](https://business.juso.go.kr)에서 "위치정보요약DB"(경상북도)를 신청해 받은 뒤 `--entrances`로 지정합니다. 본인 인증과 이용 목적 심사가 있습니다. 이 파일은 저장소에 넣지 않습니다. 형식 설명서대로 만들고 지어낸 표본으로 시험했으며, 실제 파일로는 확인하지 못했습니다.
- 찾기는 이 PC의 서버 안에서만 합니다. 적은 주소를 밖으로 보내거나 기록하지 않고, 인터넷이 없어도 됩니다.
- 자리를 정한 방법과 확인한 결과는 [ADR-0013](docs/DECISIONS/0013-address-search.md)에 있습니다.

### 과거 지도 겹쳐 보기(선택)

1914–1915년에 측량하고 1936–1937년에 고친 1:50,000 지형도를 지금 지도 위에 겹쳐 볼 수 있습니다. 위험도 계산에는 쓰지 않으며, 만들지 않아도 나머지는 그대로 동작합니다. `chigis build`를 한 뒤 `backend` 폴더에서 실행합니다.

```bash
uv run chigis fetch --only stanford_topo50k_1936 # 스탠퍼드대학교 도서관에서 도엽 네 장 받기(약 46MB)
uv run python -m chigis.histmap                  # data/histmap/에 지도 타일 만들기(13MB)
```

- 확인한 PC에서 받는 데 약 40초(요청 네 번), 만드는 데 2분 23초가 걸렸고 메모리는 최대 약 1.4GB였습니다.
- 화면을 새로 고치면 "레이어" 패널에 "과거 지도"가 생깁니다. 서버를 다시 시작하지 않아도 됩니다.
- 옛 지도의 위치는 수십 m 어긋날 수 있습니다(산봉우리 11곳에서 잰 차이의 중앙값 32m, 최대 68m). 시의 북쪽·남쪽·서쪽 끝에는 없습니다.

### 지식 그래프(선택)

지정유산의 이름·설명문과 지정·보호구역에서 유산과 인물·절·문헌, 유산과 유산 사이의 관계를 만듭니다. 위험도 계산에는 쓰지 않으며, 만들지 않아도 나머지는 그대로 동작합니다. `chigis build`를 한 뒤 `backend` 폴더에서 실행합니다.

```bash
uv run python -m chigis.graph                    # data/graph/graph.json 만들기
```

- PostGIS가 없어도 됩니다. 공간 관계를 Shapely로 계산합니다.
- PostGIS가 있으면 `uv sync --group postgis`를 한 뒤 `CHIGIS_DATABASE_URL`을 지정해 실행합니다. 도형과 관계를 `chigis_graph` 스키마에 넣어 SQL로 공간 관계를 계산하고, Shapely의 결과와 다르면 파일을 만들지 않고 멈춥니다. 그 데이터베이스에 PostGIS 확장이 이미 있어야 하며, `chigis_graph` 스키마의 테이블만 지우고 새로 만듭니다.
- 접속 주소에는 비밀번호가 들어갈 수 있으므로 화면과 오류 문구에는 호스트와 데이터베이스 이름만 적습니다. `.env`는 커밋하지 마세요.
- 묶음 지정 없이 `uv sync`를 다시 실행하면 PostGIS 연결 라이브러리(psycopg)가 빠집니다.
- 글의 관계와 공간 관계를 함께 묻는 SQL 예시는 `backend/src/chigis/graph/sql/examples.sql`에 있습니다.

만든 뒤에는 "다른 화면" 메뉴와 "정보" 패널에 "유산의 관계 찾아보기"가, 격자와 구역 결과의 유산마다 "관계 찾아보기"가 생깁니다. 누르면 같은 창에서 `/graph/`가 열립니다.

- 유산이나 인물·절·문헌을 고르면 설명문에 나오는 이름, 겹치거나 500m 안에 있는 유산, 근거 문장과 위치를 보여 줍니다. 다른 항목까지 이어지는 길도 찾습니다.
- 선은 이름이 나오거나 가깝다는 뜻입니다. 역사적 관계나 같은 시기를 증명하지 않습니다.

### 옛 지도 자동 위치 맞춤(선택, 시험판)

등고선의 모양을 표고 자료와 맞춰 옛 지도의 기준점을 자동으로 찾고, 좌표 변환 일곱 가지를 비교해 시험판 지도와 오차 지도를 만듭니다. 위험도 계산과 화면의 "과거 지도"에는 쓰지 않습니다. 옛 지도(`uv run chigis fetch --only stanford_topo50k_1936`)와 `chigis build`가 필요합니다. `backend` 폴더에서 실행합니다.

```bash
uv run python -m chigis.georef                   # data/georef/에 georef.json과 georef.pmtiles 만들기
```

- 확인한 PC에서(CPU 4개로 제한) 3분 35초가 걸렸고 메모리는 최대 약 1.4GB였습니다. 결과는 약 14MB입니다.
- 끝에 도엽별 기준점 수, 변환 비교표, 따로 고른 봉우리에서 잰 판정을 출력합니다. 읽는 법은 [ADR-0009](docs/DECISIONS/0009-automatic-georeferencing.md)에 있습니다.

만든 뒤에는 "다른 화면" 메뉴에 "옛 지도 위치 맞춤 (시험판)"이, 지도 화면의 과거 지도 아래에 "다른 맞춤 방법과 비교 (시험판)"이 생깁니다. 누르면 같은 창에서 `/georef/`가 열립니다. 과거 지도 아래의 링크는 과거 지도도 [만들어 두어야](#과거-지도-겹쳐-보기선택) 보입니다.

- "보기"에서 지금 방식과 시험판을 바꾸고, 화살표(실제 어긋남의 20배), 오차 지도, 확인 지점을 켭니다. 판정 문장과 표는 늘 보입니다.
- "기준점 고치기"에서 도엽을 골라 점을 끄거나 옮기거나 더한 뒤 "다시 계산"을 누르면 일곱 변환의 어긋남이 다시 나옵니다. 옛 지도 그림은 바뀌지 않습니다.
- 고친 기준점은 저장되지 않습니다. QGIS가 읽는 형식의 `.points` 파일로 내려받을 수 있습니다(실제 QGIS에서 열어 보지는 않았습니다).

### 옛 지도 읽기(선택)

1936–1937년에 고친 지형도의 식생 기호를 찾아 100m 칸마다 옛 땅 쓰임(논, 밭·뜰, 마을, 숲, 황무지, 모래·물가)을 읽고, 지금의 토지피복(ESA WorldCover 2021)과 견줍니다. 맞는지 재는 데 쓴 라벨은 AI가 지도를 보고 읽었으며 **전문가의 검수를 받지 않았습니다.** 유산이나 유적의 기호는 찾지 않고, 위험도·신뢰도·불확실성 계산에도 쓰지 않습니다. 옛 지도(`uv run chigis fetch --only stanford_topo50k_1936`), `chigis build`, 바로 위의 자동 위치 맞춤이 먼저 필요합니다. `backend` 폴더에서 실행합니다.

```bash
uv run python -m chigis.oldmap --jobs 2          # data/oldmap/에 oldmap.json과 타일 두 개 만들기
```

- `--jobs`는 도엽을 나누어 계산할 프로세스 수입니다(기본 1). 몇으로 해도 결과가 같습니다. 확인한 PC에서(CPU 4개로 제한, `--jobs 2`) 13분이 걸렸고 메모리는 최대 약 2.5GB였습니다.
- 끝에 시험 칸의 결과와 시 전체의 비율을 출력합니다. 읽는 법은 [ADR-0012](docs/DECISIONS/0012-oldmap-reading.md)에 있습니다.

만든 뒤에는 "다른 화면" 메뉴와 "정보" 패널, 지도 화면의 과거 지도 아래에 "옛 지도에서 읽은 땅 쓰임"이 생깁니다. 누르면 같은 창에서 `/oldmap/`이 열립니다.

- "옛 땅 쓰임", "지금의 땅", "변화"를 바꿔 봅니다. 흰 빗금은 확실함이 낮은 칸이고, 변화는 확실함이 "높음"인 칸만 보입니다.
- 칸을 누르면 그 칸의 값이 "누른 자리"에 나옵니다. 옛 지도 그림과 찾은 기호의 점(줌 12부터)도 겹쳐 볼 수 있습니다.
- 범례의 칸 수는 지도에서 센 것입니다. 시 전체의 비율은 무작위 칸으로 잰 "시 전체"에서 봅니다.

### 위성 임베딩 비교(선택)

공개된 사전학습 위성 임베딩(AlphaEarth Foundations 2021, CC BY 4.0)과 경주의 지정유산 위치로 작은 분류기를 학습해, 지금 위험도와 같은 조건으로 비교합니다. 임베딩을 만든 모델은 고치지 않고, 위험도도 바꾸지 않습니다. `chigis build`를 한 뒤 `backend` 폴더에서 실행합니다.

```bash
uv run chigis fetch --only aef_embeddings_2021   # 약 1.3GB 내려받기(저장 1.1GB)
uv run python -m chigis.embedding --jobs 4       # docs/EMBEDDING_COMPARISON.md와 data/embedding/embedding.json 만들기
```

- 확인한 PC에서 받는 데 10분 29초, 만드는 데(CPU 4개로 제한) 2분 10초가 걸렸고 메모리는 최대 약 1.9GB(모든 프로세스의 합)였습니다.
- 결과는 [위성 임베딩 비교](docs/EMBEDDING_COMPARISON.md) 문서에 있고, `data/embedding/embedding.json`이 있으면 화면의 "정보" 가운데 "한계점"에도 보입니다.

## 화면 빌드

```bash
cd frontend
npm run build                                    # frontend/out에 정적 화면을 만들기
```

- 백엔드가 `frontend/out`을 `/`에서 제공합니다. 서버는 시작할 때 이 폴더를 한 번 확인하므로, 빌드한 뒤에는 서버를 다시 시작하세요.
- 배경지도 주소를 바꾸려면 [frontend/README.md의 환경변수](frontend/README.md#환경변수)를 보세요.

## 실행

```bash
cd backend
uv run chigis serve                              # http://127.0.0.1:8000
uv run chigis serve --port 9000                  # 포트 변경
uv run chigis serve --reload                     # 개발용: 소스가 바뀌면 다시 시작
uv run chigis serve --help                       # 모든 옵션
```

다른 터미널에서 상태를 확인합니다.

```bash
curl http://127.0.0.1:8000/api/v1/health
# {"status":"ok","app":"CHIGIS","version":"0.1.0","data_ready":true,"time":"…"}
```

- `data_ready`는 `data/build/manifest.json`이 있고 그 안에 `analysis_id`가 있을 때 `true`입니다.
- 서버는 `127.0.0.1`(이 PC)에서만 접속됩니다. 로그인이 없으므로 인터넷에 열려면 먼저 [공개 서버의 결정 기록](docs/DECISIONS/0015-public-server.md)과 [알려진 제약](docs/KNOWN_LIMITATIONS.md)을 읽으세요.
- API 문서는 `/api/docs`입니다(화면 스크립트를 외부 CDN에서 받으므로 인터넷이 필요합니다. 스키마 `/api/openapi.json`은 서버가 직접 제공합니다). 형식은 [API 문서](docs/API.md)에 있습니다.
- `/api`로 시작하는 경로는 화면 파일로 넘어가지 않고 JSON 오류로 응답합니다.

## 시연

순서, 화면에 보이는 것, 말할 내용은 [시연 대본](docs/DEMO_SCRIPT.md)(5–7분)에 있습니다. 시연 전에 같은 순서를 자동으로 확인합니다.

```bash
cd frontend
npx playwright install chromium                  # 처음 한 번
npm run e2e:demo                                 # 시연 순서를 실제 서버와 실제 분석 결과로 확인
```

- 화면 빌드(`npm run build`)와 분석 결과(`data/build`)가 있어야 합니다. 없으면 무엇을 실행해야 하는지 알리고 멈춥니다.
- 시험이 8132번 포트에 서버를 따로 띄우고, 화면의 수치를 API 응답과 견줍니다. 두 시험에 약 2분 20초가 걸립니다.
- 첫째 시험은 실제 배경지도를 쓰므로 인터넷이 필요합니다. 인터넷이 없으면 `npm run e2e:demo -- -g 끊겨도`로 둘째만 실행합니다.
- 리눅스에서 Chromium이 시스템 라이브러리 부족으로 뜨지 않으면 `npx playwright install-deps chromium`(관리자 권한)을 씁니다. 확인한 PC에는 이미 갖춰져 있어 이 명령은 확인하지 못했습니다.

### 다른 PC로 옮겨 시연하기

새 PC에 저장소를 받고 원래 PC의 네 폴더를 그대로 복사하면 자료 받기·분석·화면 빌드를 건너뜁니다.

```bash
git clone https://github.com/civiljh/CHIGIS.git
cd CHIGIS/backend
uv sync --locked                                 # 인터넷(또는 uv 캐시)이 필요합니다
# 원래 PC의 data/build, data/address, data/raw, frontend/out 폴더를 CHIGIS 안의 같은 자리에 복사한 뒤
uv run chigis serve                              # http://127.0.0.1:8000
```

- 네 폴더는 같은 버전(커밋)의 코드로 만든 것을 씁니다.
- 2026-12-23에 주소 찾기를 만들기 전의 세 폴더(`data/build`, `data/raw`, `frontend/out`)만 복사한 새 폴더에서 네트워크를 완전히 끊고 서버를 띄워, 위의 시연 시험(둘째)이 통과하는 것을 확인했습니다. 같은 PC 안에서 옮긴 것이며, 다른 PC로 옮겨 보지는 않았습니다.
- 과거 지도나 다른 선택 결과를 만들었다면 `data/histmap`, `data/graph`, `data/georef`, `data/oldmap`, `data/embedding`도 함께 복사합니다.
- `data/raw`가 없어도 지도와 분석은 되지만 "자료 품질과 이용 조건" 화면에 "아직 받지 않음"으로 나옵니다.
- 시연만 하면 Node.js가 필요 없습니다. 새 PC에서 `npm run e2e:demo`까지 하려면 `frontend`에서 `npm ci`와 `npx playwright install chromium`(인터넷 필요)을 먼저 합니다.

## 설정

필수 설정은 없습니다. 바꾸고 싶을 때만 환경변수나 저장소 루트의 `.env`(`.env.example`을 복사)로 지정합니다. 빈 값은 무시되고, 우선순위는 명령행 옵션, 환경변수, `.env`, 기본값 순입니다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `CHIGIS_DATA_DIR` | 저장소의 `data/` | 데이터 폴더 |
| `CHIGIS_FRONTEND_DIR` | 저장소의 `frontend/out/` | 화면 정적 파일 폴더 |
| `CHIGIS_HOST` | `127.0.0.1` | 서버 주소 |
| `CHIGIS_PORT` | `8000` | 서버 포트 (1~65535) |
| `CHIGIS_MAX_BODY_KB` | `512` | 요청 본문의 크기 한도(KB). 넘으면 413으로 답합니다 |
| `CHIGIS_MAX_CALCULATIONS` | `2` | 동시에 도는 계산의 수. 넘으면 429로 답합니다 |
| `CHIGIS_PRELOAD` | `false` | `true`면 처음 쓸 때가 아니라 시작할 때 분석 결과와 주소 색인을 읽습니다 |
| `CHIGIS_DATABASE_URL` | 비움 | [지식 그래프](#지식-그래프선택)의 공간 관계를 PostGIS로 계산할 때의 접속 주소. 비우면 데이터베이스 없이 만듭니다 |

상대 경로는 서버를 실행한 폴더 기준이므로 절대 경로를 권장합니다. 기본 경로는 `uv sync`로 만든 개발 환경(소스 폴더에 연결된 설치)에서 계산됩니다. 화면의 배경지도 주소(`NEXT_PUBLIC_BASEMAP_STYLE_URL`)는 빌드할 때 정해지며 [frontend/README.md](frontend/README.md#환경변수)에 있습니다.

## 문제 해결

| 증상 | 할 일 |
|---|---|
| 지도에 위험도 색이 없고 "분석 데이터가 아직 없습니다" | `data/build`가 없거나 파일이 어긋났습니다. `backend`에서 `uv run chigis fetch`, `uv run chigis build`를 실행하고 화면을 새로 고칩니다. |
| `http://127.0.0.1:8000`이 화면 대신 503 | `frontend/out`이 없습니다. `frontend`에서 `npm run build`를 한 뒤 서버를 다시 시작합니다. |
| 포트를 이미 쓰고 있어 서버가 뜨지 않음 | `uv run chigis serve --port 9000`처럼 다른 포트를 씁니다. |
| `chigis fetch`가 서버의 거부로 멈춤 | 30분 이상 지난 뒤 같은 명령을 다시 실행하면 이어서 받습니다. |
| 배경지도 없이 단색 배경만 보임 | 외부 배경지도 서버에 연결하지 못한 것입니다. 분석 기능은 그대로 쓸 수 있고 "다시 시도"를 누를 수 있습니다. |
| WSL에서 설치·빌드가 매우 느림 | `/mnt/c` 아래보다 리눅스 폴더(예: `~/CHIGIS`)에 받으면 빠릅니다. |

## 검사

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q

cd ../frontend
npm run lint && npm run typecheck && npm run test
npx playwright install chromium                  # 처음 한 번
npm run build && npm run e2e                     # 브라우저 시험(가짜 분석 자료, 8123번 포트)
npm run e2e:demo                                 # 시연 순서(실제 분석 결과, 8132번 포트)
```

확인한 PC에서 CPU를 4개만 쓰게 하고 실행했을 때 백엔드 검사는 약 4분 20초, 화면 검사는 약 40초, 브라우저 시험은 약 3분 10초, 시연 시험은 약 2분 20초가 걸렸습니다(2026-12-24). 결과와 확인하지 못한 것은 [시험 결과](docs/TEST_RESULTS.md)에 있습니다.

## 문서

- [시연 대본](docs/DEMO_SCRIPT.md)
- [아키텍처](docs/ARCHITECTURE.md)
- [설계 결정(ADR)](docs/DECISIONS/): 글 속의 "기획서"와 "개발 규칙"은 개발에만 쓴 내부 문서라 이 저장소에는 없습니다.
- [데이터 카탈로그](docs/DATA_CATALOG.md)
- [모델 카드](docs/MODEL_CARD.md)
- [모델 비교](docs/MODEL_COMPARISON.md): 랜덤 포레스트·XGBoost와 견준 결과
- [위성 임베딩 비교](docs/EMBEDDING_COMPARISON.md): 사전학습 위성 임베딩 위에 분류기를 학습해 견준 결과
- [재현 절차](docs/REPRODUCIBILITY.md): 버전, 입력 자료의 해시, 다시 만드는 순서
- [시험 결과](docs/TEST_RESULTS.md): 새로 내려받아 설치하고 실행한 결과, 확인하지 못한 것
- [바뀐 점](docs/CHANGELOG.md): 쓰는 사람에게 영향을 주는 변경
- [API](docs/API.md)
- [알려진 제약](docs/KNOWN_LIMITATIONS.md)

## 자료 출처와 라이선스

| 자료 | 제공 | 이용 조건 | 필수 고지 |
|---|---|---|---|
| 지정·보호구역 경계 | 국가유산청 | 공공데이터포털에 "이용허락범위 제한 없음"(공공누리 유형은 미확인) | 출처: 국가유산청 |
| 유산 목록·상세 속성 | 국가유산청 | 미확인(재배포하지 않음) | 출처: 국가유산청 |
| 행정경계·하천 | OpenStreetMap 기여자 | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | © OpenStreetMap contributors |
| 표고 | Copernicus DEM GLO-30(유럽연합 코페르니쿠스 / ESA) | [Copernicus WorldDEM-30 이용 조건](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf) | 아래 두 문장 |
| 토지피복 | ESA WorldCover 2021 | CC BY 4.0 | © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium |
| 주소와 지번(주소 찾기) | 행정안전부 도로명주소 | 공공데이터포털에 "이용허락범위 제한 없음" | 출처: 행정안전부 도로명주소 |
| 건물 위치(주소 찾기) | 소상공인시장진흥공단 상가(상권)정보 | 공공데이터포털에 "이용허락범위 제한 없음" | 출처: 소상공인시장진흥공단 상가(상권)정보 |
| 도로 모양과 번지(주소 찾기) | OpenStreetMap 기여자 | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | © OpenStreetMap contributors |
| 배경지도(화면 표시 전용) | OpenFreeMap | 무료([약관](https://openfreemap.org/tos/)) | OpenFreeMap © OpenMapTiles Data from OpenStreetMap |
| 과거 지도(화면 표시 전용, 선택) | 스탠퍼드대학교 도서관(원자료: 조선총독부·육지측량부) | [Public Domain Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/) | 의무는 없으며, 화면에 제공 기관을 표시합니다 |
| 위성 임베딩(비교 전용, 선택) | Google / Google DeepMind, AlphaEarth Foundations 2021([Source Cooperative](https://source.coop/tge-labs/aef)에서 배포) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind. |

Copernicus DEM의 필수 고지(원문):

> produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30

화면의 "정보"와 분석 결과, 보고서는 분석에 쓴 자료의 고지와 수집일을 함께 보여 줍니다. 저장소의 `data/snapshots/`에는 OpenStreetMap 자료(© OpenStreetMap contributors, ODbL 1.0)가 들어 있습니다. 자세한 내용은 [데이터 카탈로그](docs/DATA_CATALOG.md)를 보세요.

코드는 MIT 라이선스입니다. [LICENSE](LICENSE)를 참고하세요.
