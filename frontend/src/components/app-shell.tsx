"use client";

import { useEffect, useRef, type KeyboardEvent, type MouseEvent } from "react";
import { CellPanel } from "@/components/cell-panel";
import { InfoPanel } from "@/components/info-panel";
import { LayersPanel } from "@/components/layers-panel";
import { MapView } from "@/components/map-view";
import { useDocumentTitle } from "@/components/report/use-document-title";
import { SelectionAnnouncer } from "@/components/selection-announcer";
import { StatusBar } from "@/components/status-bar";
import { Toolbar } from "@/components/toolbar";
import { DrawingBar } from "@/components/zone/drawing-bar";
import { useZoneMap } from "@/components/zone/use-zone-map";
import { ZoneDock } from "@/components/zone/zone-dock";
import { DOCKED_QUERY, useMediaQuery } from "@/hooks/use-media-query";
import type { Bounds } from "@/lib/api";
import { refreshHistoryMap } from "@/lib/histmap/loader";
import { useLanguage } from "@/lib/i18n/language";
import { refreshAddressSummary } from "@/lib/info/address-load";
import { cancelMetaLoad, openMeta, refreshMeta } from "@/lib/meta-loader";
import { isPanelId, resolveOpen, topOverlay, type PanelId } from "@/lib/panels";
import { messages } from "@/lib/messages";
import { clearSelection, refreshSelection, selectCell } from "@/lib/selection";
import { useMapStore } from "@/lib/store";

export function AppShell() {
  // 언어가 바뀌면 이 화면 전체를 다시 그린다. 글은 그릴 때 읽으므로 아무것도 새로 만들지 않아,
  // 지도 위치와 선택, 입력한 값, 초점이 그대로 남는다. 아래 컴포넌트는 따로 구독하지 않는다.
  const language = useLanguage();
  // 서버에서 미리 그릴 때는 넓은 화면으로 가정하고, 브라우저에서 실제 폭으로 바뀐다.
  const docked = useMediaQuery(DOCKED_QUERY, true);
  const panels = useMapStore((state) => state.panels);
  const togglePanel = useMapStore((state) => state.togglePanel);
  const openPanel = useMapStore((state) => state.openPanel);
  const closePanel = useMapStore((state) => state.closePanel);
  const mapFailed = useMapStore((state) => state.fatalError !== null);
  const requestFit = useMapStore((state) => state.requestFit);
  const requestBounds = useMapStore((state) => state.requestBounds);
  const rootRef = useRef<HTMLDivElement>(null);
  const pendingFocus = useRef<PanelId | null>(null);
  const cellWasOpen = useRef(false);

  const open = resolveOpen(panels, docked);
  const { layers: layersOpen, info: infoOpen, cell: cellOpen, zone: zoneOpen } = open;

  useEffect(() => {
    void openMeta();
    return cancelMetaLoad;
  }, []);

  // 지도 화면의 문서 제목. 다른 화면의 제목은 그 화면이 정한다. 한 번만 써 넣으면 Next가 빌드 때의 제목으로
  // 덮으므로 다시 붙이는 훅을 쓴다.
  useDocumentTitle(messages.app.documentTitle);

  // 언어를 바꾸면 보이는 서버 자료를 새 언어로 조용히 다시 받는다(받는 동안 앞의 것을 둔다).
  // 처음 뜰 때도 불러, 다른 화면에서 언어를 바꾸고 돌아온 경우를 맞춘다.
  useEffect(() => {
    void refreshMeta();
    void refreshSelection();
    void refreshHistoryMap();
    refreshAddressSummary();
  }, [language]);

  const focusTitle = (id: PanelId): void => {
    rootRef.current?.querySelector<HTMLElement>(`[data-panel-title="${id}"]`)?.focus();
  };

  // 패널이 열리면 제목으로 초점을 옮겨, 키보드와 스크린 리더 사용자가 열린 내용을 바로 읽게 한다.
  useEffect(() => {
    const id = pendingFocus.current;
    if (!id) return;
    pendingFocus.current = null;
    focusTitle(id);
  }, [layersOpen, infoOpen, zoneOpen, cellOpen]);

  // 선택한 격자 패널은 지도에서 열린다. 지도를 덮는 좁은 화면에서만 초점을 옮긴다.
  useEffect(() => {
    if (cellOpen && !cellWasOpen.current && !docked) focusTitle("cell");
    cellWasOpen.current = cellOpen;
  }, [cellOpen, docked]);

  const focusToggle = (id: PanelId): void => {
    rootRef.current?.querySelector<HTMLElement>(`[data-panel-toggle="${id}"]`)?.focus();
  };

  const focusMap = (): void => {
    rootRef.current?.querySelector<HTMLElement>("main canvas")?.focus();
  };

  const drawing = useZoneMap({
    // 좁은 화면에서는 패널이 지도를 덮으므로 그리는 동안 닫는다.
    onSessionStart: () => {
      if (!docked) closePanel("zone");
    },
    // 끝나면 이어서 조건을 넣을 수 있게 구역 패널을 열고 제목에 초점을 둔다.
    onSessionEnd: () => {
      if (zoneOpen) {
        focusTitle("zone");
        return;
      }
      pendingFocus.current = "zone";
      openPanel("zone", docked);
    },
  });

  const toggle = (id: PanelId): void => {
    if (!open[id]) pendingFocus.current = id;
    togglePanel(id, docked);
  };

  // 선택한 격자 패널에는 도구 막대 단추가 없어 지도로 돌아간다. 마우스로 닫았으면 초점을 옮기지 않는다.
  const close = (id: PanelId, event?: MouseEvent): void => {
    closePanel(id);
    if (id !== "cell") focusToggle(id);
    else if (!event || event.detail === 0) focusMap();
  };

  // 좁은 화면에서는 패널이 지도를 덮으므로 닫고 지도를 보인다.
  const showOnMap = (bounds: Bounds): void => {
    requestBounds(bounds);
    if (docked) return;
    closePanel("zone");
    focusMap();
  };

  // 결과에서 연 격자 패널이 구역 패널의 자리를 차지하므로 초점을 따라 옮긴다(좁은 화면은 위의 효과가 옮긴다).
  const openCell = (cellId: string): void => {
    if (docked) pendingFocus.current = "cell";
    void selectCell(cellId);
  };

  const clear = (event: MouseEvent): void => {
    clearSelection();
    if (event.detail === 0) focusMap();
  };

  // Esc는 초점이 들어 있는 패널을 닫는다. 지도 위로 겹쳐 열린 패널은 초점이 어디 있든 닫는다.
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (event.key !== "Escape" || event.defaultPrevented) return;
    const target = event.target instanceof Element ? event.target : null;
    const fromPanel = target?.closest<HTMLElement>("[data-panel-id]")?.dataset["panelId"];
    const id = isPanelId(fromPanel) ? fromPanel : topOverlay(panels, docked);
    if (!id || !open[id]) return;
    event.preventDefault();
    close(id);
  };

  return (
    <div
      ref={rootRef}
      onKeyDown={handleKeyDown}
      className="flex h-dvh min-w-0 flex-col overflow-hidden bg-surface-2 text-ink"
    >
      <Toolbar open={open} onToggle={toggle} onFitAll={requestFit} />
      <div className="relative flex min-h-0 flex-1">
        <LayersPanel open={layersOpen} explicit={panels.layers !== null} onClose={() => close("layers")} />
        <main className="relative flex min-w-0 flex-1 flex-col">
          <DrawingBar
            onFinish={drawing.finish}
            onCancel={drawing.cancel}
            onSetDeleting={drawing.setDeleting}
            onDismiss={drawing.dismiss}
          />
          <div className="relative min-h-0 flex-1">
            <MapView />
          </div>
        </main>
        <ZoneDock
          open={zoneOpen}
          explicit={panels.zone !== null}
          onClose={() => close("zone")}
          onShowOnMap={showOnMap}
          onOpenCell={openCell}
          onStartDrawing={mapFailed ? undefined : drawing.start}
          onEditShape={mapFailed ? undefined : drawing.edit}
        />
        <InfoPanel open={infoOpen} explicit={panels.info !== null} onClose={() => close("info")} />
        <CellPanel
          open={cellOpen}
          explicit={panels.cell !== null}
          onClose={(event) => close("cell", event)}
          onClear={clear}
        />
      </div>
      <SelectionAnnouncer />
      <StatusBar />
    </div>
  );
}
