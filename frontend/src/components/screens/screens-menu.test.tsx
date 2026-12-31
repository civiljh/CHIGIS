import "@/test-utils/trailing-slash";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ScreensMenu } from "@/components/screens/screens-menu";
import type { FeatureStatus, Features } from "@/lib/api/features";
import { resetFeatures } from "@/lib/features/use-feature";
import { setLanguage } from "@/lib/i18n/language";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ROUTE = "/api/v1/features";

const statuses = (over: Partial<Features> = {}, all: FeatureStatus = "missing"): Features => ({
  georef: all,
  graph: all,
  oldmap: all,
  embedding: all,
  timeline: all,
  terrain: all,
  literature: all,
  laws: all,
  workflow: all,
  runs: all,
  ...over,
});

const serve = (features: Features = statuses()) => stubFetch({ [ROUTE]: () => jsonResponse(features) });

/** 링크를 눌렀을 때 기본 동작(화면 이동)을 막았는지 적는다. jsdom은 다른 문서로 가지 못하므로 그 뒤 막는다. */
let prevented: boolean[] = [];
const record = (event: MouseEvent) => {
  prevented.push(event.defaultPrevented);
  event.preventDefault();
};

beforeEach(() => {
  resetFeatures();
  prevented = [];
  document.addEventListener("click", record);
});
afterEach(() => document.removeEventListener("click", record));

const button = (name = "다른 화면") => screen.getByRole("button", { name });
const menu = (name = "다른 화면") => screen.getByRole("navigation", { name });
const queryMenu = () => screen.queryByRole("navigation", { name: "다른 화면" });
const names = () => within(menu()).getAllByRole("link").map((link) => link.getAttribute("aria-labelledby"))
  .map((id) => document.getElementById(id!)!.textContent);

/** 메뉴를 그리고 기능 상태의 답을 받을 때까지 기다린 뒤 연다. */
async function openMenu(features: Features = statuses(), current?: string) {
  const fetchMock = serve(features);
  const user = userEvent.setup();
  const view = render(
    <>
      <ScreensMenu align="start" current={current} />
      <p>바깥 글</p>
      <button type="button">바깥 단추</button>
    </>,
  );
  await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  await act(async () => undefined);
  await user.click(button());
  return { user, fetchMock, ...view };
}

describe("다른 화면 메뉴: 열기와 접근성", () => {
  it("처음에는 닫혀 있고 단추는 aria-expanded와 목록을 가리키는 aria-controls를 가진다", async () => {
    serve();
    render(<ScreensMenu align="start" />);
    await act(async () => undefined);

    expect(button()).toHaveAttribute("aria-expanded", "false");
    const panel = document.getElementById(button().getAttribute("aria-controls")!)!;
    expect(panel.tagName).toBe("NAV");
    expect(panel).toHaveAttribute("aria-label", "다른 화면");
    expect(panel).not.toBeVisible();
    // 닫혀 있을 때는 링크가 문서에 없다(다른 화면의 글 찾기에 섞이지 않는다).
    expect(panel.querySelectorAll("a")).toHaveLength(0);
    expect(queryMenu()).not.toBeInTheDocument();
    expect(button()).toHaveTextContent("다른 화면");
  });

  it("누르면 목록이 열리고 다시 누르면 닫힌다. role=menu는 쓰지 않고 nav 안의 목록이다", async () => {
    const { user } = await openMenu();

    expect(button()).toHaveAttribute("aria-expanded", "true");
    expect(within(menu()).getByRole("list")).toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.queryByRole("menuitem")).not.toBeInTheDocument();
    expect(button()).toHaveFocus();

    await user.click(button());

    expect(button()).toHaveAttribute("aria-expanded", "false");
    expect(queryMenu()).not.toBeInTheDocument();
  });

  it("항목의 링크 이름은 화면 이름이고 설명은 그 링크의 설명으로 읽힌다", async () => {
    await openMenu(statuses({ graph: "available" }));

    const link = within(menu()).getByRole("link", { name: "유산의 관계 찾아보기" });
    expect(link).toHaveAttribute("href", "/graph/");
    expect(link).toHaveAccessibleDescription("인물, 절, 문헌과 유산의 이어짐을 봅니다.");
    expect(link).not.toHaveAttribute("target");
  });

  it("영어 화면에서는 단추의 글이 More이고 접근성 이름은 More screens이며 항목도 영어다", async () => {
    setLanguage("en");
    serve(statuses({ oldmap: "available" }));
    const user = userEvent.setup();
    render(<ScreensMenu align="end" />);
    await act(async () => undefined);
    await user.click(button("More screens"));

    expect(button("More screens")).toHaveTextContent("More");
    const link = within(menu("More screens")).getByRole("link", { name: "Land use read from the 1936 map" });
    expect(link).toHaveAccessibleDescription("Compare the 1936 map with the land today.");
  });

  it("열어 둔 채 언어를 바꾸면 글이 바뀌고 열린 채다", async () => {
    await openMenu();

    act(() => setLanguage("en"));
    expect(button("More screens")).toHaveAttribute("aria-expanded", "true");
    expect(within(menu("More screens")).getByRole("link", { name: "Data quality and terms of use" })).toBeInTheDocument();
    act(() => setLanguage("ko"));
    expect(within(menu()).getByRole("link", { name: "자료 품질과 이용 조건" })).toBeInTheDocument();
  });

  it("지금 화면의 항목에만 aria-current=page가 있다", async () => {
    await openMenu(statuses({ graph: "available" }), "/graph/");

    const current = within(menu()).getAllByRole("link").filter((link) => link.hasAttribute("aria-current"));
    expect(current.map((link) => [link.getAttribute("href"), link.getAttribute("aria-current")])).toEqual([
      ["/graph/", "page"],
    ]);
  });
});

describe("다른 화면 메뉴: 보이는 화면", () => {
  it("결과가 있거나 깨진 기능만 목록의 순서대로 보이고 자료 품질은 언제나 보인다", async () => {
    await openMenu(statuses({ graph: "available", oldmap: "broken", georef: "available", timeline: "missing" }));

    expect(names()).toEqual([
      "개발 대안 비교",
      "유산의 관계 찾아보기",
      "옛 지도에서 읽은 땅 쓰임",
      "옛 지도 위치 맞춤 (시험판)",
      "자료 품질과 이용 조건",
    ]);
  });

  it("모두 있으면 열 줄이고 3D 지형은 화면이 아니라서 없다", async () => {
    await openMenu(statuses({}, "available"));

    expect(names()).toEqual([
      "개발 대안 비교",
      "연도별 변화",
      "문헌 찾기",
      "유산의 관계 찾아보기",
      "옛 지도에서 읽은 땅 쓰임",
      "옛 지도 위치 맞춤 (시험판)",
      "법령과 규제 구역",
      "검토 업무",
      "분석 기록",
      "자료 품질과 이용 조건",
    ]);
  });

  it("결과가 하나도 없으면 언제나 보이는 두 화면만 있다", async () => {
    await openMenu();

    expect(names()).toEqual(["개발 대안 비교", "자료 품질과 이용 조건"]);
  });

  it.each([
    ["연결에 실패해도", {}],
    ["서버 오류여도", { [ROUTE]: () => jsonResponse({}, { status: 500 }) }],
    ["이 주소를 모르는 서버(404)여도", { [ROUTE]: () => jsonResponse({}, { status: 404 }) }],
  ])("기능 상태를 %s 메뉴는 열리고 자료 품질은 보인다", async (_, routes) => {
    stubFetch(routes);
    const user = userEvent.setup();
    render(<ScreensMenu align="start" />);
    await act(async () => undefined);
    await user.click(button());

    expect(names()).toEqual(["개발 대안 비교", "자료 품질과 이용 조건"]);
  });

  it("답을 받기 전에 열어도 자료 품질은 있고, 받으면 나머지가 더해진다", async () => {
    let finish: (response: Response) => void = () => undefined;
    stubFetch({ [ROUTE]: () => new Promise<Response>((resolve) => (finish = resolve)) });
    const user = userEvent.setup();
    render(<ScreensMenu align="start" />);
    await user.click(button());
    expect(names()).toEqual(["개발 대안 비교", "자료 품질과 이용 조건"]);

    await act(async () => finish(jsonResponse(statuses({ graph: "available" }))));
    await waitFor(() => expect(names()).toEqual(["개발 대안 비교", "유산의 관계 찾아보기", "자료 품질과 이용 조건"]));
  });
});

describe("다른 화면 메뉴: 닫기와 자판", () => {
  it("Esc를 누르면 닫히고 초점이 단추로 가며, 그 Esc는 바깥으로 넘기지 않는다", async () => {
    serve();
    const user = userEvent.setup();
    const outer = vi.fn();
    render(
      <div onKeyDown={(event) => event.key === "Escape" && outer(event.defaultPrevented)}>
        <ScreensMenu align="start" />
      </div>,
    );
    await act(async () => undefined);
    await user.click(button());
    within(menu()).getByRole("link", { name: "자료 품질과 이용 조건" }).focus();

    await user.keyboard("{Escape}");

    expect(queryMenu()).not.toBeInTheDocument();
    expect(button()).toHaveFocus();
    expect(outer).not.toHaveBeenCalled();

    // 닫혀 있을 때의 Esc는 그대로 넘긴다(지도의 패널이 닫힌다).
    await user.keyboard("{Escape}");
    expect(outer).toHaveBeenCalledWith(false);
  });

  it("단추에서 Esc를 눌러도 닫힌다", async () => {
    const { user } = await openMenu();

    await user.keyboard("{Escape}");

    expect(queryMenu()).not.toBeInTheDocument();
    expect(button()).toHaveFocus();
  });

  it("열려 있는 동안만 패널 표시(data-panel-id)를 붙인다. 그리는 중의 Esc 처리가 건드리지 않는다", async () => {
    const { user } = await openMenu();
    const root = button().parentElement!;
    expect(root).toHaveAttribute("data-panel-id", "screens");

    await user.click(button());
    expect(root).not.toHaveAttribute("data-panel-id");
  });

  it("바깥의 글자를 눌러도 닫힌다(초점을 받지 않는 곳)", async () => {
    const { user } = await openMenu();

    await user.click(screen.getByText("바깥 글"));

    expect(queryMenu()).not.toBeInTheDocument();
  });

  it("누름의 기본 동작을 막는 곳(지도)을 눌러도 닫힌다", async () => {
    const { user } = await openMenu();
    const outside = screen.getByText("바깥 글");
    outside.addEventListener("mousedown", (event) => event.preventDefault());

    await user.click(outside);

    // 누름의 기본 동작을 막으면 초점은 옮겨 가지 않는다. 그래도 닫힌다.
    expect(button()).toHaveFocus();
    expect(queryMenu()).not.toBeInTheDocument();
  });

  it("목록의 빈 곳을 눌러도 닫히지 않고, 초점이 메뉴 안에 남아 Esc로 닫는다", async () => {
    const { user } = await openMenu();

    await user.click(within(menu()).getByRole("list"));
    expect(menu()).toBeVisible();
    expect(menu()).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(queryMenu()).not.toBeInTheDocument();
    expect(button()).toHaveFocus();
  });

  it("Tab으로 마지막 항목을 지나 메뉴 밖으로 나가면 닫힌다. 안에서 옮길 때는 열린 채다", async () => {
    const { user } = await openMenu(statuses({ graph: "available" }));
    const [first, second, last] = within(menu()).getAllByRole("link");

    await user.tab();
    expect(first).toHaveFocus();
    await user.tab();
    expect(second).toHaveFocus();
    await user.tab();
    expect(last).toHaveFocus();
    expect(menu()).toBeVisible();

    await user.tab();
    expect(screen.getByRole("button", { name: "바깥 단추" })).toHaveFocus();
    expect(queryMenu()).not.toBeInTheDocument();
  });

  it("항목을 고르면 닫히고 이동은 막지 않는다", async () => {
    const { user } = await openMenu(statuses({ graph: "available" }), "/oldmap/");

    await user.click(within(menu()).getByRole("link", { name: "유산의 관계 찾아보기" }));

    expect(queryMenu()).not.toBeInTheDocument();
    expect(prevented.at(-1)).toBe(false);
  });

  it("지금 화면의 항목을 고르면 어디로도 가지 않고 닫히며 초점이 단추로 간다", async () => {
    const { user } = await openMenu(statuses({ graph: "available" }), "/graph/");

    await user.click(within(menu()).getByRole("link", { name: "유산의 관계 찾아보기" }));

    expect(prevented.at(-1)).toBe(true);
    expect(queryMenu()).not.toBeInTheDocument();
    expect(button()).toHaveFocus();
  });

  it("지금 화면의 항목도 새 탭으로 여는 누름은 막지 않는다", async () => {
    await openMenu(statuses(), "/quality/");

    fireEvent.click(within(menu()).getByRole("link", { name: "자료 품질과 이용 조건" }), { ctrlKey: true });

    expect(prevented.at(-1)).toBe(false);
    expect(queryMenu()).not.toBeInTheDocument();
  });
});
