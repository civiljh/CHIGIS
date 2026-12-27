import { useLayoutEffect, useRef, type MouseEvent, type ReactNode } from "react";
import { Button } from "@/components/button";
import { messages } from "@/lib/messages";
import type { PanelId } from "@/lib/panels";

interface SidePanelProps {
  id: PanelId;
  side: "left" | "right";
  title: string;
  open: boolean;
  /** 사용자가 직접 여닫은 적이 있는지. 아니면 좁은 화면에서 처음 그릴 때부터 닫아 둔다(깜빡임 방지). */
  explicit: boolean;
  onClose: (event: MouseEvent<HTMLButtonElement>) => void;
  /** 안의 조작이 모두 잠긴 동안에도 키보드로 스크롤할 수 있게 내용 영역이 초점을 받는다. */
  scrollFocusable?: boolean | undefined;
  children: ReactNode;
}

// 1024px 이상: 지도 옆에 붙는 도킹 패널. 미만: 지도 위로 겹쳐 열린다.
const SIDE_CLASSES = {
  left: "left-0 w-[264px] border-r",
  right: "right-0 w-[360px] border-l",
} as const;

/** 다른 화면에 다녀와도 패널의 보던 자리를 둔다. 메모리에만 두어 새로 고치면 처음부터다. */
const scrollPositions = new Map<PanelId, number>();

export function SidePanel({ id, side, title, open, explicit, onClose, scrollFocusable = false, children }: SidePanelProps) {
  const titleId = `panel-${id}-title`;
  const body = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const saved = scrollPositions.get(id);
    if (body.current && saved) body.current.scrollTop = saved;
  }, [id]);
  return (
    <aside
      id={`panel-${id}`}
      data-panel-id={id}
      data-explicit={explicit}
      hidden={!open}
      aria-labelledby={titleId}
      className={`absolute inset-y-0 z-20 flex max-w-full flex-col border-line bg-surface shadow-lg max-lg:data-[explicit=false]:hidden lg:static lg:z-auto lg:shrink-0 lg:shadow-none ${SIDE_CLASSES[side]}`}
    >
      <div className="flex h-10 shrink-0 items-center justify-between gap-2 border-b border-line pl-3 pr-2">
        <h2 id={titleId} data-panel-title={id} tabIndex={-1} className="text-[15px] font-semibold">
          {title}
        </h2>
        <Button onClick={onClose}>{messages.panel.close}</Button>
      </div>
      {/* 초점 표시는 패널 밖에서 잘리지 않게 안쪽에 그린다. */}
      {/* relative: 안의 sr-only(절대 위치)가 바깥 화면을 늘려 프로그램의 스크롤이 도구 막대까지 밀지 않게 한다. */}
      <div
        ref={body}
        onScroll={(event) => scrollPositions.set(id, event.currentTarget.scrollTop)}
        {...(scrollFocusable ? { tabIndex: 0, role: "group", "aria-labelledby": titleId } : {})}
        className="relative min-h-0 flex-1 overflow-y-auto p-3 text-[14px] focus-visible:-outline-offset-2"
      >
        {children}
      </div>
    </aside>
  );
}
