import { inflateSync } from "node:zlib";

export interface Rgb {
  r: number;
  g: number;
  b: number;
}

const PNG_SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);

function byteAt(buffer: Uint8Array, index: number): number {
  const value = buffer[index];
  if (value === undefined) throw new RangeError(`PNG 데이터가 모자랍니다: ${index}`);
  return value;
}

function paeth(a: number, b: number, c: number): number {
  const estimate = a + b - c;
  const distanceA = Math.abs(estimate - a);
  const distanceB = Math.abs(estimate - b);
  const distanceC = Math.abs(estimate - c);
  if (distanceA <= distanceB && distanceA <= distanceC) return a;
  return distanceB <= distanceC ? b : c;
}

export interface Image {
  width: number;
  height: number;
  pixel: (x: number, y: number) => Rgb;
}

/** 8비트 RGB/RGBA, 인터레이스 없는 PNG(Playwright 스크린샷)에서 한 화소의 색을 읽는다. */
export function readPixel(png: Buffer, x: number, y: number): Rgb {
  return decodePng(png).pixel(x, y);
}

/** 8비트 RGB/RGBA, 인터레이스 없는 PNG를 푼다. */
export function decodePng(png: Buffer): Image {
  if (!png.subarray(0, 8).equals(PNG_SIGNATURE)) throw new Error("PNG 파일이 아닙니다.");

  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  let interlace = 0;
  const compressed: Buffer[] = [];
  for (let offset = 8; offset < png.length; ) {
    const length = png.readUInt32BE(offset);
    const type = png.toString("ascii", offset + 4, offset + 8);
    const data = png.subarray(offset + 8, offset + 8 + length);
    if (type === "IHDR") {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      bitDepth = byteAt(data, 8);
      colorType = byteAt(data, 9);
      interlace = byteAt(data, 12);
    } else if (type === "IDAT") {
      compressed.push(data);
    } else if (type === "IEND") {
      break;
    }
    offset += 12 + length;
  }
  if (bitDepth !== 8 || interlace !== 0 || (colorType !== 2 && colorType !== 6)) {
    throw new Error(`지원하지 않는 PNG 형식입니다(깊이 ${bitDepth}, 색 유형 ${colorType}, 인터레이스 ${interlace}).`);
  }
  const channels = colorType === 6 ? 4 : 3;
  const stride = width * channels;
  const raw = inflateSync(Buffer.concat(compressed));
  const pixels = Buffer.alloc(height * stride);
  for (let row = 0; row < height; row += 1) {
    const filter = byteAt(raw, row * (stride + 1));
    const source = row * (stride + 1) + 1;
    const target = row * stride;
    for (let i = 0; i < stride; i += 1) {
      const left = i >= channels ? byteAt(pixels, target + i - channels) : 0;
      const up = row > 0 ? byteAt(pixels, target - stride + i) : 0;
      const upLeft = row > 0 && i >= channels ? byteAt(pixels, target - stride + i - channels) : 0;
      let value = byteAt(raw, source + i);
      if (filter === 1) value += left;
      else if (filter === 2) value += up;
      else if (filter === 3) value += (left + up) >> 1;
      else if (filter === 4) value += paeth(left, up, upLeft);
      else if (filter !== 0) throw new Error(`알 수 없는 PNG 필터입니다: ${filter}`);
      pixels[target + i] = value & 0xff;
    }
  }
  const pixel = (x: number, y: number): Rgb => {
    if (x < 0 || y < 0 || x >= width || y >= height) throw new RangeError("화소가 이미지 밖에 있습니다.");
    const at = y * stride + x * channels;
    return { r: byteAt(pixels, at), g: byteAt(pixels, at + 1), b: byteAt(pixels, at + 2) };
  };
  return { width, height, pixel };
}

export function hexToRgb(hex: string): Rgb {
  const match = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex);
  if (!match) throw new Error(`색 형식이 올바르지 않습니다: ${hex}`);
  return { r: parseInt(match[1] ?? "", 16), g: parseInt(match[2] ?? "", 16), b: parseInt(match[3] ?? "", 16) };
}

export function isClose(actual: Rgb, expected: Rgb, tolerance = 3): boolean {
  return (
    Math.abs(actual.r - expected.r) <= tolerance &&
    Math.abs(actual.g - expected.g) <= tolerance &&
    Math.abs(actual.b - expected.b) <= tolerance
  );
}
