/** 격자 선택. 화면 어디서나 부를 수 있고, 선택하면 "선택한 격자" 패널이 열린다. */
import { DOCKED_QUERY, readMediaQuery } from "@/hooks/use-media-query";
import { ApiError, getCell, getCellAt, isAbortError, type LonLat } from "@/lib/api";
import { messages } from "@/lib/messages.ko";
import { closePanel, openPanel } from "@/lib/panels";
import { useMapStore, type SelectionState } from "@/lib/store";

/** 분석하지 않은 곳이라는 답. 오류가 아니라 안내로 보인다. */
const NOTICE_CODES = new Set(["water_cell", "outside_study_area", "cell_not_found", "data_not_ready"]);

let current: AbortController | null = null;

function failure(target: LonLat | string, error: unknown): SelectionState {
  if (!(error instanceof ApiError)) {
    // 원래 문장에는 좌표나 격자 ID가 있을 수 있어 남기지 않는다.
    console.error("격자 정보를 불러오지 못했습니다.");
    return { status: "error", target, message: messages.cell.loadFailed };
  }
  if (error.kind === "server" && NOTICE_CODES.has(error.code ?? "")) {
    return { status: "notice", target, message: error.message };
  }
  return { status: "error", target, message: error.message };
}

/** 좌표나 격자 ID의 격자를 고른다. 앞선 요청은 취소한다. */
export async function selectCell(target: LonLat | string): Promise<void> {
  current?.abort();
  const controller = new AbortController();
  current = controller;
  const docked = readMediaQuery(DOCKED_QUERY, true);
  useMapStore.setState((state) => ({
    selection: { status: "loading", target },
    panels: openPanel(state.panels, "cell", docked),
  }));
  const options = { signal: controller.signal };
  try {
    const cell = typeof target === "string" ? await getCell(target, options) : await getCellAt(target, options);
    if (!controller.signal.aborted) useMapStore.setState({ selection: { status: "ready", target, cell } });
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return;
    useMapStore.setState({ selection: failure(target, error) });
  }
}

/** 선택을 풀고 테두리와 패널을 없앤다. */
export function clearSelection(): void {
  current?.abort();
  current = null;
  useMapStore.setState((state) => ({
    selection: { status: "none" },
    panels: closePanel(state.panels, "cell"),
  }));
}

export async function retrySelection(): Promise<void> {
  const { selection } = useMapStore.getState();
  if (selection.status === "error") await selectCell(selection.target);
}
