/** 지도 이름표에 쓰는 유산의 영어 이름 `GET /api/v1/heritage-names` (docs/API.md 12장). 언어와 상관없이 같다. */
import { request, type RequestOptions } from "./client";
import { fail, object, text, type Check } from "./validate";

/** 유산 코드 → 영어 이름 */
export type HeritageNames = Readonly<Record<string, string>>;

const names: Check<HeritageNames> = (value, path) => {
  if (typeof value !== "object" || value === null || Array.isArray(value)) fail(path);
  // 키(유산 코드)는 형식 오류의 위치에 담지 않는다.
  for (const item of Object.values(value as Record<string, unknown>)) text(item, `${path}[]`);
  return value as HeritageNames;
};

const response = object({ names, note: text });

export async function getHeritageNames(options?: RequestOptions): Promise<HeritageNames> {
  const url = "/api/v1/heritage-names";
  const whenMissing = { names: {} as HeritageNames, note: "" };
  return (await request({ url, check: response, timeoutMs: 20_000, whenMissing }, options)).names;
}
