/** 과거 지도의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다. */
import type { Shape } from "@/lib/i18n/localized";
import { messagesEn } from "@/lib/messages.en";
import type { historyKo } from "./messages.ko";

export const historyEn: Shape<typeof historyKo> = {
  legend: "Historical map",
  about: [
    "Historical material for looking at and comparing past terrain and surroundings. The margins of all four sheets name the Government-General of Korea as the copyright holder and the Japanese Land Survey Department as the printer and publisher.",
    "Showing this map does not mean support for the colonial authorities or their policies.",
    "It is for overlaying on the screen and for research reference. It does not replace today's official survey data, and it is not used as proof that a site exists.",
  ],
  mapName: (years: string, name: string) => `${name}, revised ${years}`,
  opacity: messagesEn.analysis.opacity,
  opacityName: "Historical map opacity",
  opacityValue: messagesEn.analysis.opacityValue,
  coverage: (median: string, max: string, covered: string) =>
    `Positions are typically off by ${median} (at most ${max}), and the map covers ${covered} of the analyzed land.`,
  hidesResults: `Analysis results hide the historical map. To see it better, lower ‘${messagesEn.analysis.opacity}’ in ‘${messagesEn.analysis.legend}’ or choose ‘${messagesEn.analysis.options.none}’. With the historical map on, analysis colors look slightly different from the legend, so click a cell to check its class.`,
  tooFar: "The historical map is not visible at this scale. Zoom in.",
  tileError: "Part of the historical map could not be loaded.",
  tileRetry: "Try again",
  tileRetryName: "Try again: historical map",
  /** 도엽 이름은 원래 이름(한국어, 한자)으로 적는다. 화면에서는 `lang="ko"`로 감싼다. */
  sheet: (nameKo: string, name: string) => `${nameKo} (${name})`,
  sheetYears: (surveyed: number, revised: number, issued?: string) =>
    issued === undefined
      ? `surveyed ${surveyed}, revised ${revised}`
      : `surveyed ${surveyed}, revised ${revised}, published ${issued}`,
  original: "View original",
  source: "Source",
  license: "Terms of use",
  retrieved: "Retrieved",
  loadFailed: "Could not load the historical map.",
  retry: "Try again",
  retryName: "Try again: historical map information",
};
