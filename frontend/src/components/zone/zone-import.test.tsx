/** 시험 자료의 좌표와 이름은 지어낸 것이다. */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ZonePanel } from "@/components/zone/zone-panel";
import { useMapStore } from "@/lib/store";
import { boundsOf } from "@/lib/zone/geometry";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE, deferred } from "@/lib/zone/testing";
import { makeMeta } from "@/test-utils/api-fixtures";

const state = () => useZoneStore.getState();

beforeEach(() => {
  state().reset();
  window.localStorage.clear();
  useMapStore.setState({ boundsRequest: null });
});

function renderPanel() {
  const onShowOnMap = vi.fn();
  const { unmount } = render(
    <ZonePanel meta={makeMeta()} onShowOnMap={onShowOnMap} onOpenCell={vi.fn()} getMapCenter={() => null} />,
  );
  return { onShowOnMap, unmount, user: userEvent.setup() };
}

const square = (x: number, y: number, size = 0.002) => {
  const east = Number((x + size).toFixed(8));
  const north = Number((y + size).toFixed(8));
  return [[x, y], [east, y], [east, north], [x, north], [x, y]];
};
const feature = (ring: unknown, properties: unknown = {}) => ({
  type: "Feature",
  properties,
  geometry: { type: "Polygon", coordinates: [ring] },
});
const collection = (...features: unknown[]) => ({ type: "FeatureCollection", features });

/** 이름이 붙은 것, 이름 없는 것, 너무 작은 것, 점 하나 */
const MIXED = collection(
  feature(square(129.31, 35.91), { name: "부지 가" }),
  feature(square(129.32, 35.92)),
  feature(square(129.33, 35.93, 0.00005), { name: "너무 작은 것" }),
  { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [129.3, 35.9] } },
);

const fileOf = (value: unknown, name = "zones.geojson") =>
  new File([typeof value === "string" ? value : JSON.stringify(value)], name, { type: "application/geo+json" });

const toggle = () => screen.getByRole("button", { name: "파일에서 가져오기" });
const input = () => document.querySelector<HTMLInputElement>('input[type="file"]')!;
const list = () => screen.getByRole("list", { name: "가져올 면" });
const boxes = () => within(list()).getAllByRole("checkbox") as HTMLInputElement[];
const box = (name: string | RegExp) => within(list()).getByRole("checkbox", { name }) as HTMLInputElement;
const addButton = () => screen.getByRole("button", { name: "선택한 구역 추가" });
/** 가져오기 칸의 알림 */
const importStatus = () => toggle().parentElement!.querySelector('[role="status"]')!;

async function open(user: ReturnType<typeof userEvent.setup>, value: unknown = MIXED, name?: string) {
  await user.click(toggle());
  await user.upload(input(), fileOf(value, name));
  await waitFor(() => expect(importStatus().textContent).not.toBe("파일을 읽는 중입니다."));
}

function seed(count: number) {
  state().load(window.localStorage);
  for (let index = 0; index < count; index += 1) state().addZone(SQUARE);
}

describe("파일에서 가져오기: 고르기와 목록", () => {
  it("펼치면 안내와 버튼을 보이고, 고르기 전에는 아무것도 없다", async () => {
    const { user } = renderPanel();
    expect(toggle()).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle());

    expect(screen.getByText(/경위도\(EPSG:4326\)로 내보낸 파일의 면/)).toBeVisible();
    expect(screen.getByRole("button", { name: "파일 고르기" })).toBeEnabled();
    expect(input()).toHaveAttribute("accept", ".geojson,.json");
    expect(input()).not.toBeVisible();
    expect(screen.queryByRole("list", { name: "가져올 면" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("고르기 버튼은 숨은 입력을 연다", async () => {
    const { user } = renderPanel();
    await user.click(toggle());
    const click = vi.spyOn(input(), "click");

    await user.click(screen.getByRole("button", { name: "파일 고르기" }));

    expect(click).toHaveBeenCalledOnce();
  });

  it("읽은 뒤 바로 더하지 않고 이름, 어림한 면적, 쓸 수 있는지를 보인다", async () => {
    const { user } = renderPanel();

    await open(user);

    expect(state().zones).toEqual([]);
    expect(importStatus()).toHaveTextContent("파일에서 면 3개를 찾았습니다.");
    expect(screen.getByText("면이 아니어서 건너뛴 것: 점 1개")).toBeVisible();
    expect(screen.getByText("남은 자리 10개 · 고른 것 2개")).toBeVisible();
    expect(boxes().map((item) => [item.checked, item.disabled])).toEqual([
      [true, false],
      [true, false],
      [false, true],
    ]);
    expect(box("부지 가")).toHaveAccessibleDescription(/어림한 면적 [\d,]+㎡\s*추가할 수 있습니다\./);
    expect(box("이름 없음(파일의 2번째 면, 추가할 때 자동 이름)")).toBeInTheDocument();
    expect(box("너무 작은 것")).toHaveAccessibleDescription(/추가할 수 없습니다\. 면적이 100㎡보다 작습니다\./);
  });

  it("쓸 수 있는 것이 없으면 이유를 적고, 목록이 초점을 받는다", async () => {
    const { user } = renderPanel();

    await open(user, collection(feature(square(126.9, 37.5), { name: "밖" })));

    expect(screen.getByText("추가할 수 있는 면이 없습니다.")).toBeVisible();
    expect(box("밖")).toHaveAccessibleDescription(/경주시 밖에 있습니다\./);
    expect(addButton()).toBeDisabled();
    expect(list()).toHaveAttribute("tabindex", "0");
  });

  it("면이 200개를 넘으면 처음 200개만 보이고 적는다", async () => {
    const { user } = renderPanel();
    const many = collection(...Array.from({ length: 205 }, () => feature(square(129.31, 35.91))));

    await open(user, many);

    expect(boxes()).toHaveLength(200);
    expect(screen.getByText("처음 200개만 보입니다.")).toBeVisible();
    expect(importStatus()).toHaveTextContent("면 205개를 찾았습니다.");
    expect(boxes().filter((item) => item.checked)).toHaveLength(10);
  });

  it("파일 고르기를 그만두면(고른 것이 없으면) 상태가 그대로다", async () => {
    const { user } = renderPanel();
    await open(user);

    fireEvent.change(input(), { target: { files: [] } });

    expect(boxes()).toHaveLength(3);
    expect(importStatus()).toHaveTextContent("면 3개를 찾았습니다.");
  });

  it("취소하면 목록을 치우고 고르기 버튼으로 초점을 옮긴다", async () => {
    const { user } = renderPanel();
    await open(user);

    await user.click(screen.getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("list", { name: "가져올 면" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "파일 고르기" })).toHaveFocus();
    expect(state().zones).toEqual([]);
  });

  it("같은 파일을 다시 골라도 읽는다", async () => {
    const { user } = renderPanel();
    const file = fileOf(MIXED);
    await user.click(toggle());
    await user.upload(input(), file);
    await user.click(await screen.findByRole("button", { name: "취소" }));

    await user.upload(input(), file);

    expect(await screen.findByRole("list", { name: "가져올 면" })).toBeVisible();
  });

  it("읽는 중에는 알리고 고르기를 잠근다. 늦게 끝난 앞의 읽기는 버린다", async () => {
    const { user } = renderPanel();
    await user.click(toggle());
    const slow = fileOf(collection(feature(square(129.31, 35.91), { name: "앞" })));
    const gate = deferred<ArrayBuffer>();
    vi.spyOn(slow, "arrayBuffer").mockReturnValue(gate.promise);

    fireEvent.change(input(), { target: { files: [slow] } });
    expect(await screen.findByText("파일을 읽는 중입니다.")).toBeVisible();
    expect(screen.getByRole("button", { name: "파일 고르기" })).toBeDisabled();

    fireEvent.change(input(), { target: { files: [fileOf(collection(feature(square(129.32, 35.92), { name: "뒤" })))] } });
    expect(await screen.findByRole("checkbox", { name: "뒤" })).toBeChecked();
    await act(async () => gate.resolve(new TextEncoder().encode(JSON.stringify(collection(feature(SQUARE.coordinates[0]!, { name: "앞" })))).buffer));

    expect(screen.queryByRole("checkbox", { name: "앞" })).not.toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "뒤" })).toBeInTheDocument();
  });
});

describe("파일에서 가져오기: 더하기", () => {
  it("선택한 것만 더하고, 첫 구역을 골라 지도를 옮기고, 초점과 알림을 맡는다", async () => {
    const { user, onShowOnMap } = renderPanel();
    await open(user);

    await user.click(addButton());

    expect(state().zones.map((zone) => zone.name)).toEqual(["부지 가", "구역 1"]);
    expect(state().selectedId).toBe(state().zones[0]!.id);
    expect(useMapStore.getState().boundsRequest?.bounds).toEqual(boundsOf(state().zones[0]!.geometry));
    // "지도에서 보기"는 좁은 화면에서 패널을 닫으므로 쓰지 않는다.
    expect(onShowOnMap).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "선택한 구역" })).toHaveFocus();
    expect(importStatus()).toHaveTextContent("구역 2개를 추가했습니다.");
    expect(screen.queryByRole("list", { name: "가져올 면" })).not.toBeInTheDocument();
    expect(toggle()).toHaveAttribute("aria-expanded", "true");
  });

  it("체크를 풀면 그 구역은 더하지 않고, 하나도 없으면 더할 수 없다", async () => {
    const { user } = renderPanel();
    await open(user);

    await user.click(box("부지 가"));
    expect(screen.getByText("남은 자리 10개 · 고른 것 1개")).toBeVisible();
    await user.click(box(/이름 없음/));
    expect(addButton()).toBeDisabled();
    await user.click(box(/이름 없음/));
    await user.click(addButton());

    expect(state().zones.map((zone) => zone.name)).toEqual(["구역 1"]);
  });

  it("남은 자리만큼만 골라 둔 채 보이고, 그보다 많이 고르지 못한다", async () => {
    seed(9);
    const { user } = renderPanel();
    await open(user);

    expect(screen.getByText("남은 자리 1개 · 고른 것 1개")).toBeVisible();
    expect(box("부지 가")).toBeChecked();
    expect(box(/이름 없음/)).toBeDisabled();

    await user.click(box("부지 가"));
    expect(box(/이름 없음/)).toBeEnabled();
    await user.click(box(/이름 없음/));
    expect(box("부지 가")).toBeDisabled();
    await user.click(addButton());

    expect(state().zones).toHaveLength(10);
    expect(state().zones.at(-1)?.name).toBe("구역 10");
  });

  it("자리가 없으면 알리고 더할 수 없다", async () => {
    seed(10);
    const { user } = renderPanel();
    await open(user);

    expect(screen.getByText("남은 자리 0개 · 고른 것 0개")).toBeVisible();
    expect(screen.getByText("남은 자리가 없습니다. 구역을 하나 지운 뒤 추가해 주세요.")).toBeVisible();
    expect(boxes().every((item) => item.disabled)).toBe(true);
    expect(addButton()).toBeDisabled();
  });

  it("목록을 보는 동안 자리가 줄면 고른 것도 줄인다", async () => {
    seed(7);
    const { user } = renderPanel();
    await open(user, collection(feature(square(129.31, 35.91)), feature(square(129.32, 35.92)), feature(square(129.33, 35.93))));
    expect(screen.getByText("남은 자리 3개 · 고른 것 3개")).toBeVisible();

    act(() => {
      state().addZone(OTHER_SQUARE);
      state().addZone(OTHER_SQUARE);
    });

    expect(screen.getByText("남은 자리 1개 · 고른 것 1개")).toBeVisible();
    await user.click(addButton());
    expect(state().zones).toHaveLength(10);
  });

  it("이 화면에서 내보낸 파일이면 개발 조건도 채운다", async () => {
    const { user } = renderPanel();
    const exported = collection(
      feature(square(129.31, 35.91), { name: "내보낸 것", source: "CHIGIS", development_type: "road", buffer_m: 700 }),
      feature(square(129.32, 35.92), { name: "틀린 것", source: "CHIGIS", development_type: "castle" }),
    );
    await open(user, exported);

    expect(box("내보낸 것")).toHaveAccessibleDescription(/개발 조건도 가져옵니다\./);
    expect(box("틀린 것")).toHaveAccessibleDescription(/개발 조건이 올바르지 않아 모양과 이름만 가져옵니다\./);
    await user.click(addButton());

    expect(screen.getByLabelText("개발 유형")).toHaveValue("road");
    expect(screen.getByLabelText("주변 거리(m)")).toHaveValue("700");
    expect(state().zones[1]!.form.developmentType).toBe("");
  });

  it("키보드만으로 열고 고르고 더한다", async () => {
    const { user } = renderPanel();
    toggle().focus();
    await user.keyboard("{Enter}");
    await user.tab();
    expect(screen.getByRole("button", { name: "파일 고르기" })).toHaveFocus();
    const click = vi.spyOn(input(), "click");
    await user.keyboard("{Enter}");
    expect(click).toHaveBeenCalled();

    await user.upload(input(), fileOf(MIXED));
    await screen.findByRole("list", { name: "가져올 면" });
    box("부지 가").focus();
    await user.keyboard(" ");
    await user.tab();
    expect(box(/이름 없음/)).toHaveFocus();
    await user.tab();
    expect(addButton()).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(state().zones.map((zone) => zone.name)).toEqual(["구역 1"]);
    expect(screen.getByRole("heading", { name: "선택한 구역" })).toHaveFocus();
  });

  it("이름과 좌표를 콘솔에 남기지 않는다", async () => {
    const logs = [vi.spyOn(console, "log"), vi.spyOn(console, "warn"), vi.spyOn(console, "error"), vi.spyOn(console, "info")];
    const { user } = renderPanel();

    await open(user, "{ 비밀 부지 129.3", "secret.geojson");
    await user.upload(input(), fileOf(MIXED, "secret.geojson"));
    await screen.findByRole("list", { name: "가져올 면" });
    await user.click(addButton());

    expect(logs.flatMap((spy) => spy.mock.calls)).toEqual([]);
  });
});

describe("파일에서 가져오기: 읽지 않는 파일", () => {
  const crs5186 = { ...collection(feature(square(129.31, 35.91))), crs: { type: "name", properties: { name: "urn:ogc:def:crs:EPSG::5186" } } };

  it.each([
    ["5186 좌표계", crs5186, "좌표계가 EPSG:5186인 파일은 읽지 않습니다. QGIS에서 EPSG:4326으로 내보내 주세요."],
    ["투영 좌표", collection(feature([[407655, 369393], [408016, 369402], [408006, 369846], [407655, 369393]])), "경위도가 아닌 좌표로 보입니다."],
    ["뒤바뀐 좌표", collection(feature([[35.9, 129.3], [35.9, 129.31], [35.91, 129.31], [35.9, 129.3]])), "경도와 위도가 뒤바뀐 것으로 보입니다."],
    ["빈 파일", "", "빈 파일입니다."],
    ["손상", "{\"type\":", "파일의 내용을 읽을 수 없습니다."],
    ["다른 형식", { type: "Topology" }, "GeoJSON 형식의 파일이 아닙니다."],
    ["점만", collection({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [129.3, 35.9] } }), "파일에 읽을 수 있는 면이 없습니다.면이 아니어서 건너뛴 것: 점 1개"],
    ["도형 없음", collection(), "파일에 도형이 없습니다."],
  ])("%s: 이유를 알리고 지금 구역과 입력값은 그대로다", async (_, value, message) => {
    seed(1);
    const id = state().zones[0]!.id;
    state().setCondition(id, "buildingArea", "1,234");
    const before = state().zones;
    const { user } = renderPanel();

    await open(user, value);

    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByRole("list", { name: "가져올 면" })).not.toBeInTheDocument();
    expect(state().zones).toBe(before);
    expect(screen.getByLabelText("건축면적(㎡)")).toHaveValue("1,234");
  });

  it("5MB를 넘으면 읽지 않고 알리고, 다시 고르면 알림이 사라진다", async () => {
    const { user } = renderPanel();
    // 크기만 크게 알린다. 고르기 창을 흉내 내는 도구는 같은 File 객체를 넘긴다.
    const big = Object.defineProperty(fileOf(MIXED), "size", { value: 5 * 1024 * 1024 + 1 });
    await user.click(toggle());
    await user.upload(input(), big);
    expect(await screen.findByRole("alert")).toHaveTextContent("파일이 5MB를 넘어 읽지 않았습니다.");

    await user.upload(input(), fileOf(MIXED));

    await screen.findByRole("list", { name: "가져올 면" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("다른 확장자를 골라도(모든 파일 보기) 읽지 않는다", async () => {
    renderPanel();
    await userEvent.setup().click(toggle());

    await userEvent.setup({ applyAccept: false }).upload(input(), fileOf(MIXED, "zones.kml"));

    expect(await screen.findByRole("alert")).toHaveTextContent("GeoJSON 파일(.geojson, .json)만 읽습니다.");
  });
});

describe("화면을 다녀온 가져오기", () => {
  it("펼친 채로 있고 고르던 목록과 선택이 남는다", async () => {
    const view = renderPanel();
    await open(view.user);
    await view.user.click(boxes()[0]!);
    const checked = boxes().map((item) => item.checked);
    view.unmount();

    renderPanel();

    expect(toggle()).toHaveAttribute("aria-expanded", "true");
    expect(boxes().map((item) => item.checked)).toEqual(checked);
  });
});
