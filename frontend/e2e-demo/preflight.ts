/**
 * 시연 시험을 시작하기 전에 확인한다(Playwright가 서버를 띄운 뒤에 부른다). 화면 빌드나 분석 결과가 없으면
 * 건너뛰지 않고, 무엇을 실행해야 하는지 알리며 실패한다. 화면 폴더와 자료 폴더는 환경변수나 .env로
 * 바꿀 수 있으므로 파일 경로가 아니라 서버의 답으로 확인한다.
 */
import type { FullConfig } from "@playwright/test";

const NO_SCREEN = [
  "화면 빌드(frontend/out)가 없습니다.",
  "  frontend 폴더에서 `npm ci`(처음 한 번)와 `npm run build`를 실행하세요.",
].join("\n");

const NO_ANALYSIS = [
  "분석 결과가 없습니다.",
  "  backend 폴더에서 `uv sync --locked`, `uv run chigis fetch`, `uv run chigis build`를 차례로 실행하세요.",
  "  다른 폴더의 결과를 쓰려면 환경변수 CHIGIS_DATA_DIR로 자료 폴더를 지정하세요.",
].join("\n");

async function serverMessage(response: Response): Promise<string> {
  const body = (await response.json().catch(() => null)) as { error?: { message?: string } } | null;
  return body?.error?.message ?? `HTTP ${response.status}`;
}

export default async function preflight(config: FullConfig): Promise<void> {
  const baseURL = config.projects[0]?.use.baseURL;
  if (!baseURL) throw new Error("시연 시험의 서버 주소(baseURL)가 없습니다. playwright.demo.config.ts를 확인하세요.");

  const problems: string[] = [];
  const screen = await fetch(new URL("/", baseURL));
  if (!screen.ok) problems.push(NO_SCREEN);

  const health = (await (await fetch(new URL("/api/v1/health", baseURL))).json()) as { data_ready?: unknown };
  if (health.data_ready !== true) {
    problems.push(NO_ANALYSIS);
  } else {
    // manifest만 있고 파일이 어긋나면 health는 준비됐다고 해도 분석 정보는 받지 못한다.
    const meta = await fetch(new URL("/api/v1/meta", baseURL));
    if (!meta.ok) problems.push(`${NO_ANALYSIS}\n  서버의 답: ${await serverMessage(meta)}`);
  }

  if (problems.length > 0) throw new Error(`시연 시험을 시작할 수 없습니다.\n- ${problems.join("\n- ")}`);
}
