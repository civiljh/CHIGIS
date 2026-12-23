/** 과거 지도 정보를 불러와 저장소에 담는다. 다시 부르면 앞 요청은 버린다. */
import { ApiError, getHistoryMap, isAbortError } from "@/lib/api";
import { historyMessages } from "./messages.ko";
import { useHistoryStore } from "./store";

let current: AbortController | null = null;

/** 한 번 받은 정보는 바뀌지 않으므로 다시 받지 않는다. */
export async function loadHistoryMap(): Promise<void> {
  const { load } = useHistoryStore.getState();
  if (load.status === "ready") return;
  current?.abort();
  const controller = new AbortController();
  current = controller;
  // 다시 시도하는 동안에는 오류 알림을 그대로 두어 묶음이 사라지지 않게 한다.
  useHistoryStore.setState({ load: load.status === "error" ? { ...load, retrying: true } : { status: "loading" } });
  try {
    const { map } = await getHistoryMap({ signal: controller.signal });
    if (controller.signal.aborted) return;
    useHistoryStore.setState({ load: map ? { status: "ready", map } : { status: "absent" } });
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return;
    if (!(error instanceof ApiError)) console.error("과거 지도 정보를 불러오지 못했습니다.", error);
    const message = error instanceof ApiError ? error.message : historyMessages.loadFailed;
    useHistoryStore.setState({ load: { status: "error", message, retrying: false } });
  }
}

export function cancelHistoryMapLoad(): void {
  current?.abort();
  current = null;
}
