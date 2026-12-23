/** 분석 정보를 불러와 저장소에 담는다. 다시 부르면 앞 요청은 버린다. */
import { ApiError, getMeta, isAbortError } from "@/lib/api";
import { messages } from "@/lib/messages.ko";
import { useMapStore, type MetaState } from "@/lib/store";

let current: AbortController | null = null;

function failure(error: unknown): MetaState {
  if (!(error instanceof ApiError)) {
    console.error("분석 정보를 불러오지 못했습니다.", error);
    return { status: "error", kind: "server", message: messages.analysis.loadFailed };
  }
  const { kind, code, message } = error;
  if (kind === "server" && code === "data_not_ready") return { status: "error", kind: "not_ready", message };
  if (kind === "network" || kind === "timeout") return { status: "error", kind: "network", message };
  return { status: "error", kind, message };
}

export async function loadMeta(): Promise<void> {
  current?.abort();
  const controller = new AbortController();
  current = controller;
  useMapStore.setState({ metaState: { status: "loading" } });
  try {
    const meta = await getMeta({ signal: controller.signal });
    if (!controller.signal.aborted) useMapStore.setState({ metaState: { status: "ready", meta } });
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return;
    useMapStore.setState({ metaState: failure(error) });
  }
}

export function cancelMetaLoad(): void {
  current?.abort();
  current = null;
}
