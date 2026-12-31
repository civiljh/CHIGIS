import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { LoadedMapLibre } from "@/components/screen-map/screen-map";
import { ALTERNATIVE_SOURCE_ID } from "@/lib/alternatives/map-layers";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { PLAN_KEY_PREFIX } from "@/lib/alternatives/storage";
import { resetAlternativeStore, useAlternativeStore } from "@/lib/alternatives/store";
import type { AlternativeAnalysis, AlternativeRequest, PolygonGeometry } from "@/lib/api";
import { installDialogStub } from "@/lib/compare/testing";
import { setLanguage } from "@/lib/i18n/language";
import { resetHeritageNames } from "@/lib/map/heritage-names";
import type { ConditionField } from "@/lib/zone/conditions";
import { downloadFile } from "@/lib/zone/geojson/download";
import { useZoneStore } from "@/lib/zone/store";
import { zoneMessages } from "@/lib/zone/messages";
import { OTHER_SQUARE, SQUARE } from "@/lib/zone/testing";
import { makeAlternativeAnalysis, makeMeta } from "@/test-utils/api-fixtures";
import {
  addProtocol,
  FakeMap,
  FakeNavigationControl,
  FakeScaleControl,
  setWorkerUrl,
} from "@/test-utils/fake-maplibre";
import { jsonResponse } from "@/test-utils/fetch";
import { installMatchMedia } from "@/test-utils/match-media";
import { AlternativesScreen } from "./alternatives-screen";

vi.mock("@/lib/zone/geojson/download", () => ({ downloadFile: vi.fn() }));

const fakeModule = {
  Map: FakeMap,
  NavigationControl: FakeNavigationControl,
  ScaleControl: FakeScaleControl,
  setWorkerUrl,
  addProtocol,
} as unknown as LoadedMapLibre;
const loadMaplibre = async (): Promise<LoadedMapLibre> => fakeModule;

const STYLE = { version: 8, sources: {}, layers: [{ id: "bg", type: "background" }] };

type Language = "ko" | "en";
type Analyze = (body: AlternativeRequest, language: Language) => Response | Promise<Response>;

/** 요청의 이름을 그대로 담은 응답. `change`로 값을 바꾼다. */
function answer(body: AlternativeRequest, language: Language, change: Partial<AlternativeAnalysis> = {}): Response {
  const zoneNames = body.zones.map((zone) => zone.name);
  return jsonResponse(makeAlternativeAnalysis(change, { name: body.name, zoneNames, language }));
}

function serve({ analyze, meta }: { analyze?: Analyze; meta?: () => Response } = {}) {
  const requests: AlternativeRequest[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = String(input);
    const language = (init?.headers as Record<string, string> | undefined)?.["Accept-Language"] === "en" ? "en" : "ko";
    if (url.includes("/api/v1/meta")) return meta ? meta() : jsonResponse(makeMeta());
    if (url.includes("/api/v1/alternatives/analyze")) {
      const body = JSON.parse(String(init?.body)) as AlternativeRequest;
      requests.push(body);
      return analyze ? analyze(body, language) : answer(body, language);
    }
    if (url.includes("styles/positron")) return jsonResponse(STYLE);
    throw new TypeError(`연결할 수 없음: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, requests };
}

function seed(name: string, geometry: PolygonGeometry, form: Partial<Record<ConditionField, string>> = {}): void {
  const store = useZoneStore.getState();
  store.load(window.localStorage);
  const id = useZoneStore.getState().addZone(geometry)!;
  store.renameZone(id, name);
  for (const [field, value] of Object.entries({ developmentType: "housing", ...form })) {
    store.setCondition(id, field as ConditionField, value as never);
  }
}

function seedTwo(): void {
  seed("황남 1", SQUARE, { excavationDepth: "3" });
  seed("황남 2", OTHER_SQUARE);
}

function open({ width = 1440 }: { width?: number } = {}) {
  installMatchMedia(width);
  const user = userEvent.setup();
  const view = render(<AlternativesScreen loadMaplibre={loadMaplibre} />);
  return { ...view, user };
}

const button = (name: string) => screen.getByRole("button", { name });
const queryButton = (name: string) => screen.queryByRole("button", { name });
const checkbox = (name: string) => screen.getByRole("checkbox", { name });
const comparison = () => screen.getByRole("region", { name: text.table.label });
const table = () => within(comparison()).getByRole("table");
/** 열 머리글의 이름(대안 이름과 기준안 표시) */
const columns = () =>
  within(table())
    .getAllByRole("columnheader")
    .slice(1)
    .map((cell) => cell.textContent);
const named = (action: string, name: string) => text.alternative.buttonName(action, name);
const analyzeButton = (count: number) => button(text.analyze.button(count));

/** 분석 정보를 받아 분석할 수 있게 될 때까지 */
const ready = (count: number) => waitFor(() => expect(analyzeButton(count)).not.toHaveAttribute("aria-disabled"));

/** 지도의 구역 둘로 첫 계획과 대안을 만든다. */
async function createFirst(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("checkbox", { name: "황남 1" }));
  await user.click(checkbox("황남 2"));
  await user.click(button(text.chooser.first));
  await ready(1);
}

async function analyze(user: ReturnType<typeof userEvent.setup>, count: number) {
  await ready(count);
  await user.click(analyzeButton(count));
  await screen.findByText(text.analyze.done);
}

/** 고치기 대화상자를 열어 첫 구역의 굴착 깊이를 바꾸고 닫는다. */
async function setDepth(user: ReturnType<typeof userEvent.setup>, alternative: string, depth: string) {
  await user.click(button(named(text.alternative.edit, alternative)));
  const dialog = screen.getByRole("dialog", { name: text.edit.title(alternative) });
  const field = within(dialog).getAllByLabelText("굴착 깊이(m)")[0]!;
  await user.clear(field);
  await user.type(field, depth);
  await user.click(within(dialog).getByRole("button", { name: text.edit.close }));
}

beforeAll(installDialogStub);

beforeEach(() => {
  resetAlternativeStore();
  useZoneStore.getState().reset();
  resetHeritageNames();
  FakeMap.reset();
  window.localStorage.clear();
  window.sessionStorage.clear();
  vi.mocked(downloadFile).mockClear();
});

describe("처음", () => {
  it("계획도 지도의 구역도 없으면 안내와 지도로 가는 링크를 보인다", async () => {
    serve();
    open();
    expect(await screen.findByText(text.plan.none)).toBeInTheDocument();
    expect(screen.getByText(text.guide.first)).toBeInTheDocument();
    expect(screen.getByText(text.guide.second)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: text.plan.toMap })).toHaveAttribute("href", "/");
    expect(queryButton(text.chooser.first)).not.toBeInTheDocument();
    expect(queryButton(text.plan.create)).not.toBeInTheDocument();
  });

  it("구역을 고르지 않고 누르면 무엇이 빠졌는지 알린다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await user.click(await screen.findByRole("button", { name: text.chooser.first }));
    expect(screen.getByRole("alert")).toHaveTextContent(text.chooser.noneChosen);
    expect(useAlternativeStore.getState().plans).toHaveLength(0);
  });

  it("구역이 없어도 예시 계획을 열면 대안 셋이 보이고, 분석은 누를 때까지 하지 않으며 초점은 분석 단추로 간다", async () => {
    const { requests } = serve();
    const { user } = open();
    const example = await screen.findByRole("button", { name: text.example.open });
    expect(screen.getByText(text.example.intro)).toBeInTheDocument();
    // 지도에서 만들기 → 예시 → 파일 불러오기의 차례
    const order = [screen.getByRole("link", { name: text.plan.toMap }), example, button(text.plan.import)];
    for (const [index, element] of order.slice(1).entries()) {
      expect(order[index]!.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }

    await user.click(example);

    expect(screen.getByText(text.example.opened)).toBeInTheDocument();
    expect(columns()).toEqual([
      `${text.example.both}${text.table.baseline}${text.status.none}`,
      `${text.example.moved}${text.status.none}`,
      `${text.example.onlyZone1}${text.status.none}`,
    ]);
    await waitFor(() => expect(analyzeButton(3)).toHaveFocus());
    expect(requests).toEqual([]);
    // 보통 계획처럼 저장하고, 계획이 생겼으므로 예시 상자는 사라진다.
    const [saved] = useAlternativeStore.getState().plans;
    expect(saved!.name).toBe(text.example.planName);
    expect(window.localStorage.getItem(`${PLAN_KEY_PREFIX}${saved!.id}`)).not.toBeNull();
    expect(screen.queryByText(text.example.intro)).not.toBeInTheDocument();
    expect(queryButton(text.example.open)).not.toBeInTheDocument();
  });
});

describe("대안 만들기와 분석", () => {
  it("지도의 구역을 골라 첫 대안을 만들고, 분석해서 값을 본다", async () => {
    seedTwo();
    const { requests } = serve();
    const { user } = open();
    await createFirst(user);

    expect(columns()).toEqual(["대안 A기준안아직 분석하지 않음"]);
    expect(button(text.alternative.show("대안 A"))).toHaveFocus();
    expect(screen.getByText(text.plan.created("계획 1"))).toBeInTheDocument();

    await analyze(user, 1);
    expect(requests).toHaveLength(1);
    expect(requests[0]).toMatchObject({ name: "대안 A", buffer_m: 500 });
    expect(requests[0]!.zones.map((zone) => [zone.name, zone.conditions.excavation_depth_m])).toEqual([
      ["황남 1", 3],
      ["황남 2", null],
    ]);
    expect(columns()).toEqual(["대안 A기준안"]);
    expect(within(table()).getByText("103,340㎡")).toBeInTheDocument();
    // 다 보냈으면 초점은 분석 단추에 남는다.
    expect(analyzeButton(0)).toHaveFocus();
    expect(analyzeButton(0)).toHaveAttribute("aria-disabled", "true");
  });

  it("복제해 조건을 바꾸면 바뀐 대안만 다시 보낸다", async () => {
    seedTwo();
    const { requests } = serve();
    const { user } = open();
    await createFirst(user);
    await analyze(user, 1);

    await user.click(button(named(text.alternative.duplicate, "대안 A")));
    expect(columns()).toEqual(["대안 A기준안", "대안 B"]);
    expect(button(text.alternative.show("대안 B"))).toHaveFocus();
    // 결과까지 복제하므로 보낼 것이 없다.
    expect(analyzeButton(0)).toHaveAttribute("aria-disabled", "true");

    await setDepth(user, "대안 B", "5");
    expect(button(named(text.alternative.edit, "대안 B"))).toHaveFocus();
    expect(columns()[1]).toBe(`대안 B${text.status.edited}`);

    await analyze(user, 1);
    expect(requests).toHaveLength(2);
    expect(requests[1]).toMatchObject({ name: "대안 B" });
    expect(requests[1]!.zones[0]!.conditions.excavation_depth_m).toBe(5);
    expect(columns()).toEqual(["대안 A기준안", "대안 B"]);
  });

  it("기준안을 바꾸면 차이를 그 대안에 맞춰 다시 센다", async () => {
    seedTwo();
    serve({
      analyze: (body, language) => {
        const base = makeAlternativeAnalysis().alternative;
        return answer(body, language, {
          alternative: { ...base, name: body.name, area_m2: body.name === "대안 A" ? 103_340.5 : 203_340.5 },
        });
      },
    });
    const { user } = open();
    await createFirst(user);
    await user.click(button(named(text.alternative.duplicate, "대안 A")));
    await setDepth(user, "대안 B", "5");
    await analyze(user, 2);

    const area = () => within(table()).getByRole("row", { name: /^합친 면적/ });
    expect(area()).toHaveTextContent("203,340㎡");
    expect(screen.getByText(text.table.diffNote("대안 A"))).toBeInTheDocument();
    expect(area()).toHaveTextContent("+100,000㎡");

    await user.click(button(named(text.alternative.setBaseline, "대안 B")));
    expect(columns()).toEqual(["대안 A", "대안 B기준안"]);
    expect(screen.getByText(text.table.diffNote("대안 B"))).toBeInTheDocument();
    expect(area()).toHaveTextContent("−100,000㎡");
    expect(queryButton(named(text.alternative.setBaseline, "대안 B"))).not.toBeInTheDocument();
  });

  it("422는 그 대안에 적고 다음으로 가며, 고치면 지운다", async () => {
    seedTwo();
    const { requests } = serve({
      analyze: (body, language) =>
        body.name === "대안 A"
          ? jsonResponse(
              {
                error: {
                  code: "invalid_geometry",
                  message: "구역의 모양이 올바르지 않습니다.",
                  details: { zone_index: 1, reason: "선이 서로 엇갈립니다." },
                },
              },
              { status: 422 },
            )
          : answer(body, language),
    });
    const { user } = open();
    await createFirst(user);
    await user.click(button(named(text.alternative.duplicate, "대안 A")));
    await setDepth(user, "대안 B", "5");
    await ready(2);
    await user.click(analyzeButton(2));
    await screen.findByText(`${text.analyze.done} ${text.analyze.rejected(1)}`);
    expect(requests.map((request) => request.name)).toEqual(["대안 A", "대안 B"]);

    const failed = screen.getByText(text.analyze.failedTitle).parentElement!;
    expect(failed).toHaveTextContent(text.analyze.failedZone("황남 2"));
    expect(failed).toHaveTextContent("구역의 모양이 올바르지 않습니다.");
    expect(failed).toHaveTextContent("선이 서로 엇갈립니다.");

    await setDepth(user, "대안 A", "4");
    expect(screen.queryByText(text.analyze.failedTitle)).not.toBeInTheDocument();
  });

  it("429면 멈추고 다시 시도하게 한다", async () => {
    seedTwo();
    let limited = true;
    const { requests } = serve({
      analyze: (body, language) =>
        limited
          ? jsonResponse(
              { error: { code: "rate_limited", message: "요청이 많습니다. 잠시 뒤에 다시 시도하세요." } },
              { status: 429 },
            )
          : answer(body, language),
    });
    const { user } = open();
    await createFirst(user);
    await user.click(analyzeButton(1));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(text.analyze.halted);
    expect(alert).toHaveTextContent("요청이 많습니다. 잠시 뒤에 다시 시도하세요.");
    limited = false;
    await user.click(within(alert).getByRole("button", { name: text.analyze.retry }));
    await screen.findByText(text.analyze.done);
    expect(requests).toHaveLength(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("분석을 그만둘 수 있다", async () => {
    seedTwo();
    serve({ analyze: () => new Promise<Response>(() => undefined) });
    const { user } = open();
    await createFirst(user);
    await user.click(analyzeButton(1));
    await screen.findByText(text.analyze.progress(1, 1));
    expect(analyzeButton(1)).toHaveAttribute("aria-disabled", "true");

    await user.click(button(text.analyze.stop));
    expect(screen.getByText(text.analyze.stopped)).toBeInTheDocument();
    expect(analyzeButton(1)).toHaveFocus();
    expect(queryButton(text.analyze.stop)).not.toBeInTheDocument();
  });
});

describe("분석 정보", () => {
  it("받지 못하면 알리고 저장한 계획은 보이며, 다시 받으면 분석할 수 있다", async () => {
    seedTwo();
    let down = true;
    serve({ meta: () => (down ? jsonResponse({}, { status: 500 }) : jsonResponse(makeMeta())) });
    const { user } = open();
    await user.click(await screen.findByRole("checkbox", { name: "황남 1" }));
    await user.click(button(text.chooser.first));

    expect(await screen.findByText(text.meta.failed)).toBeInTheDocument();
    expect(screen.getByText(text.meta.kept)).toBeInTheDocument();
    expect(columns()).toEqual([`대안 A기준안${text.status.none}`]);
    expect(button(zoneMessages.conditions.analyze)).toHaveAttribute("aria-disabled", "true");

    down = false;
    await user.click(button(text.meta.retryName));
    await ready(1);
    expect(screen.queryByText(text.meta.failed)).not.toBeInTheDocument();
    expect(analyzeButton(1)).toHaveFocus();
  });
});

describe("지우기", () => {
  it("대안 지우기는 그 자리에서 한 번 묻고, 취소하면 누른 단추로 돌아간다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await user.click(button(named(text.alternative.duplicate, "대안 A")));

    await user.click(button(named(text.alternative.remove, "대안 B")));
    expect(screen.getByRole("group", { name: text.alternative.removeConfirm("대안 B") })).toBeInTheDocument();
    expect(button(text.alternative.cancel)).toHaveFocus();
    await user.click(button(text.alternative.cancel));
    expect(button(named(text.alternative.remove, "대안 B"))).toHaveFocus();

    await user.click(button(named(text.alternative.remove, "대안 A")));
    await user.click(button(text.alternative.confirmRemove));
    // 기준안을 지우면 첫 대안이 기준안이 된다.
    expect(columns()).toEqual([`대안 B기준안${text.status.none}`]);
    expect(button(text.alternative.show("대안 B"))).toHaveFocus();

    await user.click(button(named(text.alternative.remove, "대안 B")));
    await user.click(button(text.alternative.confirmRemove));
    expect(screen.getByText(text.plan.empty)).toHaveFocus();
    expect(screen.queryByRole("region", { name: text.table.label })).not.toBeInTheDocument();
  });

  it("계획 지우기도 한 번 묻는다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await user.click(button(text.plan.remove));
    await user.click(button(text.plan.confirmRemove));
    expect(screen.getByText(text.plan.removed("계획 1"))).toBeInTheDocument();
    expect(screen.getByText(text.plan.none)).toBeInTheDocument();
    expect(button(text.plan.import)).toHaveFocus();
    expect(Object.keys(window.localStorage).filter((key) => key.startsWith(PLAN_KEY_PREFIX))).toEqual([]);
  });
});

describe("버전", () => {
  it("남긴 버전을 읽기 전용으로 보고, 되돌린다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await analyze(user, 1);

    await user.click(button(text.versions.save));
    expect(screen.getByText(text.versions.saved("버전 1"))).toBeInTheDocument();
    await setDepth(user, "대안 A", "5");
    expect(columns()).toEqual([`대안 A기준안${text.status.edited}`]);

    await user.click(button(named(text.versions.view, "버전 1")));
    expect(screen.getByText(text.versions.viewing("버전 1"))).toBeInTheDocument();
    expect(within(table()).getByText("103,340㎡")).toBeInTheDocument();
    expect(queryButton(named(text.alternative.edit, "대안 A"))).not.toBeInTheDocument();
    expect(queryButton(text.analyze.button(1))).not.toBeInTheDocument();
    expect(queryButton(text.versions.save)).not.toBeInTheDocument();

    await user.click(button(named(text.versions.restore, "버전 1")));
    await user.click(button(text.versions.confirmRestore));
    expect(screen.queryByText(text.versions.viewing("버전 1"))).not.toBeInTheDocument();
    expect(screen.getByText(text.versions.restored("버전 1"))).toBeInTheDocument();
    expect(columns()).toEqual(["대안 A기준안"]);
    expect(button(named(text.versions.view, "버전 1"))).toHaveFocus();
  });

  it("분석하지 않은 대안이 있으면 결과 없이 남는다고 먼저 묻는다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await user.click(button(text.versions.save));
    expect(screen.getByRole("group", { name: text.versions.withoutResult(1) })).toBeInTheDocument();
    await user.click(button(text.versions.confirmSave));
    expect(useAlternativeStore.getState().plans[0]!.versions[0]!.alternatives[0]!.result).toBeNull();
  });
});

describe("언어", () => {
  it("언어를 바꾸면 다시 분석하지 않고 표 전체가 바뀐다", async () => {
    seedTwo();
    const { requests } = serve();
    const { user } = open();
    await createFirst(user);
    await analyze(user, 1);
    expect(requests).toHaveLength(1);

    act(() => setLanguage("en"));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Compare alternatives");
    expect(screen.getByRole("region", { name: "Alternative comparison table" })).toBeInTheDocument();
    expect(within(table()).getByRole("row", { name: /^Combined area/ })).toHaveTextContent("103,340 m²");
    expect(within(table()).getByText("We suggest consulting the responsible authority first, before finalizing the plan.")).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe("Compare alternatives · CHIGIS"));
    expect(requests).toHaveLength(1);
  });
});

describe("좁은 화면", () => {
  it("대안 하나를 골라 값을 세로로 보고, 단추는 고른 대안의 것만 둔다", async () => {
    seedTwo();
    serve();
    const { user } = open({ width: 360 });
    await createFirst(user);
    await user.click(button(named(text.alternative.duplicate, "대안 A")));

    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    const pick = screen.getByRole("combobox", { name: text.table.pick });
    expect(pick).toHaveDisplayValue("대안 B");
    expect(queryButton(named(text.alternative.edit, "대안 A"))).not.toBeInTheDocument();

    await user.selectOptions(pick, "대안 A");
    expect(button(named(text.alternative.edit, "대안 A"))).toBeInTheDocument();
    expect(queryButton(named(text.alternative.edit, "대안 B"))).not.toBeInTheDocument();

    await user.click(button(named(text.alternative.remove, "대안 A")));
    await user.click(button(text.alternative.confirmRemove));
    expect(screen.getByRole("combobox", { name: text.table.pick })).toHaveDisplayValue("대안 B");
    expect(button(text.alternative.show("대안 B"))).toHaveFocus();
  });
});

describe("지도", () => {
  it("보는 대안의 구역을 진하게 넣고, 보는 대안을 바꾸면 그 대안에 맞춘다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    const map = FakeMap.last;
    act(() => {
      map.emit("style.load");
      map.emit("idle");
    });
    await user.click(button(named(text.alternative.duplicate, "대안 A")));
    await user.click(button(named(text.alternative.edit, "대안 B")));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: text.edit.removeZoneName("황남 2") }));
    await user.click(within(dialog).getByRole("button", { name: text.edit.close }));

    /** [고른 대안의 구역 수, 다른 대안의 구역 수] */
    const counts = () => {
      const data = map.getSource(ALTERNATIVE_SOURCE_ID)?.data as { features: { properties: { selected: boolean } }[] };
      const selected = data.features.filter((feature) => feature.properties.selected).length;
      return [selected, data.features.length - selected];
    };
    expect(counts()).toEqual([1, 2]);
    const fitted = map.fitBounds.mock.calls.length;
    await user.selectOptions(screen.getByRole("combobox", { name: text.map.picker }), "대안 A");
    expect(counts()).toEqual([2, 1]);
    expect(map.fitBounds.mock.calls.length).toBe(fitted + 1);
  });

  // 두 구역(SQUARE, OTHER_SQUARE)의 범위는 경도 129.3–129.312, 위도 35.9–35.912다.
  it.each([
    [366, 35.9 - 0.012 * 0.25],
    [600, 35.9],
  ])("지도 너비가 %ipx이면 맞출 범위의 남쪽 끝은 %f이다(좁은 지도만 남쪽을 넓힌다)", async (width, south) => {
    const clientWidth = vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(width);
    try {
      seedTwo();
      serve();
      const { user } = open({ width: width + 24 });
      await createFirst(user);
      await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
      act(() => {
        FakeMap.last.emit("style.load");
      });
      await waitFor(() => expect(FakeMap.last.fitBounds).toHaveBeenCalled());
      const [[west, bottom], [east, north]] = FakeMap.last.fitBounds.mock.calls.at(-1)![0] as [
        [number, number],
        [number, number],
      ];
      expect([west, east, north]).toEqual([129.3, 129.312, 35.912]);
      expect(bottom).toBeCloseTo(south, 9);
    } finally {
      clientWidth.mockRestore();
    }
  });
});

describe("표 아래의 말", () => {
  it.each([
    ["ko", "출처: 국가유산청", "자료 출처: 국가유산청 · © OpenStreetMap contributors · 시험용 자료"],
    [
      "en",
      "Source: Korea Heritage Service",
      "Data sources: Korea Heritage Service · © OpenStreetMap contributors · 시험용 자료",
    ],
  ] as const)("%s: 출처 줄은 고지 원문의 앞머리 '%s'를 겹쳐 적지 않는다", async (language, attribution, line) => {
    setLanguage(language);
    const meta = makeMeta();
    seedTwo();
    serve({
      meta: () =>
        jsonResponse({
          ...meta,
          sources: meta.sources.map((source) =>
            source.dataset_id === "test_dem"
              ? { ...source, attribution: [attribution, "© OpenStreetMap contributors"] }
              : source,
          ),
        }),
    });
    const { user } = open();
    await createFirst(user);
    await analyze(user, 1);
    const sources = screen.getByText(
      (_, element) => element?.tagName === "P" && (element.textContent ?? "").startsWith(`${text.table.sources}:`),
    );
    expect(sources.textContent).toBe(line);
  });
});

describe("파일", () => {
  it("내보낸 계획을 불러오면 지금 결과는 버리고, 버전의 결과는 파일의 기록으로 남는다", async () => {
    seedTwo();
    serve();
    const { user, container } = open();
    await createFirst(user);
    await analyze(user, 1);
    await user.click(button(text.versions.save));
    await user.click(button(text.plan.export));
    expect(downloadFile).toHaveBeenCalledOnce();
    const [written, fileName] = vi.mocked(downloadFile).mock.calls[0]!;
    expect(fileName).toMatch(/\.json$/);

    const input = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    await user.upload(input, new File([written], fileName, { type: "application/json" }));
    await screen.findByText(text.plan.imported("계획 1"));
    expect(useAlternativeStore.getState().plans).toHaveLength(2);
    expect(columns()).toEqual([`대안 A기준안${text.status.none}`]);
    expect(screen.getByText(text.versions.fromFile)).toBeInTheDocument();
  });

  it("계획 파일이 아니면 까닭을 알린다", async () => {
    serve();
    const { user, container } = open();
    await screen.findByText(text.plan.none);
    const input = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    await user.upload(input, new File(['{"format":"other"}'], "other.json", { type: "application/json" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text.importing.notPlan);
  });

  it("읽지 못한 계획은 원래 글을 받거나 지울 수 있다", async () => {
    window.localStorage.setItem(`${PLAN_KEY_PREFIX}p-broken`, "{깨진 글");
    serve();
    const { user } = open();
    expect(await screen.findByText(text.unreadable.title(1))).toBeInTheDocument();
    fireEvent.click(button(text.unreadable.downloadName(1)));
    expect(downloadFile).toHaveBeenCalledWith("{깨진 글", "chigis-plan-unreadable-1.json", "application/json");

    await user.click(button(text.unreadable.removeName(1)));
    await user.click(screen.getByRole("button", { name: text.unreadable.remove }));
    expect(window.localStorage.getItem(`${PLAN_KEY_PREFIX}p-broken`)).toBeNull();
    expect(button(text.plan.import)).toHaveFocus();
  });
});

describe("고치기 대화상자", () => {
  const dialog = () => screen.getByRole("dialog");

  it("마지막 구역은 뺄 수 없고 까닭을 적으며, 지도의 구역을 다시 더할 수 있다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await user.click(button(named(text.alternative.edit, "대안 A")));
    expect(within(dialog()).getByRole("heading", { level: 2 })).toHaveFocus();

    await user.click(within(dialog()).getByRole("button", { name: text.edit.removeZoneName("황남 1") }));
    const last = within(dialog()).getByRole("button", { name: text.edit.removeZoneName("황남 2") });
    expect(last).toHaveFocus();
    expect(last).toHaveAttribute("aria-disabled", "true");
    expect(last).toHaveAccessibleDescription(text.edit.lastZone);
    await user.click(last);
    expect(useAlternativeStore.getState().plans[0]!.alternatives[0]!.zones).toHaveLength(1);

    await user.click(within(dialog()).getByRole("checkbox", { name: "황남 1" }));
    await user.click(within(dialog()).getByRole("button", { name: text.edit.addButton }));
    const zones = useAlternativeStore.getState().plans[0]!.alternatives[0]!.zones;
    expect(zones.map((zone) => zone.name)).toEqual(["황남 2", "황남 1"]);
    // 더한 구역은 지도의 구역을 복사한 새 것이다.
    expect(zones[1]!.id).not.toBe(useZoneStore.getState().zones[0]!.id);
  });

  it("모든 구역에 넣기는 적은 칸만 넣고, 틀린 값은 넣지 않는다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await user.click(button(named(text.alternative.edit, "대안 A")));
    const bulk = () => within(dialog()).getByRole("region", { name: text.edit.applyHeading });
    const apply = () => user.click(within(bulk()).getByRole("button", { name: text.edit.apply }));
    const forms = () => useAlternativeStore.getState().plans[0]!.alternatives[0]!.zones.map((zone) => zone.form);

    await apply();
    expect(within(bulk()).getByRole("status")).toHaveTextContent(text.edit.nothingToApply);

    await user.type(within(bulk()).getByLabelText("지상 층수"), "999");
    await apply();
    expect(within(bulk()).getByLabelText("지상 층수")).toHaveFocus();
    expect(within(bulk()).getByLabelText("지상 층수")).toHaveAttribute("aria-invalid", "true");
    expect(forms().map((form) => form.floorsAbove)).toEqual(["", ""]);

    await user.clear(within(bulk()).getByLabelText("지상 층수"));
    await user.type(within(bulk()).getByLabelText("지상 층수"), "3");
    await apply();
    expect(within(bulk()).getByRole("status")).toHaveTextContent(text.edit.applied(2));
    expect(forms().map((form) => [form.developmentType, form.floorsAbove, form.excavationDepth])).toEqual([
      ["housing", "3", "3"],
      ["housing", "3", ""],
    ]);
  });

  it("이름은 쓸 수 있을 때만 저장하고, 주변 거리가 틀리면 분석하지 않는다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    await user.click(button(named(text.alternative.edit, "대안 A")));
    const name = () => within(dialog()).getByLabelText(text.edit.name);
    await user.clear(name());
    expect(name()).toHaveAttribute("aria-invalid", "true");
    await user.tab();
    expect(name()).toHaveValue("대안 A");

    const buffer = within(dialog()).getByLabelText("주변 거리(m)");
    await user.clear(buffer);
    await user.type(buffer, "50");
    expect(buffer).toHaveAttribute("aria-invalid", "true");
    await user.click(within(dialog()).getByRole("button", { name: text.edit.close }));
    expect(columns()).toEqual([`대안 A기준안${text.status.invalid(text.status.invalidBuffer)}`]);
    expect(analyzeButton(0)).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText(text.analyze.upToDate)).toBeInTheDocument();
  });
});

describe("계획", () => {
  it("이름과 메모를 저장하고, 여러 계획 사이를 오간다", async () => {
    seedTwo();
    serve();
    const { user } = open();
    await createFirst(user);
    const name = () => screen.getByLabelText(text.plan.name);
    await user.clear(name());
    await user.type(name(), "동쪽 검토");
    await user.type(screen.getByLabelText(text.plan.memo), "메모");

    await user.click(button(text.plan.create));
    await user.click(checkbox("황남 1"));
    await user.click(button(text.chooser.create));
    expect(screen.getByLabelText(text.plan.name)).toHaveValue("계획 1");

    await user.selectOptions(screen.getByRole("combobox", { name: text.plan.select }), "동쪽 검토");
    expect(name()).toHaveValue("동쪽 검토");
    expect(screen.getByLabelText(text.plan.memo)).toHaveValue("메모");
  });

  it("멈춘 까닭과 다시 시도는 다른 계획에 다녀와도 남는다", async () => {
    seedTwo();
    let finish: (response: Response) => void = () => undefined;
    serve({ analyze: () => new Promise<Response>((resolve) => (finish = resolve)) });
    const { user } = open();
    await createFirst(user);
    await user.click(analyzeButton(1));
    await user.click(button(text.plan.create));
    await user.click(checkbox("황남 1"));
    await user.click(button(text.chooser.create));

    const limited = { error: { code: "rate_limited", message: "요청이 많습니다." } };
    await act(async () => finish(jsonResponse(limited, { status: 429 })));
    // 분석한 계획에서만 알린다.
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: text.plan.select }), "계획 1");
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(text.analyze.halted);
    expect(within(alert).getByRole("button", { name: text.analyze.retry })).toBeInTheDocument();
  });

  it("다른 계획의 분석이 도는 중에는 분석을 누를 수 없고 그만둘 수 있다", async () => {
    seedTwo();
    serve({ analyze: () => new Promise<Response>(() => undefined) });
    const { user } = open();
    await createFirst(user);
    await user.click(analyzeButton(1));
    await user.click(button(text.plan.create));
    await user.click(checkbox("황남 1"));
    await user.click(button(text.chooser.create));
    expect(analyzeButton(1)).toHaveAttribute("aria-disabled", "true");
    await user.click(button(text.analyze.stop));
    // 그만둔 것은 앞의 계획이므로 이 화면에는 알리지 않는다.
    expect(screen.queryByText(text.analyze.stopped)).not.toBeInTheDocument();
    await ready(1);
  });
});

describe("인쇄", () => {
  it("좁은 화면에서도 인쇄할 때는 표로 보인다", async () => {
    seedTwo();
    serve();
    const { user } = open({ width: 360 });
    await createFirst(user);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    act(() => window.dispatchEvent(new Event("beforeprint")));
    expect(table()).toBeInTheDocument();
    act(() => window.dispatchEvent(new Event("afterprint")));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
