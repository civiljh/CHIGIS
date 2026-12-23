# ADR-0001 · 기술 스택과 실행 구조

- 상태: 승인 (2026-12-18, Opus)
- 관련: 기획서 §9, 개발 규칙 §13

## 배경 (2026-12-18에 직접 확인한 사실)

- 개발 PC에 Docker, PostgreSQL/PostGIS, GDAL 명령행 도구, `make`가 없다. Node 26, Python 3.12·3.13·3.14, `uv`는 있다.
- 필요한 Python 공간 라이브러리는 3.12~3.14 모두 설치용 바이너리가 제공된다.
- 경주시 100m 격자는 약 13만 개다. 벡터 타일(PMTiles, z8–13)로 12.8MB, 일반 GeoJSON으로는 40.7MB였다.
- 이 타일을 Next.js + MapLibre 화면에서 소프트웨어 렌더링으로 열었을 때 약 2초 만에 표시됐다. 외부 접속을 모두 막아도 격자는 정상 표시됐다. 값은 검증용 잡음이었고 저장소에는 남기지 않았다.
- 프로젝트가 있는 `/mnt/c`는 Linux 디스크보다 느리다: `npm ci` 108초 대 9초, `next build` 23초 대 6초, `tsc` 5.9초 대 1.1초.

## 결정

1. **화면**: Next.js 16 + React 19 + TypeScript 6.0 + Tailwind 4 + MapLibre GL JS 6 + Terra Draw + Zustand. `output: "export"`로 정적 파일을 만든다.
2. **서버**: Python 3.13 + FastAPI. 패키지와 가상환경은 `uv`로 관리한다.
3. **저장**: PostGIS 대신 버전이 기록된 파일을 쓴다. API와 분석 코드는 저장 방식을 모르도록 읽기 계층을 분리해 PostGIS로 옮길 수 있게 한다.
4. **시연 실행**: FastAPI 프로세스 하나가 화면, 타일, API를 모두 제공한다. Docker 없이 실행되는 이 경로를 보장 경로로 삼는다.
5. **버전 고정**: 새로 추가하는 패키지는 배포 후 7일이 지난 버전을 쓰고 잠금 파일을 커밋한다.

## 검토한 대안

| 대안 | 채택하지 않은 이유 |
|---|---|
| PostGIS + Docker Compose | 이 PC에서 실행해 확인할 수 없다. 13만 행은 메모리에서 충분히 처리된다 |
| Vite + React | 더 가볍지만 기획서의 우선 후보는 Next.js이고, 검증 결과 문제가 없었다 |
| 서버에서 색칠한 이미지 타일 | 유형 필터·연속/단계 전환·마우스 값 표시마다 이미지를 새로 만들어야 한다 |
| 전체 격자 GeoJSON | 첫 화면에서 40MB를 받아야 한다 |

## 구현할 때 지킬 점 (검증 중 실제로 겪은 문제)

- MapLibre 6는 Next.js 번들 안에서 워커 주소를 스스로 찾지 못해 지도가 뜨지 않는다. 지도 생성 전에 다음을 실행한다.
  `setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString())`
- MapLibre 6는 기본 내보내기가 없다. `import { Map } from "maplibre-gl"`처럼 이름으로 가져온다.
- TypeScript는 6.0.x로 고정한다. 7.x는 `eslint-config-next`의 허용 범위(6.1 미만)를 벗어나 설치가 실패한다.
- `/mnt/c`에서는 파일 변경 감지가 되지 않으므로 개발 서버는 폴링 방식을 쓴다.

## 결과

- 설치가 단순하고 시연에 네트워크나 데이터베이스가 필요 없다.
- 동시 편집, 사용자별 저장, 대용량 공간 검색은 지원하지 않는다. 필요해지면 저장 계층을 PostGIS로 교체한다.
- Docker 구성은 실제로 실행해 확인할 수 있을 때 추가한다. 그 전까지 문서에 "미실행"으로 표시한다.
