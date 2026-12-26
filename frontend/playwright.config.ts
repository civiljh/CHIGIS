import { defineConfig, devices } from "@playwright/test";

// 여러 작업이 함께 E2E를 돌릴 때 부딪히지 않게 바꿀 수 있다.
const PORT = Number(process.env["CHIGIS_E2E_PORT"] ?? 8123);
const ORIGIN = `http://127.0.0.1:${PORT}`;

/** 저장해 둔 언어를 한국어로 두고 시작한다. 화면의 처음 언어는 영어이고, 이 시험들은 한국어 화면을 본다. */
export const koreanStorage = (origin: string) => ({
  cookies: [],
  origins: [{ origin, localStorage: [{ name: "chigis.language.v1", value: "ko" }] }],
});

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  // 백엔드 하나를 함께 쓰고, GPU 없는 환경에서는 지도 그리기가 느리므로 차례로 실행한다.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: ORIGIN,
    storageState: koreanStorage(ORIGIN),
    viewport: { width: 1440, height: 900 },
    locale: "ko-KR",
    launchOptions: {
      // GPU가 없는 환경에서 WebGL을 켠다.
      args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
    },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  // 실제 시연 경로: 백엔드가 frontend/out을 제공한다. 먼저 `npm run build`와 `uv sync`(backend 폴더)가 필요하다.
  webServer: {
    command: `uv run --no-sync chigis serve --port ${PORT}`,
    cwd: "../backend",
    url: `${ORIGIN}/api/v1/health`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
