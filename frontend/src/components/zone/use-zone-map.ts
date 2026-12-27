"use client";

/**
 * 개발 구역을 지도에 잇는다: 저장한 구역을 읽어 지도에 그리고, 그리기와 편집을 맡는다.
 * 지도 위의 키 조작(Enter로 끝내기, Esc로 취소)도 여기서 받는다.
 */
import { useCallback, useEffect, useRef } from "react";
import { registerMapOverlay } from "@/lib/map/overlays";
import { useMapStore } from "@/lib/store";
import { DrawController } from "@/lib/zone/draw-controller";
import { loadTerraDrawEngine } from "@/lib/zone/draw-engine";
import { editingZoneId, useDrawStore, type DrawingKind } from "@/lib/zone/draw-store";
import { ZoneLayers, type ZoneLayerState } from "@/lib/zone/map-layers";
import { useZoneStore } from "@/lib/zone/store";

interface SessionHandlers {
  /** 그리기나 편집을 시작했다. */
  onSessionStart: () => void;
  /** 끝났다(완료, 취소, 실패) */
  onSessionEnd: () => void;
}

export interface ZoneDrawing {
  start: (kind: DrawingKind) => void;
  edit: (zoneId: string) => void;
  finish: () => void;
  cancel: () => void;
  setDeleting: (deleting: boolean) => void;
  dismiss: () => void;
}

function layerState(): ZoneLayerState {
  const { zones, selectedId } = useZoneStore.getState();
  return { zones, selectedId, hiddenId: editingZoneId(useDrawStore.getState()) };
}

export function useZoneMap(handlers: SessionHandlers): ZoneDrawing {
  const controller = useRef<DrawController | null>(null);
  const latest = useRef(handlers);
  const active = useDrawStore((state) => state.session !== null);

  useEffect(() => {
    latest.current = handlers;
  });

  useEffect(() => {
    // 패널을 열지 않아도 구역이 보여야 하므로 여기서 읽는다(한 번만 읽는다).
    useZoneStore.getState().load();
    const { setCellSelectionEnabled, requestBounds } = useMapStore.getState();
    const drawing = new DrawController(
      { setCellSelectionEnabled, showBounds: requestBounds, onEnd: () => latest.current.onSessionEnd() },
      loadTerraDrawEngine,
    );
    controller.current = drawing;
    // 다른 화면에 가며 맡긴 그리기를 잇는다. 편집 중인 구역을 감추려면 그림을 만들기 전이어야 한다.
    drawing.resume();
    const layers = new ZoneLayers(layerState());
    // 그리기 도구의 레이어가 저장한 구역보다 위에 오도록 뒤에 등록한다.
    const unregisterLayers = registerMapOverlay(layers);
    const unregisterDrawing = registerMapOverlay(drawing);
    const update = () => layers.setState(layerState());
    const unsubscribeZones = useZoneStore.subscribe((state, previous) => {
      if (state.zones !== previous.zones || state.selectedId !== previous.selectedId) update();
    });
    const unsubscribeDraw = useDrawStore.subscribe((state, previous) => {
      if (editingZoneId(state) !== editingZoneId(previous)) update();
    });
    return () => {
      unsubscribeZones();
      unsubscribeDraw();
      drawing.park();
      unregisterDrawing();
      unregisterLayers();
      controller.current = null;
    };
  }, []);

  useEffect(() => {
    if (!active) return;
    function onKeyDown(event: KeyboardEvent): void {
      const target = event.target instanceof Element ? event.target : null;
      if (event.key === "Escape") {
        // 입력 칸과 패널 안의 Esc는 그쪽의 것이다.
        if (event.isComposing || target?.closest("input, textarea, select, [data-panel-id]")) return;
        event.preventDefault();
        controller.current?.cancel();
      } else if (event.key === "Enter" && !event.repeat && target instanceof HTMLCanvasElement) {
        event.preventDefault();
        controller.current?.finish();
      }
    }
    // 패널 닫기(Esc)보다 먼저 받는다.
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [active]);

  // start와 edit은 첫 처리(상태 바꾸기)를 곧바로 한다.
  const begin = useCallback((run: (drawing: DrawController) => Promise<void>) => {
    if (!controller.current) return;
    void run(controller.current);
    if (useDrawStore.getState().session) latest.current.onSessionStart();
  }, []);

  return {
    start: useCallback((kind) => begin((drawing) => drawing.start(kind)), [begin]),
    edit: useCallback((zoneId) => begin((drawing) => drawing.edit(zoneId)), [begin]),
    finish: useCallback(() => controller.current?.finish(), []),
    cancel: useCallback(() => controller.current?.cancel(), []),
    setDeleting: useCallback((deleting) => controller.current?.setDeleting(deleting), []),
    dismiss: useCallback(() => controller.current?.dismiss(), []),
  };
}
