/**
 * 위성 임베딩 비교 묶음의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다.
 * 방법 이름, 채택 기준, 결과 문장, 주의할 점은 서버의 글을 그대로 보인다.
 */
import type { Shape } from "@/lib/i18n/localized";
import { plural } from "@/lib/zone/plural";
import type { embeddingKo } from "./messages.ko";

export const embeddingEn: Shape<typeof embeddingKo> = {
  title: "What if we used a pretrained satellite model?",
  summary: {
    unmet: "It did not meet the preset rule, so the index is unchanged.",
    met: "It met the rule but is not used in the official index.",
  },
  loading: "Loading.",
  failed: "Could not load the comparison.",
  retryName: "Try again: pretrained satellite model results",
  otherAnalysis: (id: string) => `This comparison was made with a different analysis (${id}).`,
  replaced: (year: string, resolution: string, sites: string) =>
    `We replaced environmental similarity with a classifier trained on Google's AlphaEarth satellite embedding (${year}, ${resolution}) using the locations of ${sites} designated heritage ${plural(sites, "site", "sites")}, and compared it with the current method using the same spatial block validation.`,
  shareMeaning: "A share is the part of the hidden heritage that fell in that area. It is not a probability.",
  methods: "Methods compared",
  scope: (buffer: string) =>
    `The two tables below show the results calculated after also leaving out heritage within ${buffer} of the hidden heritage.`,
  noTables: (buffer: string) =>
    `There are no results calculated after also leaving out heritage within ${buffer} of the hidden heritage, so the tables cannot be shown.`,
  kind: { legend: "Score shown in the tables", full: "Full index", environment_only: "Environment-only score" },
  method: "Method",
  reference: " (for reference)",
  source: {
    heading: "Data source and license",
    license: (license: string) => `License: ${license}`,
    link: "Distribution page",
  },
};
