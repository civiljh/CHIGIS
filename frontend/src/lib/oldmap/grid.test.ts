import { describe, expect, it } from "vitest";
import { cellAt, toAnalysis, toLonLat } from "./grid";

/** pyproj(EPSG:4326 → EPSG:5179)로 만든 참조 값 */
const REFERENCES = [
  { lon: 129.2247, lat: 35.8562, x: 1155732.2652, y: 1763557.2927 },
  { lon: 129.0, lat: 35.65, x: 1135791.2899, y: 1740350.5761 },
  { lon: 129.55, lat: 36.05, x: 1184657.143, y: 1785623.7192 },
  { lon: 127.5, lat: 38.0, x: 1000000, y: 2000000 },
  { lon: 129.31, lat: 35.79, x: 1163571.0667, y: 1756353.0215 },
];

describe("EPSG:5179", () => {
  it.each(REFERENCES)("$lon, $lat이 pyproj와 1mm 안에서 맞고 되돌아온다", ({ lon, lat, x, y }) => {
    const [easting, northing] = toAnalysis([lon, lat]);
    expect(Math.abs(easting - x)).toBeLessThan(0.001);
    expect(Math.abs(northing - y)).toBeLessThan(0.001);
    const [backLon, backLat] = toLonLat(x, y);
    expect(backLon).toBeCloseTo(lon, 7);
    expect(backLat).toBeCloseTo(lat, 7);
  });
});

describe("100m 칸", () => {
  it("100m 배수에 맞춘 칸의 가운데와 닫힌 테두리를 준다", () => {
    const cell = cellAt([129.2247, 35.8562]);
    expect([cell.easting, cell.northing]).toEqual([1155700, 1763500]);
    const [x, y] = toAnalysis(cell.center);
    expect(x).toBeCloseTo(1155750, 2);
    expect(y).toBeCloseTo(1763550, 2);
    expect(cell.ring).toHaveLength(5);
    expect(cell.ring[4]).toEqual(cell.ring[0]);
    const [east, north] = toAnalysis(cell.ring[2]!);
    expect(east).toBeCloseTo(1155800, 2);
    expect(north).toBeCloseTo(1763600, 2);
  });

  it("칸 안 어느 곳을 눌러도 같은 칸이고, 경계를 넘으면 다음 칸이다", () => {
    const inside = [toLonLat(1155700.01, 1763500.01), toLonLat(1155799.99, 1763599.99)];
    for (const position of inside) expect(cellAt(position).easting).toBe(1155700);
    expect(cellAt(toLonLat(1155800.01, 1763550)).easting).toBe(1155800);
  });
});
