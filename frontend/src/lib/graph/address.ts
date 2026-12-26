/**
 * 고른 항목을 주소의 `#id=…&to=…`에 둔다. 이름 ID에는 한글, 쌍점, 빈칸이 있어
 * `URLSearchParams`로만 읽고 쓴다.
 */
export interface Address {
  id: string | null;
  /** 길을 찾을 두 번째 항목. `id`가 없으면 null */
  to: string | null;
}

export function readAddress(hash: string): Address {
  const query = new URLSearchParams(hash.replace(/^#/, ""));
  const id = query.get("id") || null;
  return { id, to: id === null ? null : query.get("to") || null };
}

export function writeAddress(id: string, to: string | null = null): string {
  const query = new URLSearchParams({ id });
  if (to !== null) query.set("to", to);
  return `#${query}`;
}

/** 지도 화면처럼 다른 화면에서 여는 주소 */
export const graphPage = (id: string): string => `/graph/${writeAddress(id)}`;
