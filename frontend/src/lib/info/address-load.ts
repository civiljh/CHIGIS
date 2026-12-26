/**
 * 주소 자료의 요약을 불러와 담는다. "한계점"과 "자료 출처"가 함께 쓰며, 둘 가운데 하나를 처음 펼 때 한 번 요청한다.
 * 문장은 담지 않고 상태만 담는다(그릴 때 문장을 만든다).
 */
import { create } from "zustand";
import { ApiError, isAbortError } from "@/lib/api";
import { getAddressSummary, type AddressSummary } from "@/lib/api/address-summary";
import { currentLanguage, type Language } from "@/lib/i18n/language";

export type AddressLoad =
  | { status: "idle" | "loading" }
  /** 주소 자료를 만들지 않았거나 이 기능이 없는 서버. 화면에 아무것도 두지 않는다. */
  | { status: "absent" }
  | { status: "ready"; summary: AddressSummary }
  | { status: "error"; retrying: boolean };

export const useAddressSummaryStore = create<{ load: AddressLoad }>(() => ({ load: { status: "idle" } }));

let current: AbortController | null = null;
/** 마지막으로 요청한 언어 */
let requested: Language | null = null;

async function load(): Promise<void> {
  current?.abort();
  const controller = new AbortController();
  current = controller;
  requested = currentLanguage();
  // 받아 둔 요약이 있으면 언어만 바꿔 다시 받는 것이라, 받지 못해도 그대로 둔다.
  const quiet = useAddressSummaryStore.getState().load.status === "ready";
  try {
    const { result } = await getAddressSummary({ signal: controller.signal });
    if (controller.signal.aborted) return;
    useAddressSummaryStore.setState({ load: result ? { status: "ready", summary: result } : { status: "absent" } });
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return;
    if (!(error instanceof ApiError)) console.error("주소 자료의 정보를 불러오지 못했습니다.", error);
    if (quiet) return;
    useAddressSummaryStore.setState({ load: { status: "error", retrying: false } });
  }
}

/** 처음 한 번만 요청한다. 실패한 뒤에는 "다시 시도"만 다시 요청한다(묶음을 접었다 펴도 되풀이하지 않는다). */
export function requestAddressSummary(): void {
  if (useAddressSummaryStore.getState().load.status !== "idle") return;
  useAddressSummaryStore.setState({ load: { status: "loading" } });
  void load();
}

export function retryAddressSummary(): void {
  const { load: state } = useAddressSummaryStore.getState();
  if (state.status !== "error" || state.retrying) return;
  // 다시 시도하는 동안에는 오류 알림을 그대로 두어 자리가 사라지지 않게 한다.
  useAddressSummaryStore.setState({ load: { status: "error", retrying: true } });
  void load();
}

/** 언어가 바뀌었으면 받은(받는 중인) 요약을 지금 언어로 다시 받는다. 실패 알림의 문장은 그릴 때 만든다. */
export function refreshAddressSummary(): void {
  const { status } = useAddressSummaryStore.getState().load;
  if ((status === "ready" || status === "loading") && requested !== null && requested !== currentLanguage()) {
    void load();
  }
}

/** 시험에서만 쓴다. 다음 `requestAddressSummary`가 다시 요청하게 한다. */
export function resetAddressSummary(): void {
  current?.abort();
  current = null;
  useAddressSummaryStore.setState({ load: { status: "idle" } });
}
