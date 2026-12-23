import { describe, expect, it } from "vitest";
import { findSource } from "@/lib/cell-evidence/sources";
import { makeMeta } from "@/test-utils/api-fixtures";

describe("findSource", () => {
  const { sources } = makeMeta();

  it("자료 번호로 분석에 쓴 자료를 찾는다", () => {
    expect(findSource(sources, "test_dem")).toMatchObject({ title: "시험용 표고", attribution: ["시험용 출처 표기"] });
  });

  it("목록에 없으면 서버처럼 번호를 제목으로 두고 출처 문구와 날짜는 비운다", () => {
    expect(findSource(sources, "unknown_set")).toEqual({
      dataset_id: "unknown_set",
      title: "unknown_set",
      attribution: [],
      retrieved_at: null,
    });
  });
});
