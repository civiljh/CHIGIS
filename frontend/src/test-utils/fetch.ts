import { vi } from "vitest";

type Route = () => Response | Promise<Response>;

/** 주소에 포함된 문구로 응답을 고르는 가짜 fetch. 맞는 경로가 없으면 연결 실패(TypeError)처럼 거부한다. */
export function stubFetch(routes: Record<string, Route>): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(async (input: RequestInfo | URL): Promise<Response> => {
    const url = input instanceof Request ? input.url : String(input);
    const key = Object.keys(routes).find((fragment) => url.includes(fragment));
    const route = key ? routes[key] : undefined;
    if (!route) throw new TypeError(`연결할 수 없음: ${url}`);
    return route();
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function jsonResponse(body: unknown, init: ResponseInit = {}): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
    ...init,
  });
}
