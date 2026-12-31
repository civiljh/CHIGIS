# CHIGIS 화면 (frontend)

경주시 문화유산 사전 검토를 돕는 지도 화면입니다. Next.js(정적 내보내기), MapLibre GL JS, Tailwind CSS로 만들었습니다.
빌드 결과(`frontend/out`)는 백엔드(`backend/`)가 `/`에서 제공하므로, 시연할 때 서버는 하나만 띄웁니다.
기술 선택의 이유는 [ADR-0001](../docs/DECISIONS/0001-stack-and-runtime.md), 전체 구성은 [ARCHITECTURE](../docs/ARCHITECTURE.md)를 보세요.

> 이 화면의 위험도는 조사 우선순위를 가늠하는 참고 자료입니다. 유적의 위치를 확정하거나 인허가·보존을 판단하지 않습니다.

## 지금 있는 것

- 경주시를 중심으로 한 지도: 이동, 확대·축소, 경주시 전체 보기, 축척 막대
- 분석 결과 지도: 종합 위험도, 유형별 위험도, 환경 유사도만, 데이터 신뢰도, 예측 불확실성 가운데 하나. 5단계·연속 범례와 불투명도. 불확실성에는 점무늬를 겹칩니다(색각 이상에서는 신뢰도의 파랑과 구별되지 않기 때문입니다).
- 참고 레이어: 지정구역, 보호구역, 하천, 경주시 경계, 분석하지 않은 수면
- 과거 지도(서버에 만들어 두었을 때만): 1930년대에 고친 1:50,000 지형도를 배경지도 위, 분석 결과 아래에 겹치고 불투명도를 바꿉니다. 켠 동안에만 타일을 받습니다. 보고서의 지도에는 넣지 않습니다.
- 격자 선택: 지도를 누르거나, 지도에 초점을 두고 Enter(화면 가운데). Esc로 풉니다. 선택한 격자 패널은 세 지표를 따로 보입니다.
- 주소로 찾기: 지도 왼쪽 위와 개발 구역 패널에서 도로명주소, 지번, 건물 이름으로 찾습니다. 자리를 아는 정도에 따라 점, 점과 원, 원, 네모로 다르게 그리고, 건물의 자리를 알 때만 그 격자를 고릅니다. 적은 주소는 저장하지 않습니다.
- 점수의 근거: 유형별 점수와 요인(값, 같은 구간에 있는 유산과 시 면적의 비율), 신뢰도 감점, 지형 값, 계산에 쓰지 못한 자료, 한계와 출처. 펼친 항목은 다른 격자를 골라도 남습니다. 격자 ID를 복사할 수 있습니다.
- 개발 구역: 지도에 다각형·원·자유형으로 그리거나, 마우스 없이 주소나 중심 좌표와 크기로 사각형을 만듭니다. 꼭짓점을 옮기고 더하고 지울 수 있습니다. 개발 조건을 넣어 분석하면 구역 안과 주변의 세 지표, 굴착될 수 있는 면적, 겹치는 지정유산, 법령에서 확인할 사항을 따로 보입니다. 모양이나 조건을 바꾸면 이전 결과라고 알립니다. 구역은 이 브라우저에만 저장합니다(최대 10개).
- 구역 파일: 경위도 GeoJSON의 면을 구역으로 가져오고(브라우저 안에서만 읽음), 구역의 모양·조건·분석 요약을 GeoJSON으로 내보냅니다. 구멍이 있는 구역은 모양 고치기만 막습니다.
- 구역 비교: 분석한 구역을 셋까지 골라 표 하나에 나란히 봅니다(좁은 화면에서는 항목마다 값을 쌓습니다). 순위나 추천은 만들지 않습니다.
- 개발 대안 비교(`/alternatives/`): 구역 여러 개와 조건을 묶은 대안을 여섯까지 나란히 봅니다. 합계는 서버가 구역을 합친 모양으로 계산합니다. 기준안과의 차이, 버전 스무 개, 계획 파일(`chigis.plan` 1번 형식)을 다룹니다. 지도의 구역은 복사해 담으므로 나중에 지우거나 고쳐도 대안은 그대로입니다. 계획은 이 브라우저에만 저장합니다. 개발 구역 패널과 "다른 화면" 메뉴에서 같은 창으로 엽니다. 계획이 하나도 없으면 가상의 구역으로 된 예시 계획(`lib/alternatives/example.ts`)을 열 수 있습니다.
- 보고서(`/report/`): 분석한 구역의 사전 검토 보고서. 구역 화면의 "보고서 보기"로 새 탭에 엽니다. 지도 그림, 세 지표, 확인할 사항, 출처, 한계와 검증 요약을 담고, 작성자 의견을 적어 인쇄하거나 PDF로 저장합니다(A4 세로). 주소에는 무작위 8자리만 붙고 내용은 이 브라우저에만 있습니다.
- 자료 품질과 이용 조건(`/quality/`): 분석에 쓴 자료의 출처, 받은 날짜, 이용 조건, 검사 결과와 분석에 넣지 못한 입력. 정보 패널의 링크로 같은 창에서 엽니다. 합친 점수는 만들지 않습니다.
- 유산의 관계 찾아보기(`/graph/`, 서버에 만들어 두었을 때만): 유산과 설명문에 나온 인물·절·문헌, 가까운 유산의 관계를 그림과 목록으로 보고 두 항목 사이의 길을 찾습니다. 정보 패널과 유산 이름 아래의 링크로 같은 창에서 엽니다.
- 옛 지도 위치 맞춤 시험판(`/georef/`, 서버에 만들어 두었을 때만): 지금 방식과 자동 맞춤 시험판을 바꿔 보고, 화살표·오차 지도·확인 지점과 일곱 변환의 비교표를 봅니다. 기준점을 고쳐 서버에서 다시 계산하고 QGIS용 `.points` 파일로 내려받습니다. 고친 점은 저장하지 않습니다. 과거 지도 아래의 링크로 같은 창에서 엽니다.
- 옛 지도에서 읽은 땅 쓰임(`/oldmap/`, 서버에 만들어 두었을 때만): 옛 땅 쓰임, 지금의 땅, 변화를 바꿔 보고, 시 전체의 비율과 읽기가 라벨과 얼마나 같은지를 봅니다. 정보 패널과 과거 지도 아래의 링크로 같은 창에서 엽니다.
- 영어와 한국어: 처음에는 영어이고 머리글의 스위치(EN/KO)로 바꿉니다. 새로 고치지 않고 바뀌며, 고른 언어는 브라우저 저장소(`chigis.language.v1`)에 남습니다. 브라우저의 언어 설정은 보지 않습니다. 서버가 만드는 글은 요청의 `Accept-Language`에 맞춰 옵니다.
- 배경지도 선택(일반 지도 / 배경 없음)과 외부 배경지도가 끊겼을 때의 단색 대체 배경
- 상태 표시줄: 좌표, 축척 `1:N`, 가리킨 격자의 값, 좌표계, 분석 ID와 날짜(1024px 이상), 서버·분석 데이터 상태
- 정보 패널: 접고 펴는 다섯 묶음입니다. **안내**(하는 일, 쓰는 방법, 세 지표의 뜻), **유의사항**, **한계점**(분석 결과의 한계, 검증 방법과 결과(90% 범위), 기계학습 모델과 사전학습 위성 모델로 바꿔 본 결과(비교를 실행했을 때만), 과거 지도와 주소의 위치 오차), **지도 정보**(옛 지형도, 배경지도, 표고와 경사), **자료 출처**

## 분석 결과 자료

화면은 점수를 계산하지 않습니다. 백엔드의 `/api/v1/*`와 `/tiles/*`를 그대로 보입니다(형식은 [API](../docs/API.md)).

- 서버에 분석 결과가 없으면 레이어 패널에 서버의 안내문이 나오고, 배경지도는 그대로 쓸 수 있습니다. 분석 결과를 만드는 방법은 저장소 루트 `README.md`를 보세요.
- 자료의 상태(실험적 산출, 시뮬레이션 데이터)는 지도나 상태 표시줄에 늘 보입니다.
- 고른 위치와 격자 ID는 페이지 주소에 넣지 않고, 화면 코드는 콘솔에 남기지 않습니다. 다만 수면·경계 밖처럼 서버가 404로 답하면 브라우저가 스스로 요청 주소(좌표 포함)를 개발자 도구 콘솔에 적습니다.

## 준비

- Node.js `^22.22.2`, `^24.15.0` 또는 `26` 이상 (`package.json`의 `engines`)
- 백엔드를 함께 쓰려면 [uv](https://docs.astral.sh/uv/) (저장소 루트 `README.md` 참고)

```bash
cd frontend
npm ci
```

`/mnt/c` 아래(WSL)에서는 `npm ci`에 2~3분이 걸립니다. 멈춘 것이 아닙니다.

## 명령

| 명령 | 하는 일 |
|---|---|
| `npm run dev` | 개발 서버 `http://127.0.0.1:3917` |
| `npm run build` | 정적 파일을 `frontend/out`에 만듭니다 |
| `npm run lint` | ESLint |
| `npm run typecheck` | TypeScript 검사 |
| `npm run test` | 단위 시험(vitest) 1회 실행 |
| `npm run e2e` | 브라우저 시험(Playwright, 가짜 분석 자료) |
| `npm run e2e:demo` | 시연 순서 시험(Playwright, 실제 서버와 분석 결과) |

## 화면을 고치면서 보기 (개발 서버)

```bash
npm run dev
```

`http://127.0.0.1:3917`을 엽니다.

- `/api/*`와 `/tiles/*`는 `http://127.0.0.1:8000`(백엔드 기본 포트)으로 전달됩니다. 서버 상태와 분석 데이터까지 보려면 다른 터미널에서 백엔드를 먼저 실행하세요.

  ```bash
  cd backend
  uv run chigis serve
  ```

- 백엔드가 없어도 지도는 동작합니다. 이때 상태 표시줄에 "서버 연결 안 됨"과 "다시 확인" 버튼이 보입니다.
- `/mnt/c`에서는 파일 변경 알림이 오지 않아 1초 간격으로 확인(polling)합니다. 저장하고 1~2초 뒤에 반영됩니다.

## 시연 경로 (백엔드가 화면을 제공)

```bash
cd frontend
npm run build              # frontend/out 생성

cd ../backend
uv sync --locked           # 처음 한 번
uv run chigis serve        # http://127.0.0.1:8000
```

`http://127.0.0.1:8000`을 엽니다. 화면 파일을 `file://`로 직접 열면 동작하지 않습니다(`/_next/...` 절대 경로를 쓰기 때문입니다).
시연 순서와 말할 내용은 [시연 대본](../docs/DEMO_SCRIPT.md)에 있고, 시연 전에는 아래 [시연 시험](#시연-시험)으로 확인합니다.

## 환경변수

| 이름 | 뜻 | 기본값 |
|---|---|---|
| `NEXT_PUBLIC_BASEMAP_STYLE_URL` | 일반 지도의 MapLibre 스타일 주소 | `https://tiles.openfreemap.org/styles/positron` |

- **빌드할 때** 값이 코드에 들어갑니다. 바꾸면 `npm run build`를 다시 실행해야 합니다.
- Next.js는 `frontend/` 폴더의 `.env.local` 등(또는 셸 환경변수)만 읽습니다. 저장소 루트의 `.env`는 읽지 않습니다.

  ```bash
  echo 'NEXT_PUBLIC_BASEMAP_STYLE_URL=https://example.com/style.json' > .env.local   # 커밋하지 않는 파일
  ```

- 지명은 화면의 언어로 보입니다. 받은 스타일에서 지명을 쓰는 `text-field`만 한국어 화면에서는 `["coalesce", ["get","name:ko"], ["get","name"]]`, 영어 화면에서는 `["coalesce", ["get","name:en"], ["get","name:latin"], ["get","name"]]`로 바꿉니다(`src/lib/map/basemap-style.ts`). 언어를 바꿀 때 지도를 다시 만들지 않고 이 값만 고칩니다. 도로 번호 같은 다른 표기는 그대로 둡니다.
- 비밀키나 토큰은 필요 없습니다. `NEXT_PUBLIC_*` 값은 브라우저에 그대로 공개되므로 비밀을 넣으면 안 됩니다.

## 외부 배경지도가 끊겼을 때

외부 배경지도 서버(기본값은 OpenFreeMap)는 무료 서비스라 끊길 수 있습니다. 그래도 화면은 동작합니다.

1. 스타일을 8초 안에 받지 못하거나(시간 초과, HTTP 오류, 잘못된 JSON) 타일 요청이 계속 실패하면, 단색 배경(`#e9eef0`)으로 바꾸고 지도 위쪽에 안내와 "다시 시도" 버튼을 보입니다.
2. `data-map-state` 속성이 `loading` → `ready`(선택한 배경으로 표시) 또는 `fallback`(대체 배경으로 표시)으로 바뀝니다. 시험이 이 값을 기다립니다.
3. 안내는 한 번 뜨면 계속 유지되며(깜빡이지 않음), 다시 시도에 성공해야 사라집니다.

## 시험

```bash
npm run lint && npm run typecheck && npm run test
```

### 브라우저 시험(E2E)

실제 시연 경로로 검사합니다. 백엔드가 `frontend/out`을 제공하고, Playwright가 `uv run --no-sync chigis serve --port 8123`을 실행합니다.
외부 배경지도 서버에는 의존하지 않도록 배경지도 요청은 가짜 응답으로 바꿉니다.

```bash
npx playwright install chromium     # 처음 한 번
(cd ../backend && uv sync --locked) # 백엔드 환경이 없다면
npm run build                       # E2E는 frontend/out을 검사합니다
npm run e2e
```

- GPU가 없는 환경에서도 WebGL이 켜지도록 `--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist` 인자로 브라우저를 엽니다(`playwright.config.ts`).
- 8123번 포트를 씁니다. 이미 사용 중이면 시험이 시작되지 않습니다. 환경변수 `CHIGIS_E2E_PORT`로 바꿀 수 있습니다.
- 분석 화면 시험은 서버의 분석 결과에 기대지 않고, `e2e/fixtures/`의 가짜 자료(`data_status`는 `simulated`, 유산 이름은 "시험용 유산 1")를 `page.route`로 대신 돌려줍니다. 돕는 함수는 `e2e/helpers.ts`의 `serveAnalysisFixtures`, `serveNoAnalysis`입니다.
- 가짜 자료를 다시 만들 때: `cd backend && uv run python ../frontend/e2e/fixtures/generate.py`
- 시험은 지도 객체를 전역 변수로 꺼내지 않고, 화면에 보이는 글자와 `data-map-state`만으로 상태를 확인합니다.

### 시연 시험

[시연 대본](../docs/DEMO_SCRIPT.md)의 순서를 실제 서버와 실제 분석 결과로 끝까지 따라가며, 화면과 보고서의 수치를 API 응답과 견줍니다. 분석 응답을 바꾸지 않습니다.

```bash
npm run build                       # frontend/out을 검사합니다
npm run e2e:demo                    # 분석 결과(data/build)가 있어야 합니다
```

- 설정은 `playwright.demo.config.ts`, 시험은 `e2e-demo/`에 있습니다. `npm run e2e`와 섞이지 않게 시험 폴더, 포트(8132, `CHIGIS_DEMO_PORT`로 바꿈), 결과 폴더(`test-results/demo/`)를 따로 둡니다.
- 단계마다 위 도구 막대가 제자리에 있는지(화면 전체가 밀리지 않았는지)도 확인합니다. 보고서 단계는 저장한 PDF를 결과 폴더에 남깁니다.
- 첫째 시험은 실제 배경지도를 쓰므로 인터넷이 필요합니다. 둘째는 바깥 요청을 모두 막고 같은 순서를 진행합니다(`npm run e2e:demo -- -g 끊겨도`).

## 폴더 구조

```text
frontend/
├─ src/app/            layout, page, 전역 CSS(디자인 토큰), 아이콘
├─ src/components/     화면 조각(app-shell, toolbar, side-panel, layers-panel, info-panel, status-bar, map-view, basemap-notice)
│                      분석 조작·범례(analysis-*), 참고 레이어(reference-controls), 선택한 격자(cell-panel), 자료 상태(data-status)
│  ├─ cell-evidence/   점수의 근거
│  ├─ address/         주소로 찾기: 찾는 칸, 고른 주소의 카드
│  ├─ info/            "정보" 패널의 다섯 묶음
│  ├─ validation/      검증 방법과 결과
│  ├─ zone/            개발 구역: 패널, 조건 입력, 결과, 그리기 안내 띠, 지도와의 연결(zone-dock)
│  ├─ compare/         구역 비교 표
│  ├─ alternatives/    개발 대안 비교 화면(/alternatives/)
│  ├─ screen-map/      다른 화면들이 함께 쓰는 지도 틀(배경지도, 눌러 고르기, 가운데 십자)
│  ├─ histmap/         과거 지도 켜기, 불투명도, 설명
│  ├─ quality/         자료 품질과 이용 조건 화면(/quality/)
│  ├─ graph/           유산의 관계 화면(/graph/)
│  ├─ georef/          옛 지도 위치 맞춤 화면(/georef/)
│  ├─ oldmap/          옛 지도에서 읽은 땅 쓰임 화면(/oldmap/)
│  ├─ report/          보고서 문서와 지도 그림
│  └─ ui/              여러 화면이 함께 쓰는 표시 요소
├─ src/hooks/          useMediaQuery, useServerStatus, useAnalysisLayers
├─ src/lib/            순수 함수와 지도 제어
│  ├─ messages.ko.ts   화면에 보이는 문구(공통 표시 요소의 문구는 components/ui/messages.ko.ts)
│  ├─ api/             서버 요청과 응답 형식 확인
│  ├─ i18n/            화면의 언어, 두 언어의 문구 묶기
│  ├─ address/, alternatives/, cell-evidence/, embedding/, georef/, graph/, oldmap/, zone/, compare/, histmap/, info/, quality/, report/   각 화면의 계산과 문구. 구역 저장소는 zone/store.ts, 그리기는 zone/draw-controller.ts, 구역 파일은 zone/geojson/
│  ├─ store.ts, selection.ts(격자 선택), meta-loader.ts(분석 정보), analysis-view.ts, metrics.ts, format.ts 외
│  └─ map/             basemap-style, controller(지도 생명주기), overlays(지도에 그림 더하기), analysis-layers·layer-specs·expressions·patterns·cursor, pmtiles 외
├─ src/test-utils/     시험 보조(가짜 maplibre, matchMedia, fetch, API 자료)
├─ e2e/                Playwright 시험
├─ e2e-demo/           시연 순서 시험(실제 서버와 분석 결과)
└─ out/                npm run build 결과(커밋하지 않음)
```

## 알아 둘 점

- **글꼴**: IBM Plex Sans KR(400·500·600)을 패키지(`@fontsource`)에서 직접 제공하며 외부 글꼴 서버를 쓰지 않습니다. 글꼴은 글자 범위별 조각으로 나뉘어 있어서, 지도 지명이 제대로 나오도록 한글 조각(약 1MB)을 지도를 만들 때 함께 받습니다. 한 번 받으면 브라우저가 캐시합니다.
- **빌드 크기**: `frontend/out`은 약 15MB이며 대부분 글꼴 조각(woff2와 woff)입니다. 브라우저는 필요한 조각만 받습니다.
- **MapLibre 6 워커**: 번들 안에서는 워커 주소를 스스로 찾지 못하므로 `src/components/map-view.tsx`에서 `setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString())`을 지도 생성 전에 실행합니다. 지우면 지도가 뜨지 않습니다.
- **패키지를 추가할 때**: 공개된 지 7일이 지난 버전만 쓰도록 `npm install --save-exact --before=<오늘에서 7일 전 날짜> <패키지>`로 설치합니다.
- **그리기 도구**: Terra Draw는 처음 그릴 때 받습니다(`src/lib/zone/draw-engine.ts`). 그리거나 고치는 동안에만 만들고 끝나면 없앱니다. 저장한 구역은 우리 레이어가 그립니다. 그리는 동안에는 지도를 눌러도 격자를 고르지 않습니다.
- **보고서의 지도 그림**: 보고서 화면이 보이지 않는 지도를 그려 PNG로 바꿉니다(`src/components/report/render-map-image.ts`). 위험도 색이 빠진 그림은 싣지 않고 이유를 적습니다. 인쇄 단추는 그림이 정해진 뒤에 켜집니다.
- **축척**: `1:N`의 N은 화면 픽셀 0.28mm 기준으로 계산한 값이며, 인쇄 축척과 다를 수 있습니다.
- **지도에 그림 더하기**: 배경지도를 바꾸면 스타일이 통째로 바뀌어 더한 레이어가 사라집니다. `registerMapOverlay`(`src/lib/map/overlays.ts`)로 등록하면 스타일이 준비될 때마다 다시 그립니다. 배경지도 바로 위, 분석 결과 아래에 깔 그림(과거 지도)은 `registerBackdropOverlay`로 등록합니다. 격자 선택은 `selectCell`(`src/lib/selection.ts`), 지도 옮기기는 `requestBounds`, 선택 끄기는 `setCellSelectionEnabled`(둘 다 `useMapStore`)를 씁니다.
