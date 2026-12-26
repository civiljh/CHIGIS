import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AddressPicker } from "@/components/address/address-picker";
import { makeMatches, makeResponse, strayHangul } from "@/lib/address/testing";
import type { AddressSearchResponse } from "@/lib/api/addresses";
import { apiMessages } from "@/lib/api/messages";
import { setLanguage } from "@/lib/i18n/language";
import { deferred } from "@/lib/zone/testing";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const SEARCH = "/api/v1/addresses/search";

afterEach(() => setLanguage("ko"));

function setup(response: AddressSearchResponse | (() => Response | Promise<Response>) = makeResponse()) {
  const route = typeof response === "function" ? response : () => jsonResponse(response);
  const fetchMock = stubFetch({ [SEARCH]: route });
  const onChoose = vi.fn();
  const view = render(
    <AddressPicker onChoose={onChoose}>
      <p>아래에 둘 것</p>
    </AddressPicker>,
  );
  return { ...view, onChoose, fetchMock, user: userEvent.setup() };
}

const input = () => screen.getByRole("textbox", { name: "주소로 찾기" });
const status = () => screen.getByRole("status");
const list = () => screen.queryByRole("list", { name: "찾은 주소" });
const written = (fetchMock: ReturnType<typeof stubFetch>, index = 0) =>
  new URL(String(fetchMock.mock.calls[index]![0]), "http://localhost").searchParams.get("q");

describe("주소로 찾는 칸", () => {
  it("검색 묶음에 이름표, 안내 글자, 100자 제한이 있는 칸과 '찾기' 단추를 둔다", () => {
    setup();

    expect(screen.getByRole("search", { name: "주소로 찾기" })).toBeInTheDocument();
    expect(input()).toHaveAttribute("placeholder", "도로명주소, 지번, 건물 이름");
    expect(input()).toHaveAttribute("maxlength", "100");
    expect(input()).toHaveAttribute("autocomplete", "off");
    expect(screen.getByRole("button", { name: "찾기" })).toHaveAttribute("type", "button");
    expect(screen.getByText("아래에 둘 것")).toBeInTheDocument();
    expect(document.querySelector("form")).toBeNull();
  });

  it("적는 동안에는 찾지 않고, Enter나 단추로 앞뒤 빈칸을 뺀 글자를 찾는다", async () => {
    const { user, fetchMock } = setup(makeResponse({ outcome: "near", total: 0 }));

    await user.type(input(), "  시험로 14 ");
    expect(fetchMock).not.toHaveBeenCalled();
    await user.keyboard("{Enter}");
    await screen.findByText("그 번호는 자료에 없습니다. 가까운 번호를 보입니다.");
    expect(written(fetchMock)).toBe("시험로 14");

    await user.click(screen.getByRole("button", { name: "찾기" }));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it.each([
    ["isComposing", { isComposing: true }],
    ["keyCode 229", { keyCode: 229 }],
  ])("한글을 조합하는 중의 Enter(%s)는 무시한다", async (_name, extra) => {
    const { fetchMock, user } = setup();
    await user.type(input(), "시험로");

    fireEvent.keyDown(input(), { key: "Enter", ...extra });

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("빈칸이면 요청하지 않고 적어 달라고 한다", async () => {
    const { user, fetchMock } = setup();

    await user.type(input(), "   {Enter}");

    expect(status()).toHaveTextContent("주소를 적어 주세요.");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByText("아래에 둘 것")).not.toBeInTheDocument();
  });

  it("찾는 동안에는 상태만 알리고 단추를 막지 않는다", async () => {
    const waiting = deferred<Response>();
    const { user } = setup(() => waiting.promise);

    await user.type(input(), "시험로{Enter}");

    expect(status()).toHaveTextContent("찾는 중입니다.");
    expect(screen.getByRole("button", { name: "찾기" })).toBeEnabled();
    await act(async () => waiting.resolve(jsonResponse(makeResponse())));
  });

  it("새로 찾으면 앞선 요청을 취소하고, 늦게 온 옛 답은 새 답을 덮지 않는다", async () => {
    const first = deferred<Response>();
    const answers = [first.promise, Promise.resolve(jsonResponse(makeResponse({ outcome: "near", total: 0 })))];
    const signals: (AbortSignal | null | undefined)[] = [];
    const fetchMock = vi.fn((_input: unknown, init?: RequestInit) => {
      signals.push(init?.signal);
      return answers.shift()!;
    });
    vi.stubGlobal("fetch", fetchMock);
    const onChoose = vi.fn();
    render(<AddressPicker onChoose={onChoose} />);
    const user = userEvent.setup();

    await user.type(input(), "시험로{Enter}");
    await user.type(input(), " 14{Enter}");
    await screen.findByText("그 번호는 자료에 없습니다. 가까운 번호를 보입니다.");
    expect(signals[0]?.aborted).toBe(true);

    await act(async () => first.resolve(jsonResponse(makeResponse())));

    expect(onChoose).not.toHaveBeenCalled();
    expect(status()).toHaveTextContent("그 번호는 자료에 없습니다.");
  });

  it("맞는 주소가 하나뿐이면 곧바로 고른다", async () => {
    const { user, onChoose } = setup();

    await user.type(input(), "시험로 14-2{Enter}");

    await vi.waitFor(() => expect(onChoose).toHaveBeenCalledTimes(1));
    expect(onChoose.mock.calls[0]![0]).toEqual(makeResponse().matches[0]);
    expect(list()).not.toBeInTheDocument();
    expect(screen.getByText("아래에 둘 것")).toBeInTheDocument();
  });

  it("하나뿐이어도 가까운 번호(near)라면 사용자가 고른다", async () => {
    const { user, onChoose } = setup(makeResponse({ outcome: "near", total: 1 }));

    await user.type(input(), "시험로 15{Enter}");

    await screen.findByRole("list", { name: "찾은 주소" });
    expect(onChoose).not.toHaveBeenCalled();
  });

  it("여러 건이면 목록을 보이고 모두 몇 건인지 알리며, 고르면 목록을 닫는다", async () => {
    const matches = makeMatches(2);
    const { user, onChoose } = setup(makeResponse({ total: 361, matches }));

    await user.type(input(), "시험로{Enter}");

    await screen.findByRole("list", { name: "찾은 주소" });
    expect(status()).toHaveTextContent("모두 361건 가운데 2건입니다. 번호까지 적으면 좁혀집니다.");
    expect(within(list()!).getAllByRole("button")).toHaveLength(2);
    expect(list()!.className).toContain("max-h-[50dvh]");
    expect(list()!.className).toContain("overflow-y-auto");
    expect(screen.queryByText("아래에 둘 것")).not.toBeInTheDocument();

    await user.click(within(list()!).getByRole("button", { name: /시험로 2/ }));

    expect(onChoose).toHaveBeenCalledExactlyOnceWith(matches[1]);
    expect(list()).not.toBeInTheDocument();
    expect(screen.getByText("아래에 둘 것")).toBeInTheDocument();
  });

  it("건수는 천 단위를 나눠 적는다", async () => {
    const { user } = setup(makeResponse({ total: 1204, matches: makeMatches(10) }));

    await user.type(input(), "시험로{Enter}");

    await screen.findByRole("list", { name: "찾은 주소" });
    expect(status()).toHaveTextContent("모두 1,204건 가운데 10건입니다.");
  });

  it("모두 보이면 건수를 화면 낭독기에만 알린다", async () => {
    const { user } = setup(makeResponse({ total: 3, matches: makeMatches(3) }));

    await user.type(input(), "시험로{Enter}");

    await screen.findByRole("list", { name: "찾은 주소" });
    expect(status()).toHaveTextContent("3건을 찾았습니다.");
    expect(status()).toHaveClass("sr-only");
  });

  it("목록의 한 줄에 도로명·건물 이름, 지번·우편번호, 관련 지번, 자리를 아는 정도를 적는다", async () => {
    const [first] = makeMatches(1);
    const matches = [
      { ...first!, id: "a", building_name: "시험빌딩", matched_lot: "가상동 12-4" },
      ...makeMatches(1, "entrance").map((match) => ({ ...match, id: "b" })),
      ...makeMatches(1, "shops").map((match) => ({ ...match, id: "c" })),
      ...makeMatches(1, "road_shape").map((match) => ({ ...match, id: "d" })),
      ...makeMatches(1, "town").map((match) => ({ ...match, id: "e" })),
    ];
    const { user } = setup(makeResponse({ total: 5, matches }));

    await user.type(input(), "시험로{Enter}");

    await screen.findByRole("list", { name: "찾은 주소" });
    const rows = within(list()!).getAllByRole("button");
    expect(rows[0]).toHaveTextContent("시험로 1 시험빌딩");
    expect(rows[0]).toHaveTextContent("가상동 12-3 · 우편번호 00000");
    expect(rows[0]).toHaveTextContent("관련 지번 가상동 12-4");
    expect(rows[1]).toHaveTextContent("건물 출입구");
    expect(rows[2]).toHaveTextContent("건물 근처");
    expect(rows[3]).toHaveTextContent("어림 150m");
    expect(rows[4]).toHaveTextContent("범위만 앎");
    for (const row of rows) expect(within(row).getByText(/^시험로/)).toHaveAttribute("lang", "ko");
  });

  it("없으면 적는 법을 알리고, 도로 이름을 누르면 칸에 넣고 다시 찾는다", async () => {
    const { user, fetchMock } = setup(
      makeResponse({ outcome: "none", query: null, total: 0, matches: [], roads: ["시험로", "시험로1길"] }),
    );

    await user.type(input(), "시험{Enter}");

    await screen.findByText("이 도로를 찾으셨나요?");
    expect(status()).toHaveTextContent(
      "찾지 못했습니다. ‘첨성로 140-25’, ‘황남동 118-4’처럼 적거나 건물 이름을 적어 주세요.",
    );
    await user.click(screen.getByRole("button", { name: "시험로1길" }));

    expect(input()).toHaveValue("시험로1길");
    expect(input()).toHaveFocus();
    expect(written(fetchMock, 1)).toBe("시험로1길");
  });

  it("도로 이름이 없으면 되묻지 않는다", async () => {
    const { user } = setup(makeResponse({ outcome: "none", query: null, total: 0, matches: [] }));

    await user.type(input(), "없는주소{Enter}");

    await screen.findByText(/찾지 못했습니다/);
    expect(screen.queryByText("이 도로를 찾으셨나요?")).not.toBeInTheDocument();
  });

  it.each([
    ["자료를 만들지 않은 서버", () => jsonResponse(makeResponse({ available: false, outcome: "none", total: 0, matches: [] }))],
    ["주소를 모르는 서버(404)", () => jsonResponse({ detail: "Not Found" }, { status: 404 })],
  ])("%s는 만드는 명령을 알린다", async (_name, route) => {
    const { user } = setup(route);

    await user.type(input(), "시험로{Enter}");

    await screen.findByText(/주소 자료를 아직 만들지 않았습니다/);
    expect(status()).toHaveTextContent(
      "주소 자료를 아직 만들지 않았습니다. 서버에서 uv run chigis fetch와 uv run python -m chigis.address를 차례로 실행하면 쓸 수 있습니다.",
    );
    expect([...status().querySelectorAll("code")].map((code) => code.textContent)).toEqual([
      "uv run chigis fetch",
      "uv run python -m chigis.address",
    ]);
  });

  it("503은 서버의 문장을 보이고, 칸의 글자는 지우지 않는다", async () => {
    const { user } = setup(() =>
      jsonResponse(
        { error: { code: "data_not_ready", message: "주소 자료를 읽을 수 없습니다.", details: null } },
        { status: 503 },
      ),
    );

    await user.type(input(), "시험로{Enter}");

    expect(await screen.findByText("주소 자료를 읽을 수 없습니다.")).toHaveAttribute("lang", "ko");
    expect(input()).toHaveValue("시험로");
  });

  it("연결에 실패하면 화면 공통 문장을 보이고, 칸의 글자는 지우지 않는다", async () => {
    const { user } = setup(() => {
      throw new TypeError("offline");
    });

    await user.type(input(), "시험로{Enter}");

    await screen.findByText(apiMessages.network);
    expect(input()).toHaveValue("시험로");
  });

  it("형식이 다른 답은 형식 오류 문장을 보인다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const { user } = setup(() => jsonResponse({ ...makeResponse(), outcome: "?" }));

    await user.type(input(), "시험로{Enter}");

    await screen.findByText(apiMessages.format);
  });

  it("Esc는 펼친 결과만 닫고 그 키를 처리했다고 표시한다", async () => {
    const { user } = setup(makeResponse({ total: 2, matches: makeMatches(2) }));
    await user.type(input(), "시험로{Enter}");
    await screen.findByRole("list", { name: "찾은 주소" });
    within(list()!).getAllByRole("button")[0]!.focus();

    const notCancelled = fireEvent.keyDown(document.activeElement!, { key: "Escape" });

    expect(notCancelled).toBe(false);
    expect(list()).not.toBeInTheDocument();
    expect(input()).toHaveFocus();
    expect(input()).toHaveValue("시험로");
    // 닫혀 있으면 Esc는 그대로 둔다(패널이 닫힌다).
    expect(fireEvent.keyDown(input(), { key: "Escape" })).toBe(true);
  });

  it("Esc는 알림도 닫고, 기다리던 답은 버린다", async () => {
    const waiting = deferred<Response>();
    const { user, onChoose } = setup(() => waiting.promise);
    await user.type(input(), "시험로{Enter}");

    await user.keyboard("{Escape}");
    await act(async () => waiting.resolve(jsonResponse(makeResponse())));

    expect(status()).toBeEmptyDOMElement();
    expect(onChoose).not.toHaveBeenCalled();
    expect(screen.getByText("아래에 둘 것")).toBeInTheDocument();
  });

  it("언어를 바꾸면 목록과 알림이 그 자리에서 바뀌고 적은 글자는 남는다", async () => {
    const { user, container } = setup(makeResponse({ total: 361, matches: makeMatches(2) }));
    await user.type(input(), "시험로{Enter}");
    await screen.findByRole("list", { name: "찾은 주소" });

    act(() => setLanguage("en"));

    expect(screen.getByRole("textbox", { name: "Find by address" })).toHaveValue("시험로");
    expect(screen.getByRole("textbox", { name: "Find by address" })).toHaveAttribute(
      "placeholder",
      "Korean address or building name",
    );
    expect(screen.getByRole("button", { name: "Search" })).toBeInTheDocument();
    expect(status()).toHaveTextContent(
      "Showing 2 of 361 addresses. Add a building number to narrow them down.",
    );
    expect(screen.getByRole("list", { name: "Addresses found" })).toBeInTheDocument();
    expect(screen.getAllByText("Near the building")).toHaveLength(2);
    expect(strayHangul(container.querySelector('[role="search"]')!)).toEqual([]);

    act(() => setLanguage("ko"));
    expect(status()).toHaveTextContent("모두 361건 가운데 2건입니다.");
  });

  it.each([
    ["none", makeResponse({ outcome: "none", query: null, total: 0, matches: [], roads: ["시험로"] })],
    ["near", makeResponse({ outcome: "near", total: 0 })],
    ["unavailable", makeResponse({ available: false, outcome: "none", total: 0, matches: [] })],
  ])("영어 화면의 %s 알림에는 lang=ko 밖의 한글이 없다", async (_name, response) => {
    setLanguage("en");
    const { user, container } = setup(response);

    await user.type(screen.getByRole("textbox", { name: "Find by address" }), "시험{Enter}");
    await screen.findByRole("status");
    await vi.waitFor(() => expect(screen.getByRole("status")).not.toHaveTextContent("Searching"));

    expect(strayHangul(container.querySelector('[role="search"]')!)).toEqual([]);
  });

  it("서버가 적어 준 까닭은 받은 언어로 보이고, 언어를 바꾸면 다시 물어 새 언어로 보인다", async () => {
    setLanguage("en");
    const { user, container } = setup();
    // 서버는 Accept-Language대로 까닭을 적는다(docs/API.md 12장).
    const fetchMock = vi.fn((_input: unknown, init?: RequestInit) => {
      const english = new Headers(init?.headers).get("Accept-Language") === "en";
      const message = english ? "The address data could not be read." : "주소 자료를 읽을 수 없습니다.";
      return Promise.resolve(jsonResponse({ error: { code: "data_not_ready", message, details: null } }, { status: 503 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    await user.type(screen.getByRole("textbox", { name: "Find by address" }), "시험{Enter}");

    expect(await screen.findByText("The address data could not be read.")).not.toHaveAttribute("lang");
    expect(strayHangul(container.querySelector('[role="search"]')!)).toEqual([]);

    act(() => setLanguage("ko"));
    expect(await screen.findByText("주소 자료를 읽을 수 없습니다.")).toHaveAttribute("lang", "ko");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("적은 글자를 저장소, 주소창, 콘솔에 남기지 않는다", async () => {
    const spies = (["log", "info", "warn", "error", "debug"] as const).map((level) =>
      vi.spyOn(console, level).mockImplementation(() => undefined),
    );
    const stored = vi.spyOn(Storage.prototype, "setItem");
    const before = window.location.href;
    const { user } = setup(() => {
      throw new TypeError("offline");
    });

    await user.type(input(), "비밀 주소{Enter}");
    await screen.findByText(apiMessages.network);

    expect(spies.flatMap((spy) => spy.mock.calls).flat().join(" ")).not.toContain("비밀");
    expect(stored).not.toHaveBeenCalled();
    expect(window.location.href).toBe(before);
    expect(window.history.length).toBe(1);
  });
});
