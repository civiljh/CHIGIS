/**
 * 지도에서 그리거나 고친 구역의 모양을 다듬고 확인한다. 서버가 거절할 모양은 만들기 전에 알린다.
 * 서버는 선이 서로 닿기만 해도 거절하고, 꼭짓점은 2,000개, 넓이는 투영한 면적으로 100㎡–100㎢까지다.
 */
import type { PolygonGeometry } from "@/lib/api";
import { measurePolygon, roundCoordinate } from "./geometry";

export type Position = readonly [lon: number, lat: number];

export const MAX_VERTICES = 2000;
export const MIN_AREA_M2 = 100;
export const MAX_AREA_M2 = 100_000_000; // 100㎢
/** 화면 계산은 서버의 투영 면적과 조금(0.03% 안) 다르다. 상한 바로 아래에서 막아 서버가 거절하지 않게 한다. */
const AREA_LIMIT_RATIO = 0.9995;

export type ShapeProblem = "crossing" | "tooSmall" | "tooLarge" | "tooManyVertices";

export const exceedsAreaLimit = (areaM2: number): boolean => areaM2 > MAX_AREA_M2 * AREA_LIMIT_RATIO;

const samePosition = (a: Position, b: Position): boolean => a[0] === b[0] && a[1] === b[1];

/** 좌표를 8자리로 맞추고, 잇따른 같은 점을 지우고, 고리를 닫는다. */
export function cleanRing(points: readonly Position[]): Position[] {
  const kept: Position[] = [];
  for (const [lon, lat] of points) {
    const point: Position = [roundCoordinate(lon), roundCoordinate(lat)];
    const previous = kept.at(-1);
    if (!previous || !samePosition(previous, point)) kept.push(point);
  }
  if (kept.length > 1 && samePosition(kept[0]!, kept.at(-1)!)) kept.pop();
  const first = kept[0];
  if (first) kept.push(first);
  return kept;
}

// ── 선이 서로 만나는지 ────────────────────────────────────────────

type Point = readonly [x: number, y: number];

const orientation = (a: Point, b: Point, c: Point): number =>
  Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));

/** a–b와 한 직선 위의 점 c가 그 선분 안에 있는지 */
const within = (a: Point, b: Point, c: Point): boolean =>
  Math.min(a[0], b[0]) <= c[0] && c[0] <= Math.max(a[0], b[0]) && Math.min(a[1], b[1]) <= c[1] && c[1] <= Math.max(a[1], b[1]);

/** 두 선분이 한 점이라도 함께 가지는지 */
function touches(p1: Point, p2: Point, q1: Point, q2: Point): boolean {
  const o1 = orientation(p1, p2, q1);
  const o2 = orientation(p1, p2, q2);
  const o3 = orientation(q1, q2, p1);
  const o4 = orientation(q1, q2, p2);
  if (o1 !== o2 && o3 !== o4) return true;
  return (
    (o1 === 0 && within(p1, p2, q1)) ||
    (o2 === 0 && within(p1, p2, q2)) ||
    (o3 === 0 && within(q1, q2, p1)) ||
    (o4 === 0 && within(q1, q2, p2))
  );
}

/** 이웃한 두 변(a–b, b–c)이 겹치게 되돌아가는지 */
function doublesBack(a: Point, b: Point, c: Point): boolean {
  if (orientation(a, b, c) !== 0) return false;
  return (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0;
}

/** 다듬은(잇따른 같은 점이 없는) 닫힌 고리의 변이 서로 만나는지. 이웃하지 않은 변은 닿기만 해도 만난 것이다. */
export function isSelfIntersecting(ring: readonly Position[]): boolean {
  const origin = ring[0];
  if (!origin) return false;
  // 소수 8자리를 정수로 바꿔, 같은 직선 위인지를 오차 없이 판단한다.
  const points: Point[] = ring
    .slice(0, -1)
    .map(([lon, lat]) => [Math.round((lon - origin[0]) * 1e8), Math.round((lat - origin[1]) * 1e8)]);
  const count = points.length;
  if (count < 3) return false;
  const end = (index: number): Point => points[(index + 1) % count]!;

  for (let i = 0; i < count; i += 1) {
    const a = points[i]!;
    const b = end(i);
    if (doublesBack(a, b, end((i + 1) % count))) return true;
    const west = Math.min(a[0], b[0]);
    const east = Math.max(a[0], b[0]);
    for (let j = i + 2; j < count; j += 1) {
      if (i === 0 && j === count - 1) continue; // 첫 변과 끝 변도 이웃이다.
      const c = points[j]!;
      const d = end(j);
      if (Math.max(c[0], d[0]) < west || Math.min(c[0], d[0]) > east) continue;
      if (touches(a, b, c, d)) return true;
    }
  }
  return false;
}

// ── 꼭짓점 줄이기(Douglas–Peucker) ─────────────────────────────────

/** 첫 점과 끝 점을 남기고, 선분에서 tolerance보다 먼 점을 골라 남긴다. */
function keepFar(points: readonly Point[], from: number, to: number, tolerance: number, kept: boolean[]): void {
  const stack: [number, number][] = [[from, to]];
  while (stack.length > 0) {
    const [start, stop] = stack.pop()!;
    const [ax, ay] = points[start]!;
    const [bx, by] = points[stop]!;
    const dx = bx - ax;
    const dy = by - ay;
    const length = dx * dx + dy * dy;
    let farthest = -1;
    let distance = tolerance * tolerance;
    for (let index = start + 1; index < stop; index += 1) {
      const [px, py] = points[index]!;
      const t = length === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / length));
      const gap = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2;
      if (gap > distance) {
        distance = gap;
        farthest = index;
      }
    }
    if (farthest < 0) continue;
    kept[farthest] = true;
    stack.push([start, farthest], [farthest, stop]);
  }
}

/** 첫 점에서 가장 먼 점. 닫힌 고리를 두 줄로 나누는 자리다. */
function farthestFromStart(points: readonly Point[]): number {
  const [ax, ay] = points[0]!;
  let best = 0;
  let distance = -1;
  points.forEach(([x, y], index) => {
    const gap = (x - ax) ** 2 + (y - ay) ** 2;
    if (gap > distance) {
      distance = gap;
      best = index;
    }
  });
  return best;
}

/** 닫힌 고리의 꼭짓점이 limit 이하가 될 때까지 덜 중요한 점부터 지운다(거리는 m). 넘지 않으면 그대로 돌려준다. */
export function simplifyRing(ring: readonly Position[], limit: number): Position[] {
  if (ring.length - 1 <= limit) return [...ring];
  const [lon0, lat0] = ring[0]!;
  const eastMeters = 111_320 * Math.cos((lat0 * Math.PI) / 180);
  const points: Point[] = ring.map(([lon, lat]) => [(lon - lon0) * eastMeters, (lat - lat0) * 111_000]);
  const middle = farthestFromStart(points);
  const last = points.length - 1;

  for (let tolerance = 0.5; ; tolerance *= 2) {
    const kept = points.map((_, index) => index === 0 || index === middle || index === last);
    keepFar(points, 0, middle, tolerance, kept);
    keepFar(points, middle, last, tolerance, kept);
    const result = ring.filter((_, index) => kept[index]);
    if (result.length - 1 <= limit) return result;
  }
}

// ── 꼭짓점 하나 지우기 ──────────────────────────────────────────

export type VertexRemoval = { ring: Position[] } | "miss" | "keepThree" | "crossing";

type ScreenPoint = { x: number; y: number };

/** 누른 화면 점에서 tolerance(px) 안의 가장 가까운 꼭짓점을 지운다. */
export function removeVertexNear(
  ring: readonly Position[],
  point: ScreenPoint,
  project: (position: Position) => ScreenPoint,
  tolerance: number,
): VertexRemoval {
  const vertices = ring.slice(0, -1);
  let nearest = -1;
  let distance = tolerance;
  vertices.forEach((vertex, index) => {
    const { x, y } = project(vertex);
    const gap = Math.hypot(x - point.x, y - point.y);
    if (gap <= distance) {
      distance = gap;
      nearest = index;
    }
  });
  if (nearest < 0) return "miss";
  if (vertices.length <= 3) return "keepThree";
  const rest = vertices.filter((_, index) => index !== nearest);
  const next = [...rest, rest[0]!];
  return isSelfIntersecting(next) ? "crossing" : { ring: next };
}

/** 만들 수 없는 모양이면 그 이유. 바깥 고리만 있는 다각형을 확인한다. */
export function findShapeProblem(geometry: PolygonGeometry): ShapeProblem | null {
  const ring = geometry.coordinates[0] ?? [];
  if (ring.length < 4) return "tooSmall";
  if (ring.length - 1 > MAX_VERTICES) return "tooManyVertices";
  if (isSelfIntersecting(ring)) return "crossing";
  const { areaM2 } = measurePolygon(geometry);
  if (areaM2 < MIN_AREA_M2) return "tooSmall";
  return exceedsAreaLimit(areaM2) ? "tooLarge" : null;
}
