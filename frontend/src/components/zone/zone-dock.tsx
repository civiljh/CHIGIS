"use client";

/** 오른쪽 자리의 "개발 구역" 패널. 닫아도 구역과 입력값은 남는다. */
import { SidePanel } from "@/components/side-panel";
import type { Bounds, LonLat } from "@/lib/api";
import { useMapStore } from "@/lib/store";
import { useDrawStore, type DrawingKind } from "@/lib/zone/draw-store";
import { zoneMessages } from "@/lib/zone/messages.ko";
import { ZonePanel } from "./zone-panel";

function mapCenter(): LonLat | null {
  const viewport = useMapStore.getState().viewport;
  return viewport ? { lon: viewport.lng, lat: viewport.lat } : null;
}

interface ZoneDockProps {
  open: boolean;
  explicit: boolean;
  onClose: () => void;
  onShowOnMap: (bounds: Bounds) => void;
  onOpenCell: (cellId: string) => void;
  /** 지도를 만들지 못했으면 둘 다 없다. */
  onStartDrawing?: ((kind: DrawingKind) => void) | undefined;
  onEditShape?: ((zoneId: string) => void) | undefined;
}

export function ZoneDock({ open, explicit, onClose, ...panel }: ZoneDockProps) {
  const meta = useMapStore((state) => (state.metaState.status === "ready" ? state.metaState.meta : null));
  const busy = useDrawStore((state) => state.session !== null);
  return (
    <SidePanel
      id="zone"
      side="right"
      title={zoneMessages.panel.title}
      open={open}
      explicit={explicit}
      onClose={onClose}
      scrollFocusable={busy}
    >
      {busy ? <p className="m-0 mb-3 rounded-[3px] bg-surface-2 p-2 text-[13px]">{zoneMessages.panel.busy}</p> : null}
      {/* 그리는 동안 구역을 바꾸거나 지우거나 분석하면 편집 중인 모양과 엇갈리므로 잠근다. */}
      <div inert={busy} className={busy ? "opacity-60" : undefined}>
        <ZonePanel meta={meta} getMapCenter={mapCenter} {...panel} />
      </div>
    </SidePanel>
  );
}
