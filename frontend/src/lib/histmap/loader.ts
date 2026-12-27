/** 과거 지도 정보를 불러와 저장소에 담는다. 다시 부르면 앞 요청은 버린다. */
import { ApiError, getHistoryMap, isAbortError } from "@/lib/api";
import { currentLanguage, type Language } from "@/lib/i18n/language";
import { historyMessages } from "./messages";
import { useHistoryStore, type HistoryLoad } from "./store";

let current: AbortController | null = null;
/** 마지막으로 요청한 언어 */
let requested: Language | null = null;
/** 지금 담아 둔 답의 언어 */
let shown: Language | null = null;

/** 한 번 받은 정보는 바뀌지 않으므로 다시 받지 않는다(언어가 바뀌면 `refreshHistoryMap`이 받는다). */
export async function loadHistoryMap(): Promise<void> {
  const { load } = useHistoryStore.getState();
  if (load.status === "ready") return;
  // 다시 시도하는 동안에는 오류 알림을 그대로 두어 묶음이 사라지지 않게 한다.
  useHistoryStore.setState({ load: load.status === "error" ? failed(() => load.message, true) : { status: "loading" } });
  await request();
}

/** 언어가 바뀌었으면 과거 지도 정보를 지금 언어로 조용히 다시 받는다. */
export async function refreshHistoryMap(): Promise<void> {
  const { status } = useHistoryStore.getState().load;
  if (status === "idle" || status === "absent" || requested === null || requested === currentLanguage()) return;
  await request();
}

/** 오류 알림. 문장은 읽는 순간의 언어로 준다. */
function failed(read: () => string, retrying: boolean): HistoryLoad {
  return {
    status: "error",
    retrying,
    get message() {
      return read();
    },
  };
}

async function request(): Promise<void> {
  current?.abort();
  const controller = new AbortController();
  current = controller;
  const language = currentLanguage();
  requested = language;
  // 받아 둔 것이 있으면 언어만 바꿔 다시 받는 것이라, 받지 못해도 그대로 둔다.
  const quiet = useHistoryStore.getState().load.status === "ready";
  try {
    const { map } = await getHistoryMap({ signal: controller.signal });
    if (controller.signal.aborted) return;
    shown = language;
    useHistoryStore.setState({ load: map ? { status: "ready", map } : { status: "absent" } });
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return;
    if (!(error instanceof ApiError)) console.error("과거 지도 정보를 불러오지 못했습니다.", error);
    if (quiet) return;
    useHistoryStore.setState({
      load: failed(() => (error instanceof ApiError ? error.message : historyMessages.loadFailed), false),
    });
  }
}

export function cancelHistoryMapLoad(): void {
  current?.abort();
  current = null;
  // 끊긴 요청의 언어를 받은 것으로 치지 않는다.
  if (shown !== null) requested = shown;
}
