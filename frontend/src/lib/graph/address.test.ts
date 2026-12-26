import { describe, expect, it } from "vitest";
import { graphPage, readAddress, writeAddress } from "@/lib/graph/address";

describe("주소", () => {
  it("한글, 쌍점, 빈칸이 있는 ID를 쓰고 다시 읽는다", () => {
    const hash = writeAddress("person:고려 시험왕", "temple:가온사");
    expect(hash.startsWith("#id=")).toBe(true);
    expect(hash).not.toContain(" ");
    expect(readAddress(hash)).toEqual({ id: "person:고려 시험왕", to: "temple:가온사" });
    expect(readAddress(writeAddress("00000000000000001"))).toEqual({ id: "00000000000000001", to: null });
  });

  it("손으로 붙여 넣은 주소도 읽는다", () => {
    expect(readAddress("#id=person:가온왕&to=text:시험용%20기록")).toEqual({
      id: "person:가온왕",
      to: "text:시험용 기록",
    });
  });

  it("id가 없거나 비면 아무것도 고르지 않은 것이고 to만으로는 고르지 않는다", () => {
    for (const hash of ["", "#", "#id=", "#to=person:가온왕", "#section"]) {
      expect(readAddress(hash)).toEqual({ id: null, to: null });
    }
    expect(readAddress("#id=1&to=")).toEqual({ id: "1", to: null });
  });

  it("다른 화면에서 여는 주소는 /graph/ 아래다", () => {
    expect(graphPage("00000000000000001")).toBe("/graph/#id=00000000000000001");
  });
});
