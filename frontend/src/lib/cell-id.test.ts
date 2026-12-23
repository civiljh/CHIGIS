import { describe, expect, it } from "vitest";
import { cellIdOf } from "@/lib/cell-id";

describe("cellIdOf", () => {
  it("타일의 e·n(왼쪽 아래 좌표 ÷ 100)으로 격자 ID를 만든다", () => {
    expect(cellIdOf({ e: 11552, n: 17611, risk: 87 })).toBe("100m_E1155200_N1761100");
  });

  it.each([
    ["값이 없으면", { e: 11552 }],
    ["정수가 아니면", { e: 11552.5, n: 17611 }],
    ["숫자가 아니면", { e: "11552", n: 17611 }],
  ])("%s 만들지 않는다", (_name, properties) => {
    expect(cellIdOf(properties)).toBeNull();
  });

  it("속성 자체가 없어도 만들지 않는다", () => {
    expect(cellIdOf(undefined)).toBeNull();
  });
});
