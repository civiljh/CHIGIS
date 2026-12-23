// 시험용 과거 지도 타일 묶음(PMTiles v3)을 코드로 만든다. 단색 그림이며 옛 지도가 아니다.
import { crc32, deflateSync } from "node:zlib";
import { zxyToTileId } from "pmtiles";
import { hexToRgb } from "./png";

export type TileAddress = readonly [z: number, x: number, y: number];

const HEADER_BYTES = 127;
const MIN_ZOOM = 9;
const MAX_ZOOM = 14;

function chunk(type: string, data: Buffer): Buffer {
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE(crc32(body), body.length + 4);
  return out;
}

/** 한 가지 색의 8비트 RGB PNG */
function solidPng(size: number, color: string): Buffer {
  const { r, g, b } = hexToRgb(color);
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 2, 0, 0, 0], 8);
  const row = Buffer.from([0, ...Array.from({ length: size }, () => [r, g, b]).flat()]);
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(Buffer.concat(Array.from({ length: size }, () => row)))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

function varint(value: number): number[] {
  const bytes: number[] = [];
  let rest = value;
  do {
    const low = rest % 128;
    rest = Math.floor(rest / 128);
    bytes.push(rest > 0 ? low + 128 : low);
  } while (rest > 0);
  return bytes;
}

/**
 * 줌 9–14의 모든 타일이 같은 그림 하나를 가리킨다. `holes`의 타일만 비운다.
 * 형식: 머리(127바이트) + 목록(압축 없음) + 설명(JSON) + 타일 그림.
 */
export function fakeHistoryArchive(
  color: string,
  bounds: readonly [number, number, number, number],
  holes: readonly TileAddress[] = [],
): Buffer {
  const png = solidPng(64, color);
  const missing = holes.map(([z, x, y]) => zxyToTileId(z, x, y)).sort((a, b) => a - b);
  const runs: { id: number; length: number }[] = [];
  let start = zxyToTileId(MIN_ZOOM, 0, 0);
  for (const id of [...missing, zxyToTileId(MAX_ZOOM + 1, 0, 0)]) {
    if (id > start) runs.push({ id: start, length: id - start });
    start = id + 1;
  }

  const directory = Buffer.from([
    ...varint(runs.length),
    ...runs.flatMap((run, index) => varint(run.id - (runs[index - 1]?.id ?? 0))),
    ...runs.flatMap((run) => varint(run.length)),
    ...runs.flatMap(() => varint(png.length)),
    // 모두 첫 그림(위치 0)을 가리킨다. 적는 값은 위치 + 1이다.
    ...runs.flatMap(() => varint(1)),
  ]);
  const metadata = Buffer.from("{}");

  const header = Buffer.alloc(HEADER_BYTES);
  header.write("PMTiles", 0, "ascii");
  header.writeUInt8(3, 7);
  const sections = [
    [HEADER_BYTES, directory.length],
    [HEADER_BYTES + directory.length, metadata.length],
    [HEADER_BYTES + directory.length + metadata.length, 0],
    [HEADER_BYTES + directory.length + metadata.length, png.length],
  ] as const;
  sections.forEach(([offset, length], index) => {
    header.writeBigUInt64LE(BigInt(offset), 8 + index * 16);
    header.writeBigUInt64LE(BigInt(length), 16 + index * 16);
  });
  header.writeBigUInt64LE(BigInt(runs.reduce((total, run) => total + run.length, 0)), 72);
  header.writeBigUInt64LE(BigInt(runs.length), 80);
  header.writeBigUInt64LE(1n, 88);
  // 묶음 정렬 아님, 압축 없음(1), PNG(2)
  header.set([0, 1, 1, 2, MIN_ZOOM, MAX_ZOOM], 96);
  const [west, south, east, north] = bounds;
  [west, south, east, north].forEach((value, index) => header.writeInt32LE(Math.round(value * 1e7), 102 + index * 4));
  header.writeUInt8(10, 118);
  header.writeInt32LE(Math.round(((west + east) / 2) * 1e7), 119);
  header.writeInt32LE(Math.round(((south + north) / 2) * 1e7), 123);

  return Buffer.concat([header, directory, metadata, png]);
}
