import { describe, expect, it } from "vitest";
import type { PolygonGeometry } from "@/lib/api";
import { measurePolygon, rectangleAround } from "@/lib/zone/geometry";
import {
  MAX_VERTICES,
  cleanRing,
  exceedsAreaLimit,
  findShapeProblem,
  isSelfIntersecting,
  removeVertexNear,
  simplifyRing,
  type Position,
} from "@/lib/zone/shape";

/** 지어낸 위치. 1칸은 약 100m */
const at = (x: number, y: number): Position => [129.2 + x * 0.0011, 35.85 + y * 0.0009];
const ring = (...points: [number, number][]): Position[] => {
  const closed = points.map(([x, y]) => at(x, y));
  return [...closed, closed[0]!];
};
const polygon = (points: readonly Position[]): PolygonGeometry => ({ type: "Polygon", coordinates: [[...points]] });
const center = { lon: 129.2, lat: 35.85 };

describe("cleanRing: 고리 다듬기", () => {
  it("잇따른 같은 점을 지우고 닫는다(자유형은 시작점을 네 번 넣는다)", () => {
    const a = at(0, 0);
    const b = at(1, 0);
    const c = at(1, 1);

    expect(cleanRing([a, a, a, a, b, b, c, a])).toEqual([a, b, c, a]);
  });

  it("끝점이 첫 점과 다르면 닫는다", () => {
    expect(cleanRing([at(0, 0), at(1, 0), at(1, 1)])).toEqual(ring([0, 0], [1, 0], [1, 1]));
  });

  it("좌표를 소수 8자리로 맞춘다(그리기 도구는 9자리까지만 받는다)", () => {
    const [first] = cleanRing([[129.123456789012, 35.987654321098], at(1, 0), at(1, 1)]);

    expect(first).toEqual([129.12345679, 35.98765432]);
  });
});

describe("isSelfIntersecting: 선이 서로 만나는지(서버처럼 닿기만 해도 만난 것)", () => {
  it.each([
    ["사각형", ring([0, 0], [1, 0], [1, 1], [0, 1])],
    ["오목한 ㄴ자", ring([0, 0], [2, 0], [2, 1], [1, 1], [1, 2], [0, 2])],
    ["변 가운데에 점이 있는 곧은 변", ring([0, 0], [1, 0], [2, 0], [2, 1], [0, 1])],
  ])("%s는 아니다", (_, shape) => {
    expect(isSelfIntersecting(shape)).toBe(false);
  });

  it.each([
    ["나비 모양", ring([0, 0], [2, 2], [2, 0], [0, 2])],
    ["한 꼭짓점에서 두 번 만남", ring([0, 0], [1, 1], [2, 0], [2, 2], [1, 1], [0, 2])],
    ["꼭짓점이 다른 변에 닿음", ring([0, 0], [2, 0], [2, 2], [1, 0], [0, 2])],
    ["되돌아가는 뾰족한 선", ring([0, 0], [2, 0], [1, 0], [1, 1])],
    ["겹치는 변", ring([0, 0], [2, 0], [2, 1], [1, 0], [0.5, 0], [0, 1])],
  ])("%s은 만난다", (_, shape) => {
    expect(isSelfIntersecting(shape)).toBe(true);
  });
});

/** 지어낸 원: 꼭짓점 count개, 반지름 약 1km */
function circle(count: number): Position[] {
  const points = Array.from({ length: count }, (_, index): Position => {
    const angle = (2 * Math.PI * index) / count;
    return [129.2 + 0.011 * Math.cos(angle), 35.85 + 0.009 * Math.sin(angle)];
  });
  return [...points, points[0]!];
}

describe("simplifyRing: 꼭짓점 줄이기", () => {
  it("넘지 않으면 그대로 둔다", () => {
    const small = circle(100);

    expect(simplifyRing(small, MAX_VERTICES)).toEqual(small);
  });

  it("5,000개는 2,000개 이하로 줄이고 모양과 면적은 거의 같다", () => {
    const big = circle(5000);
    const simplified = simplifyRing(big, MAX_VERTICES);

    expect(simplified.length - 1).toBeLessThanOrEqual(MAX_VERTICES);
    expect(simplified.length - 1).toBeGreaterThan(3);
    expect(simplified.at(-1)).toEqual(simplified[0]);
    const before = measurePolygon(polygon(big)).areaM2;
    const after = measurePolygon(polygon(simplified)).areaM2;
    expect(Math.abs(after - before) / before).toBeLessThan(0.005);
    expect(isSelfIntersecting(simplified)).toBe(false);
  });
});

describe("findShapeProblem: 만들 수 없는 모양", () => {
  it("보통의 구역은 문제가 없다", () => {
    expect(findShapeProblem(polygon(ring([0, 0], [3, 0], [3, 2], [0, 2])))).toBeNull();
  });

  it.each([
    ["선이 만남", polygon(ring([0, 0], [2, 2], [2, 0], [0, 2])), "crossing"],
    ["100㎡보다 작음", rectangleAround(center, 5, 5), "tooSmall"],
    ["점이 둘뿐", polygon(cleanRing([at(0, 0), at(1, 0), at(1, 0)])), "tooSmall"],
    ["100㎢보다 넓음", rectangleAround(center, 11_000, 11_000), "tooLarge"],
  ])("%s", (_, geometry, problem) => {
    expect(findShapeProblem(geometry)).toBe(problem);
  });

  it("꼭짓점이 2,000개를 넘으면 알린다", () => {
    expect(findShapeProblem(polygon(circle(2001)))).toBe("tooManyVertices");
    expect(findShapeProblem(polygon(circle(2000)))).toBeNull();
  });

  it("상한의 99.95%를 넘으면 너무 넓다고 본다(서버의 투영 면적이 화면 값보다 클 수 있다)", () => {
    expect(findShapeProblem(rectangleAround(center, 10_000, 9_990))).toBeNull();
    expect(findShapeProblem(rectangleAround(center, 10_000, 10_000))).toBe("tooLarge");
    expect(exceedsAreaLimit(99_950_000)).toBe(false);
    expect(exceedsAreaLimit(99_950_001)).toBe(true);
  });
});

describe("removeVertexNear: 누른 자리의 꼭짓점 지우기", () => {
  /** 지어낸 화면 좌표: 1칸(at의 1)이 100px */
  const project = ([lon, lat]: Position) => ({ x: ((lon - 129.2) / 0.0011) * 100, y: ((lat - 35.85) / 0.0009) * 100 });
  const square = ring([0, 0], [2, 0], [2, 2], [1, 2], [0, 2]);

  it("가까운 꼭짓점 하나를 지우고 고리를 닫는다(첫 꼭짓점도)", () => {
    expect(removeVertexNear(square, { x: 104, y: 196 }, project, 14)).toEqual({
      ring: ring([0, 0], [2, 0], [2, 2], [0, 2]),
    });
    expect(removeVertexNear(square, { x: 3, y: -3 }, project, 14)).toEqual({
      ring: ring([2, 0], [2, 2], [1, 2], [0, 2]),
    });
  });

  it("꼭짓점에서 떨어진 곳을 누르면 아무것도 하지 않는다", () => {
    expect(removeVertexNear(square, { x: 100, y: 100 }, project, 14)).toBe("miss");
    expect(removeVertexNear(square, { x: 116, y: 200 }, project, 14)).toBe("miss");
  });

  it("꼭짓점이 셋이면 지우지 않는다", () => {
    expect(removeVertexNear(ring([0, 0], [2, 0], [2, 2]), { x: 0, y: 0 }, project, 14)).toBe("keepThree");
  });

  it("지우면 선이 만나게 되는 꼭짓점은 지우지 않는다", () => {
    // 아래에서 파고든 홈이 위의 튀어나온 부분까지 올라와 있어, 꼭대기를 지우면 새 변이 홈을 가로지른다.
    const notched = ring([0, 0], [2, 2.5], [4, 0], [4, 2], [2, 3], [0, 2]);
    expect(isSelfIntersecting(notched)).toBe(false);

    expect(removeVertexNear(notched, project(at(2, 3)), project, 14)).toBe("crossing");
  });
});
