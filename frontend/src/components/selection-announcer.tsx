import { formatScore } from "@/lib/format";
import { messages } from "@/lib/messages.ko";
import { useMapStore, type SelectionState } from "@/lib/store";

/** 세 지표를 합치지 않고 따로 읽는다. */
function announcement(selection: SelectionState): string {
  if (selection.status === "notice" || selection.status === "error") return selection.message;
  if (selection.status !== "ready") return "";
  const { risk, confidence, uncertainty, heritage } = selection.cell;
  const names = messages.analysis.options;
  const items = [
    [names.risk, risk],
    [names.confidence, confidence],
    [names.uncertainty, uncertainty],
  ] as const;
  const spoken = items.map(([name, value]) => messages.cell.scoreOf(name, formatScore(value.score), value.label));
  if (heritage.overlaps.length > 0) spoken.unshift(messages.cell.overlaps);
  return messages.cell.announce(spoken);
}

/** 지도를 눌러 고른 결과를 화면 낭독기에 알린다. 알림 영역은 언제나 있어야 바뀐 내용을 읽는다. */
export function SelectionAnnouncer() {
  const text = useMapStore((state) => announcement(state.selection));
  return (
    <div aria-live="polite" className="sr-only">
      {text}
    </div>
  );
}
