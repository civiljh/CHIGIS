import { describe, expect, it } from "vitest";
import { messagesKo as messages } from "@/lib/messages.ko";
import {
  checkStatusKo as CHECK_STATUS_LABELS,
  dataStatusKo as DATA_STATUS_LABELS,
  developmentTypeKo as DEVELOPMENT_TYPE_LABELS,
  zoneKindKo as ZONE_KIND_LABELS,
  zoneKo as zoneMessages,
} from "@/lib/zone/messages.ko";

/** 함수로 만드는 문구는 예시 값을 넣어 모은다. */
function collect(value: unknown, path: string): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") return collect((value as (...args: string[]) => string)("1", "2"), path);
  if (typeof value === "object" && value !== null) {
    return Object.entries(value).flatMap(([key, item]) => collect(item, `${path}.${key}`));
  }
  return [];
}

const strings = collect(
  { zoneMessages, CHECK_STATUS_LABELS, DATA_STATUS_LABELS, DEVELOPMENT_TYPE_LABELS, ZONE_KIND_LABELS },
  "messages",
);

describe("개발 구역 화면의 문구", () => {
  it("자료 상태의 이름은 지도 화면과 한 벌을 쓴다", () => {
    expect(DATA_STATUS_LABELS).toBe(messages.analysis.dataStatus);
  });

  it("비어 있거나 앞뒤 공백이 없다", () => {
    expect(strings.length).toBeGreaterThan(100);
    for (const [path, text] of strings) {
      expect(text.trim(), path).not.toBe("");
      expect(text, path).toBe(text.trim());
    }
  });

  it("판단으로 읽히는 말(허가, 적합, 안전)을 쓰지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/허가|적합|안전/);
  });

  it("점수를 확률이나 정확도로 부르지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/확률|정확도/);
  });

  it("개발 용어, 이모지, '준비 중'을 쓰지 않는다", () => {
    for (const [path, text] of strings) {
      // 형식 이름 GeoJSON과 확장자 .json은 QGIS의 내보내기 창에 그대로 나오는 이름이라 허용한다.
      expect(text, path).not.toMatch(/\bAPI\b|(?<!Geo|\.)JSON|\bnull\b|undefined/i);
      expect(text, path).not.toMatch(/[\p{Emoji_Presentation}\u{FE0F}]/u);
      expect(text, path).not.toMatch(/준비 중|곧 제공/);
    }
  });
});
