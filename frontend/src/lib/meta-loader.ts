/** 분석 정보를 불러와 저장소에 담는다. 다시 부르면 앞 요청은 버린다. 언어가 바뀌면 `refreshMeta`로 다시 받는다. */
import { ApiError, getMeta, isAbortError } from "@/lib/api";
import { currentLanguage, type Language } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";
import { useMapStore, type MetaState } from "@/lib/store";

let current: AbortController | null = null;
/** 마지막으로 요청한 언어 */
let requested: Language | null = null;
/** 지금 보이는 분석 정보의 언어 */
let shown: Language | null = null;

/** 문장은 읽는 순간의 언어로 준다(화면이 만든 문장도 언어를 바꾸면 따라 바뀐다). */
function failed(kind: Extract<MetaState, { status: "error" }>["kind"], read: () => string): MetaState {
  return {
    status: "error",
    kind,
    get message() {
      return read();
    },
  };
}

function failure(error: unknown): MetaState {
  if (!(error instanceof ApiError)) {
    console.error("분석 정보를 불러오지 못했습니다.", error);
    return failed("server", () => messages.analysis.loadFailed);
  }
  const { kind, code } = error;
  const message = () => error.message;
  if (kind === "server" && code === "data_not_ready") return failed("not_ready", message);
  if (kind === "network" || kind === "timeout") return failed("network", message);
  return failed(kind, message);
}

async function request(): Promise<void> {
  current?.abort();
  const controller = new AbortController();
  current = controller;
  const language = currentLanguage();
  requested = language;
  // 받아 둔 분석 정보가 있으면 언어만 바꿔 다시 받는 것이라, 받지 못해도 그대로 둔다.
  const quiet = useMapStore.getState().metaState.status === "ready";
  try {
    const meta = await getMeta({ signal: controller.signal });
    if (controller.signal.aborted) return;
    shown = language;
    useMapStore.setState({ metaState: { status: "ready", meta } });
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return;
    if (!quiet) useMapStore.setState({ metaState: failure(error) });
  }
}

export async function loadMeta(): Promise<void> {
  useMapStore.setState({ metaState: { status: "loading" } });
  await request();
}

/** 지도 화면을 열 때. 다녀온 것이면 받아 둔 것을 둔 채 조용히 다시 받는다. */
export async function openMeta(): Promise<void> {
  if (useMapStore.getState().metaState.status === "ready") await request();
  else await loadMeta();
}

/** 언어가 바뀌었으면 분석 정보를 지금 언어로 조용히 다시 받는다. 받는 동안 보이던 것을 둔다. */
export async function refreshMeta(): Promise<void> {
  if (requested !== null && requested !== currentLanguage()) await request();
}

export function cancelMetaLoad(): void {
  current?.abort();
  current = null;
  // 끊긴 요청의 언어를 받은 것으로 치지 않는다.
  if (shown !== null) requested = shown;
}
