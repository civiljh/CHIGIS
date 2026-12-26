import { defineConfig } from "@playwright/test";
import base, { koreanStorage } from "./playwright.config";

// 시연 순서를 실제 서버와 실제 분석 결과로 확인한다(QA-001). 가짜 응답을 쓰는 `npm run e2e`와
// 섞이지 않게 시험 폴더, 포트, 결과 폴더를 따로 둔다.
// 먼저 `npm run build`(frontend)와, backend 폴더의 `uv sync`, 분석 결과(data/build)가 필요하다.
// 없으면 시험을 시작할 때 무엇을 해야 하는지 알리고 실패한다(e2e-demo/preflight.ts).
const PORT = Number(process.env["CHIGIS_DEMO_PORT"] ?? 8132);
const ORIGIN = `http://127.0.0.1:${PORT}`;

export default defineConfig({
  ...base,
  testDir: "e2e-demo",
  outputDir: "test-results/demo",
  globalSetup: "./e2e-demo/preflight.ts",
  // 지도를 그리고 시연 순서를 끝까지 따라가므로 한 시험이 길다.
  timeout: 240_000,
  // 저장 상태는 주소(origin)마다라서 이 설정의 주소로 다시 넣는다.
  use: { ...base.use, baseURL: ORIGIN, storageState: koreanStorage(ORIGIN) },
  // `defineConfig(base, …)`는 webServer를 합치므로 객체 전개로 통째로 바꾼다.
  webServer: {
    command: `uv run --no-sync chigis serve --port ${PORT}`,
    cwd: "../backend",
    url: `${ORIGIN}/api/v1/health`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
