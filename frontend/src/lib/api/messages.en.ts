/** 서버 통신 오류 문장의 영어. 좌표나 격자 ID를 넣지 않는다. */
import type { Shape } from "@/lib/i18n/localized";
import type { apiKo } from "./messages.ko";

export const apiEn: Shape<typeof apiKo> = {
  network: "Could not reach the server. Check that the server is running, then try again.",
  timeout: "The server took too long to answer, so we stopped waiting. If it was asleep, it takes about 1 minute to start. Try again in a moment.",
  server: "The server could not handle the request. Try again in a moment.",
  format:
    "The server's answer was not in the expected form, so it is not shown. Reload the page. If it happens again, check the server and screen versions.",
};
