import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { RelationDiagram } from "@/components/graph/diagram";
import type { Diagram, DiagramRow, LineKind } from "@/lib/graph/diagram";

const row = (n: number, line: LineKind): DiagramRow => ({
  node: { id: String(n), kind: "heritage", name: `시험용 줄 ${n}` },
  line,
  measure: null,
});

const column = (heading: string) => ({ heading: (count: string) => `${heading} ${count}`, empty: "없음" });

const legend = () =>
  within(screen.getByRole("list", { name: "그림 읽는 법" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);

describe("관계 그림의 범례", () => {
  it("지금 그린 선만 적고, 접어 둔 줄을 펴면 그 선도 적는다", async () => {
    // 처음 12줄은 겹침, 13번째 줄만 500m 안이다.
    const diagram: Diagram = {
      left: [],
      right: [...Array.from({ length: 12 }, (_, at) => row(at + 1, "shared")), row(13, "near")],
      faint: [],
      hasContainment: false,
    };
    render(
      <RelationDiagram
        diagram={diagram}
        center={{ id: "0", kind: "heritage", name: "시험용 가운데" }}
        left={column("이름")}
        right={column("유산")}
      />,
    );
    expect(legend()).toEqual(["굵은 실선: 구역이 겹치거나 한쪽 안에 있음"]);

    await userEvent.setup().click(screen.getByRole("button", { name: "나머지 1개 더 보기" }));
    expect(legend()).toEqual(["굵은 실선: 구역이 겹치거나 한쪽 안에 있음", "점선: 500m 안"]);
  });
});
