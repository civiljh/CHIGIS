import { describe, expect, it, vi } from "vitest";
import { FormatError } from "@/lib/api/validate";
import { checkBoundary, frameOf, getBoundary } from "@/lib/graph/boundary";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const feature = (type: string, coordinates: unknown) => ({ type: "Feature", properties: {}, geometry: { type, coordinates } });
const collection = (...features: unknown[]) => ({ type: "FeatureCollection", features });

const RING = [
  [129, 35],
  [130, 35],
  [130, 36],
  [129, 35],
];

describe("경계 선", () => {
  it("선, 여러 선, 면, 여러 면의 좌표를 선으로 꺼낸다", () => {
    const value = collection(
      feature("LineString", RING),
      feature("MultiLineString", [RING, RING]),
      feature("Polygon", [RING]),
      feature("MultiPolygon", [[RING], [RING, RING]]),
    );
    expect(checkBoundary(value, "")).toHaveLength(1 + 2 + 1 + 3);
    // 높이 값이 있어도 경도와 위도만 남긴다.
    expect(
      checkBoundary(collection(feature("LineString", [[129, 35, 10], [130, 36, 10]])), "")[0],
    ).toEqual([
      [129, 35],
      [130, 36],
    ]);
  });

  it.each<[string, unknown, string]>([
    ["선이 하나도 없음", collection(), "features"],
    ["점 하나뿐인 선", collection(feature("LineString", [[129, 35]])), "features[0].geometry.coordinates"],
    ["숫자가 아닌 좌표", collection(feature("LineString", [[129, "35"], [130, 36]])), "features[0].geometry.coordinates[0]"],
    ["점 도형", collection(feature("Point", [129, 35])), "features[0].geometry.type"],
    ["features 없음", { type: "FeatureCollection" }, "features"],
  ])("%s이면 형식 오류다", (_name, value, path) => {
    expect(() => checkBoundary(value, "")).toThrow(FormatError);
    try {
      checkBoundary(value, "");
    } catch (error) {
      expect((error as FormatError).path).toBe(path);
    }
  });

  it("서버에서 받아 온다", async () => {
    stubFetch({ "/tiles/boundary.geojson": () => jsonResponse(collection(feature("LineString", RING))) });
    await expect(getBoundary("/tiles/boundary.geojson?v=1")).resolves.toHaveLength(1);
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    stubFetch({ "/tiles/boundary.geojson": () => jsonResponse(collection()) });
    await expect(getBoundary("/tiles/boundary.geojson")).rejects.toMatchObject({ kind: "format", path: "features" });
  });
});

describe("좌표 틀", () => {
  it("경도에 cos(위도)를 곱해 모양을 맞추고 선 전체를 폭에 담는다", () => {
    const frame = frameOf(
      [
        [
          [129, 35],
          [130, 35],
          [130, 36],
          [129, 36],
        ],
      ],
      1028,
    );
    const shrink = Math.cos((35.5 * Math.PI) / 180);
    const scale = 1000 / shrink;
    expect(frame.width).toBe(1028);
    expect(frame.height).toBeCloseTo(scale + 28, 6);
    // 왼쪽 위(서·북)와 오른쪽 아래(동·남)
    expect(frame.point(129, 36)).toEqual({ x: 14, y: 14 });
    expect(frame.point(130, 35).x).toBeCloseTo(1014, 6);
    expect(frame.point(130, 35).y).toBeCloseTo(14 + scale, 6);
  });
});
