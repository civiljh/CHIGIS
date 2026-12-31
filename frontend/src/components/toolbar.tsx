import { Button } from "@/components/button";
import { LanguageSwitch } from "@/components/language-switch";
import { ScreensMenu } from "@/components/screens/screens-menu";
import { useLanguage } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";
import type { OpenPanels, PanelId } from "@/lib/panels";
import { zoneMessages } from "@/lib/zone/messages";

interface ToolbarProps {
  open: OpenPanels;
  onToggle: (id: PanelId) => void;
  onFitAll: () => void;
}

/** 360px 화면에서도 버튼과 언어 스위치가 한 줄에 들어가게 안쪽 여백을 줄인다. */
const NARROW = "max-sm:px-2";

interface PanelToggleProps {
  id: PanelId;
  label: string;
  expanded: boolean;
  onToggle: (id: PanelId) => void;
}

function PanelToggle({ id, label, expanded, onToggle }: PanelToggleProps) {
  return (
    <Button
      variant={expanded ? "selected" : "secondary"}
      className={NARROW}
      aria-expanded={expanded}
      aria-controls={`panel-${id}`}
      data-panel-toggle={id}
      onClick={() => onToggle(id)}
    >
      {label}
    </Button>
  );
}

export function Toolbar({ open, onToggle, onFitAll }: ToolbarProps) {
  // 부제는 버튼을 밀어내는 폭에서는 감춘다. 영어 부제가 더 길어 감추는 폭이 더 넓다.
  const tagline = useLanguage() === "en" ? "min-[840px]:inline" : "md:inline";
  return (
    // 480px 이하에서 다른 화면 목록이 이 막대의 폭을 따라 열린다.
    <header className="relative flex h-11 shrink-0 items-center gap-3 border-b border-line bg-surface-2 px-3 max-sm:gap-2 max-sm:px-2">
      <h1 className="flex min-w-0 items-baseline gap-3 whitespace-nowrap">
        <span className="text-base font-semibold">{messages.app.name}</span>
        <span className={`hidden text-[14px] text-ink-2 ${tagline}`}>{messages.app.tagline}</span>
      </h1>
      <div role="group" aria-label={messages.toolbar.label} className="ml-auto flex items-center gap-2 max-sm:gap-1">
        <ScreensMenu align="start" />
        <PanelToggle id="layers" label={messages.toolbar.layers} expanded={open.layers} onToggle={onToggle} />
        <PanelToggle id="zone" label={zoneMessages.panel.title} expanded={open.zone} onToggle={onToggle} />
        {/* 520px 아래에서는 다른 화면 단추와 언어 스위치의 자리를 낸다. 지도 위의 같은 단추는 남는다. */}
        <Button className={`${NARROW} max-[520px]:hidden`} onClick={onFitAll}>
          {messages.toolbar.fitAll}
        </Button>
        <PanelToggle id="info" label={messages.toolbar.info} expanded={open.info} onToggle={onToggle} />
      </div>
      <LanguageSwitch />
    </header>
  );
}
