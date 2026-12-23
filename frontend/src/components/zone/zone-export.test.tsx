/** 시험 자료의 좌표, 이름, 분석 수치는 지어낸 것이다(data_status "simulated"). */
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { analyzeZone } from "@/lib/api";
import { ZonePanel } from "@/components/zone/zone-panel";
import { downloadFile } from "@/lib/zone/geojson/download";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE } from "@/lib/zone/testing";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof Api>();
  return { ...original, analyzeZone: vi.fn() };
});
vi.mock("@/lib/zone/geojson/download", () => ({ downloadFile: vi.fn() }));

const analyze = vi.mocked(analyzeZone);
const download = vi.mocked(downloadFile);
const state = () => useZoneStore.getState();

beforeEach(() => {
  state().reset();
  window.localStorage.clear();
  analyze.mockReset();
  analyze.mockResolvedValue(makeZoneAnalysis());
  download.mockReset();
});

function seed(count = 1) {
  state().load(window.localStorage);
  return Array.from({ length: count }, (_, index) => {
    const id = state().addZone(index % 2 === 0 ? SQUARE : OTHER_SQUARE)!;
    state().setCondition(id, "developmentType", "housing");
    return id;
  });
}

function renderPanel() {
  render(<ZonePanel meta={makeMeta()} onShowOnMap={vi.fn()} onOpenCell={vi.fn()} getMapCenter={() => null} />);
  return userEvent.setup();
}

const oneButton = () => screen.getByRole("button", { name: "이 구역 내보내기" });
const allButton = () => screen.getByRole("button", { name: "모든 구역 내보내기" });
const NO_RESULT = "분석 결과 없이 모양과 조건만 내보냅니다.";

interface Written {
  features: { properties: Record<string, unknown> }[];
}
const lastFile = (): Written => JSON.parse(download.mock.calls.at(-1)![0]) as Written;

describe("내보내기", () => {
  it("구역이 없으면 내보내기가 없다", () => {
    renderPanel();

    expect(screen.queryByRole("button", { name: /내보내기/ })).not.toBeInTheDocument();
  });

  it("분석 전에는 결과 없이 내보낸다고 적고, 조건과 모양만 담는다", async () => {
    seed();
    const user = renderPanel();
    expect(screen.getByText(NO_RESULT)).toBeVisible();

    await user.click(oneButton());

    const [, name, type] = download.mock.calls[0]!;
    expect(name).toMatch(/^chigis-zones-\d{4}-\d{2}-\d{2}\.geojson$/);
    expect(type).toBe("application/geo+json");
    expect(lastFile().features).toHaveLength(1);
    expect(lastFile().features[0]!.properties).not.toHaveProperty("risk_mean");
    expect(lastFile().features[0]!.properties).toMatchObject({ name: "구역 1", development_type: "housing" });
    expect(screen.getByText("구역 1개를 GeoJSON 파일로 내보냈습니다.")).toBeVisible();
  });

  it("분석한 뒤에는 결과를 담고, 값이 바뀌어 결과가 오래되면 다시 뺀다", async () => {
    const [id] = seed();
    const user = renderPanel();
    await user.click(screen.getByRole("button", { name: /^분석/ }));
    await screen.findByRole("region", { name: "분석 결과" });

    expect(screen.queryByText(NO_RESULT)).not.toBeInTheDocument();
    await user.click(oneButton());
    expect(lastFile().features[0]!.properties).toMatchObject({ risk_mean: 71.2, data_status: "simulated" });

    act(() => state().setCondition(id!, "buildingArea", "10"));

    expect(screen.getByText(NO_RESULT)).toBeVisible();
    await user.click(oneButton());
    expect(lastFile().features[0]!.properties).not.toHaveProperty("risk_mean");
    expect(lastFile().features[0]!.properties).not.toHaveProperty("analysis_id");
    expect(lastFile().features[0]!.properties).toMatchObject({ building_area_m2: 10 });
  });

  it("이름을 바꿔도 결과는 그대로 담고, 지금 이름을 쓴다", async () => {
    const [id] = seed();
    const user = renderPanel();
    await user.click(screen.getByRole("button", { name: /^분석/ }));
    await screen.findByRole("region", { name: "분석 결과" });

    act(() => void state().renameZone(id!, "새 이름"));
    await user.click(oneButton());

    expect(lastFile().features[0]!.properties).toMatchObject({ name: "새 이름", risk_mean: 71.2 });
  });

  it("모든 구역을 한 파일에 담고, 결과가 없는 것의 수를 적는다", async () => {
    seed(3);
    const user = renderPanel();
    expect(screen.getByText("분석 결과가 없는 구역 3개는 모양과 조건만 내보냅니다.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: /^분석/ }));
    await screen.findByRole("region", { name: "분석 결과" });

    expect(screen.getByText("분석 결과가 없는 구역 2개는 모양과 조건만 내보냅니다.")).toBeVisible();
    await user.click(allButton());

    expect(lastFile().features.map((item) => "risk_mean" in item.properties)).toEqual([false, false, true]);
    expect(screen.getByText("구역 3개를 GeoJSON 파일로 내보냈습니다.")).toBeVisible();
  });

  it("올바르지 않은 조건은 비워 두었다고 알린다", async () => {
    const [id] = seed();
    state().setCondition(id!, "buildingArea", "-5");
    const user = renderPanel();

    await user.click(oneButton());

    expect(screen.getByText("구역 1개를 GeoJSON 파일로 내보냈습니다. 입력이 올바르지 않은 조건은 비워 두었습니다.")).toBeVisible();
    expect(lastFile().features[0]!.properties).toMatchObject({ building_area_m2: null });
  });

  it("만들지 못하면 그 사실을 알린다", async () => {
    seed();
    download.mockImplementation(() => {
      throw new Error("막힘");
    });
    const user = renderPanel();

    await user.click(oneButton());

    expect(screen.getByText("파일을 만들지 못했습니다. 다시 시도해 주세요.")).toBeVisible();
  });

  it("알림은 화면 낭독기가 읽는 곳에 있고, 구역을 바꾸면 그 구역의 알림은 지운다", async () => {
    const [first] = seed(2);
    const user = renderPanel();
    const group = screen.getByRole("group", { name: "선택한 구역" });

    await user.click(within(group).getByRole("button", { name: "이 구역 내보내기" }));
    expect(screen.getByText("구역 1개를 GeoJSON 파일로 내보냈습니다.")).toHaveAttribute("role", "status");

    await user.click(screen.getByRole("button", { name: "구역 1" }));
    expect(state().selectedId).toBe(first);
    expect(screen.queryByText("구역 1개를 GeoJSON 파일로 내보냈습니다.")).not.toBeInTheDocument();
  });
});
