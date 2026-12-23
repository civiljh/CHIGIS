/** 타일의 `e`, `n`은 격자 왼쪽 아래 좌표(EPSG:5179) ÷ 100이다(docs/API.md 2장). */
export function cellIdOf(properties: Readonly<Record<string, unknown>> | null | undefined): string | null {
  const e = properties?.["e"];
  const n = properties?.["n"];
  if (typeof e !== "number" || typeof n !== "number" || !Number.isInteger(e) || !Number.isInteger(n)) return null;
  return `100m_E${e * 100}_N${n * 100}`;
}
