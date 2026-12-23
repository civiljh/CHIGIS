import { Button } from "@/components/button";
import { messages } from "@/lib/messages.ko";
import type { OpenPanels, PanelId } from "@/lib/panels";
import { zoneMessages } from "@/lib/zone/messages.ko";

interface ToolbarProps {
  open: OpenPanels;
  onToggle: (id: PanelId) => void;
  onFitAll: () => void;
}

/** 360px 화면에서도 버튼 넷이 한 줄에 들어가게 안쪽 여백을 줄인다. */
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
  return (
    <header className="flex h-11 shrink-0 items-center gap-3 border-b border-line bg-surface-2 px-3 max-sm:gap-2 max-sm:px-2">
      <h1 className="flex min-w-0 items-baseline gap-3 whitespace-nowrap">
        <span className="text-base font-semibold">{messages.app.name}</span>
        <span className="hidden text-[14px] text-ink-2 sm:inline">{messages.app.tagline}</span>
      </h1>
      <div role="group" aria-label={messages.toolbar.label} className="ml-auto flex items-center gap-2 max-sm:gap-1">
        <PanelToggle id="layers" label={messages.toolbar.layers} expanded={open.layers} onToggle={onToggle} />
        <PanelToggle id="zone" label={zoneMessages.panel.title} expanded={open.zone} onToggle={onToggle} />
        <Button className={NARROW} onClick={onFitAll}>
          {messages.toolbar.fitAll}
        </Button>
        <PanelToggle id="info" label={messages.toolbar.info} expanded={open.info} onToggle={onToggle} />
      </div>
    </header>
  );
}
