/**
 * 지도에서 구역을 그리고 고치는 도구(Terra Draw). 그리거나 고치는 동안에만 만들고 끝나면 없앤다.
 * 저장한 구역은 우리 레이어(map-layers)가 그린다.
 */
import type { Map as MapLibreMap, MapMouseEvent } from "maplibre-gl";
import type * as Terra from "terra-draw";
import type * as TerraMapLibre from "terra-draw-maplibre-gl-adapter";
import type { PolygonGeometry } from "@/lib/api";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { DrawingKind } from "./draw-store";
import { removeVertexNear, type Position } from "./shape";

export type EditNotice = "keepThree" | "deleteCrosses";

export interface DrawEngineEvents {
  /** 새 모양을 도구의 조작(닫기, 손 떼기)으로 다 그렸다. */
  onFinish: (geometry: PolygonGeometry) => void;
  /** 고치는 중에 모양이 바뀌었다. */
  onChange: () => void;
  onNotice: (notice: EditNotice) => void;
}

export interface DrawEngine {
  draw: (kind: DrawingKind) => void;
  edit: (geometry: PolygonGeometry) => void;
  /** 지금 모양. 다각형을 그리는 중이면 찍은 점으로 닫은 고리이고, 점이 3개보다 적으면 null */
  current: () => PolygonGeometry | null;
  /** 그리던 모양이 있는지 */
  hasDraft: () => boolean;
  /** 그리던 모양을 버리고 같은 방식으로 다시 그린다. */
  reset: () => void;
  setDeleting: (deleting: boolean) => void;
  destroy: () => void;
}

export type DrawEngineFactory = (map: MapLibreMap, events: DrawEngineEvents) => DrawEngine;

const ACCENT = "#0a6652";
const WHITE = "#ffffff";
/** 꼭짓점을 누른 것으로 보는 거리(px). 기본값 40px은 휴대전화에서 옆의 점을 닫기로 친다. */
const POINTER_DISTANCE_PX = 14;

/** 저장한 뒤 선택한 구역(map-layers)과 같은 굵기. 끝냈을 때 모양이 튀지 않는다. */
const LINE_WIDTH = 3.5;
const CASING_WIDTH = 7;

const PREFIX = `${LAYER_ID_PREFIX}draw`;
// 어댑터는 면의 소스(`…-polygon`)와 선 레이어(`…-polygon-outline`)를 이 이름으로 만든다.
const POLYGON_SOURCE_ID = `${PREFIX}-polygon`;
const OUTLINE_LAYER_ID = `${PREFIX}-polygon-outline`;
/** 선 밑의 흰 테두리. 청록 선만으로는 진한 위험도 색 위에서 잘 보이지 않는다. */
const CASING_LAYER_ID = `${PREFIX}-casing`;

// 면은 칠하지 않는다. 그리거나 고치면서 아래의 위험도 색을 읽어야 한다. 안쪽을 끄는 판정은 도형으로 한다.
const shapeStyles = { fillColor: ACCENT, fillOpacity: 0, outlineColor: ACCENT, outlineWidth: LINE_WIDTH } as const;

type Coordinate = [number, number];

const mutableRing = (ring: readonly Position[]): Coordinate[] => ring.map(([lon, lat]) => [lon, lat]);
const toPolygon = (ring: readonly Position[]): PolygonGeometry => ({ type: "Polygon", coordinates: [mutableRing(ring)] });

/** 도구가 가진 도형의 바깥 고리. 좌표는 언제나 [경도, 위도]다. */
const outerRing = (geometry: { coordinates: unknown }): Position[] => (geometry.coordinates as Position[][])[0]!;

/**
 * 누르는 중(pointerup)에 그리기가 끝나면 패널이 바로 열린다. 손가락이면 브라우저는 touchend 뒤에 같은 자리를 다시 찾아
 * mousedown·click을 만들어 새로 열린 단추가 눌리므로, 그 누름의 touchend를 취소한다.
 * 마우스처럼 touchend가 없으면 다음 누름을 막지 않게 그때 뗀다. 도구를 치운 뒤에도 남아 있어야 한다.
 */
function swallowClickAfterTouch(target: HTMLElement): void {
  const cancel = (event: Event) => {
    window.removeEventListener("pointerdown", release, true);
    if (event.cancelable) event.preventDefault();
  };
  const release = () => target.removeEventListener("touchend", cancel);
  target.addEventListener("touchend", cancel, { once: true, passive: false });
  window.addEventListener("pointerdown", release, { once: true, capture: true });
}

function createTerraDrawEngine(
  terra: typeof Terra,
  Adapter: typeof TerraMapLibre.TerraDrawMapLibreGLAdapter,
  map: MapLibreMap,
  events: DrawEngineEvents,
): DrawEngine {
  let shape: DrawingKind | null = null;
  let editingId: string | number | null = null;
  let deleting = false;
  let alive = true;

  const draw = new terra.TerraDraw({
    adapter: new Adapter({ map, prefixId: PREFIX }),
    // 키 조작(Enter, Esc)은 화면에서 한곳에서 받는다.
    modes: [
      new terra.TerraDrawPolygonMode({
        keyEvents: null,
        pointerDistance: POINTER_DISTANCE_PX,
        styles: {
          ...shapeStyles,
          closingPointColor: WHITE,
          closingPointOutlineColor: ACCENT,
          closingPointOutlineWidth: 2,
          closingPointWidth: 6,
        },
      }),
      new terra.TerraDrawCircleMode({ keyEvents: null, drawInteraction: "click-drag", styles: shapeStyles }),
      new terra.TerraDrawFreehandMode({
        keyEvents: null,
        drawInteraction: "click-drag",
        pointerDistance: POINTER_DISTANCE_PX,
        minDistance: 10,
        styles: shapeStyles,
      }),
      new terra.TerraDrawSelectMode({
        keyEvents: null,
        allowManualDeselection: false,
        pointerDistance: POINTER_DISTANCE_PX,
        pointerEvents: {
          // 꼭짓점을 지우는 동안의 누름은 아래의 지도 click에서 받는다.
          leftClick: () => !deleting,
          rightClick: true,
          // Windows의 contextmenu는 pointerup 뒤에 와서, 켜면 다음 왼쪽 누름이 삭제가 된다.
          contextMenu: false,
          onDragStart: true,
          onDrag: true,
          onDragEnd: true,
        },
        flags: {
          polygon: {
            feature: {
              draggable: true,
              selfIntersectable: false,
              coordinates: { draggable: true, deletable: true, midpoints: { draggable: true } },
            },
          },
        },
        styles: {
          selectedPolygonColor: ACCENT,
          selectedPolygonFillOpacity: 0,
          selectedPolygonOutlineColor: ACCENT,
          selectedPolygonOutlineWidth: LINE_WIDTH,
          selectionPointColor: WHITE,
          selectionPointOutlineColor: ACCENT,
          selectionPointOutlineWidth: 2,
          selectionPointWidth: 6,
          midPointColor: ACCENT,
          midPointOutlineColor: WHITE,
          midPointOutlineWidth: 1,
          midPointWidth: 4,
        },
      }),
    ],
  });

  const draft = () =>
    draw.getSnapshot().find((feature) => feature.geometry.type === "Polygon" && feature.properties["mode"] === shape);

  function current(): PolygonGeometry | null {
    const feature = editingId !== null ? draw.getSnapshotFeature(editingId) : draft();
    if (feature?.geometry.type !== "Polygon") return null;
    const ring = outerRing(feature.geometry);
    // 다각형을 그리는 중의 고리에는 커서를 따라다니는 점이 하나 더 있다.
    const committed = editingId === null ? feature.properties["committedCoordinateCount"] : undefined;
    if (shape !== "polygon" || typeof committed !== "number") return toPolygon(ring);
    return committed < 3 ? null : toPolygon([...ring.slice(0, committed), ring[0]!]);
  }

  function deleteAt(event: MapMouseEvent): void {
    const geometry = current();
    if (editingId === null || !geometry) return;
    const result = removeVertexNear(
      geometry.coordinates[0]!,
      event.point,
      ([lon, lat]) => map.project([lon, lat]),
      POINTER_DISTANCE_PX,
    );
    if (result === "miss") return;
    if (result === "keepThree" || result === "crossing") {
      events.onNotice(result === "keepThree" ? "keepThree" : "deleteCrosses");
      return;
    }
    draw.updateFeatureGeometry(editingId, { type: "Polygon", coordinates: [mutableRing(result.ring)] });
    events.onChange();
  }

  draw.on("finish", (id, context) => {
    if (context.action !== "draw") {
      events.onChange();
      return;
    }
    const feature = draw.getSnapshotFeature(id);
    if (feature?.geometry.type !== "Polygon") return;
    swallowClickAfterTouch(map.getCanvas());
    const geometry = toPolygon(outerRing(feature.geometry));
    // 도구가 처리를 마친 뒤에 알린다. 처리하는 중에 도형을 지우거나 도구를 없애면 안 된다.
    queueMicrotask(() => {
      if (alive) events.onFinish(geometry);
    });
  });

  /** 도구를 켜면(start) 어댑터가 소스와 레이어를 만든다. 그 선 밑에 흰 테두리를 넣는다. */
  function start(): void {
    draw.start();
    map.addLayer(
      {
        id: CASING_LAYER_ID,
        type: "line",
        source: POLYGON_SOURCE_ID,
        layout: { "line-join": "round", "line-cap": "round" },
        paint: { "line-color": WHITE, "line-width": CASING_WIDTH },
      },
      OUTLINE_LAYER_ID,
    );
    // 저장한 선처럼 둥글게 잇는다. 기본(miter)은 뾰족한 모서리에서 테두리 밖까지 나간다.
    map.setLayoutProperty(OUTLINE_LAYER_ID, "line-join", "round");
  }

  return {
    draw(kind) {
      shape = kind;
      start();
      draw.setMode(kind);
    },
    edit(geometry) {
      start();
      draw.setMode("select");
      const [added] = draw.addFeatures([
        {
          type: "Feature",
          geometry: { type: "Polygon", coordinates: [mutableRing(geometry.coordinates[0]!)] },
          properties: { mode: "polygon" },
        },
      ]);
      // 이유 문장에는 좌표가 들어 있을 수 있어 싣지 않는다.
      if (!added?.valid || added.id === undefined) throw new Error("편집할 도형을 읽지 못했습니다.");
      editingId = added.id;
      draw.selectFeature(added.id);
    },
    current,
    hasDraft: () => editingId === null && shape !== null && draft() !== undefined,
    reset: () => draw.clear(),
    setDeleting(next) {
      if (next === deleting) return;
      deleting = next;
      if (deleting) map.on("click", deleteAt);
      else map.off("click", deleteAt);
    },
    destroy() {
      alive = false;
      map.off("click", deleteAt);
      // 소스를 쓰는 레이어가 남아 있으면 도구가 소스를 지우지 못하므로 먼저 뺀다.
      if (map.getLayer(CASING_LAYER_ID)) map.removeLayer(CASING_LAYER_ID);
      draw.stop();
    },
  };
}

/** 그리기 도구는 처음 쓸 때 받는다. 첫 화면의 크기를 늘리지 않는다. */
export async function loadTerraDrawEngine(): Promise<DrawEngineFactory> {
  const [terra, adapter] = await Promise.all([import("terra-draw"), import("terra-draw-maplibre-gl-adapter")]);
  return (map, events) => createTerraDrawEngine(terra, adapter.TerraDrawMapLibreGLAdapter, map, events);
}
