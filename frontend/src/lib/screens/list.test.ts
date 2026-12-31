import { describe, expect, it } from "vitest";
import { georefEn } from "@/lib/georef/messages.en";
import { georefKo } from "@/lib/georef/messages.ko";
import { graphEn } from "@/lib/graph/messages.en";
import { graphKo } from "@/lib/graph/messages.ko";
import { setLanguage, type Language } from "@/lib/i18n/language";
import { oldmapEn } from "@/lib/oldmap/messages.en";
import { oldmapKo } from "@/lib/oldmap/messages.ko";
import { qualityEn } from "@/lib/quality/messages.en";
import { qualityKo } from "@/lib/quality/messages.ko";
import { SCREENS } from "./list";

const HANGUL = /[가-힣ㄱ-ㅎㅏ-ㅣ]/;

/** 그 언어로 읽은 [주소, 기능, 이름, 설명] */
function rows(language: Language) {
  setLanguage(language);
  return SCREENS.map(({ href, feature, text }) => [href, feature, text.name, text.description]);
}

const KOREAN = [
  ["/alternatives/", null, "개발 대안 비교", "구역과 조건을 묶은 대안을 나란히 봅니다."],
  ["/timeline/", "timeline", "연도별 변화", "그해까지 지정된 유산으로 다시 계산한 지수를 봅니다."],
  ["/literature/", "literature", "문헌 찾기", "논문과 옛 기록에서 근거 문장과 쪽을 찾습니다."],
  ["/graph/", "graph", "유산의 관계 찾아보기", "인물, 절, 문헌과 유산의 이어짐을 봅니다."],
  ["/oldmap/", "oldmap", "옛 지도에서 읽은 땅 쓰임", "1936년 지도와 지금의 땅을 견줍니다."],
  ["/georef/", "georef", "옛 지도 위치 맞춤 (시험판)", "옛 지도를 맞추는 방법과 오차를 봅니다."],
  ["/laws/", "laws", "법령과 규제 구역", "근거 법령이 바뀌었는지와 보존지역 범위를 봅니다."],
  ["/workflow/", "workflow", "검토 업무", "담당자, 의견, 승인과 기록을 다룹니다."],
  ["/runs/", "runs", "분석 기록", "언제 어떤 자료로 계산했는지 봅니다."],
  ["/quality/", null, "자료 품질과 이용 조건", "자료마다 출처, 검사 결과, 이용 조건을 봅니다."],
];

const ENGLISH = [
  ["/alternatives/", null, "Compare alternatives", "See groups of zones and their conditions side by side."],
  ["/timeline/", "timeline", "Change by year", "See the index recalculated with heritage designated up to each year."],
  ["/literature/", "literature", "Search the literature", "Find supporting sentences and pages in papers and old records."],
  ["/graph/", "graph", "Explore heritage connections", "Follow links between heritage, people, temples and texts."],
  ["/oldmap/", "oldmap", "Land use read from the 1936 map", "Compare the 1936 map with the land today."],
  ["/georef/", "georef", "Align the old map (trial)", "See the alignment methods and their errors."],
  ["/laws/", "laws", "Laws and regulated areas", "See whether the laws have changed and where preservation areas may lie."],
  ["/workflow/", "workflow", "Review work", "Handle assignees, comments, approvals and records."],
  ["/runs/", "runs", "Analysis runs", "See when and with what data the index was calculated."],
  ["/quality/", null, "Data quality and terms of use", "See the source, checks and terms of each dataset."],
];

describe("화면 목록", () => {
  it("지시서의 순서대로 주소, 기능, 두 언어의 이름과 설명이 있다", () => {
    expect(rows("ko")).toEqual(KOREAN);
    expect(rows("en")).toEqual(ENGLISH);
  });

  it("주소가 서로 다르고 끝에 /가 있으며 두 언어의 글이 모두 있다", () => {
    const hrefs = SCREENS.map(({ href }) => href);
    expect(new Set(hrefs).size).toBe(hrefs.length);
    for (const href of hrefs) expect(href).toMatch(/^\/[a-z]+\/$/);
    for (const language of ["ko", "en"] as const) {
      const names = rows(language).map(([, , name]) => name);
      expect(new Set(names).size).toBe(names.length);
      for (const [, , name, description] of rows(language)) {
        for (const text of [name!, description!]) {
          expect(text.trim()).toBe(text);
          expect(text).not.toBe("");
          if (language === "en") expect(text).not.toMatch(HANGUL);
        }
      }
    }
  });

  it.each([
    ["/graph/", graphKo.title, graphEn.title],
    ["/oldmap/", oldmapKo.title, oldmapEn.title],
    ["/georef/", georefKo.title, georefEn.title],
    ["/quality/", qualityKo.title, qualityEn.title],
  ])("이미 있는 화면(%s)의 이름은 그 화면의 제목과 같다", (href, korean, english) => {
    const item = SCREENS.find((screen) => screen.href === href)!;
    setLanguage("ko");
    expect(item.text.name).toBe(korean);
    setLanguage("en");
    expect(item.text.name).toBe(english);
  });
});
