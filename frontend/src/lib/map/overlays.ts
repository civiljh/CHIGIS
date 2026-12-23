/**
 * 지도에 그림을 더하는 지점. 배경지도를 바꾸거나 대체 배경으로 넘어가면 스타일이 통째로 바뀌어
 * 넣어 둔 레이어가 모두 사라지므로, 여기에 등록한 그림은 스타일이 준비될 때마다 다시 넣는다.
 */
import type { Map as MapLibreMap } from "maplibre-gl";

export interface MapOverlay {
  /**
   * 스타일이 준비될 때마다 부른다: 등록한 직후(지도가 이미 준비됐으면), 배경지도를 바꾼 뒤, 대체 배경으로 넘어간 뒤.
   * `beforeId`는 이 그림보다 위에 있어야 하는 첫 레이어의 id다. 없으면 undefined
   */
  attach(map: MapLibreMap, beforeId: string | undefined): void;
  /** 등록을 풀 때 한 번 부른다. 자기가 넣은 소스와 레이어만 지운다. 지도가 이미 사라졌으면 부르지 않는다. */
  detach(map: MapLibreMap): void;
}

/**
 * 이 화면이 쓰는 내부용 확장. 스타일이 바뀌거나 지도가 사라지는 동안에는 지도를 건드리면 안 되므로,
 * `release`가 있으면 그 직전에 부른다. 다음 attach까지 지도를 쓰지 않는다.
 */
export interface ReleasableOverlay extends MapOverlay {
  release(): void;
}

/**
 * backdrop: 분석 결과 아래에 까는 그림(과거 지도). base: 이 화면의 분석 결과와 참고 레이어.
 * top: 그 위에 그리는 것(예: 사용자가 그리는 구역)
 */
export type OverlayLevel = "backdrop" | "base" | "top";

/** 각 층의 그림을 끼워 넣을 자리: 이 id의 레이어 바로 아래. undefined면 맨 위 */
export type OverlayAnchors = Readonly<Record<OverlayLevel, string | undefined>>;

interface Entry {
  level: OverlayLevel;
}

const LEVELS: readonly OverlayLevel[] = ["backdrop", "base", "top"];

const isReleasable = (overlay: MapOverlay): overlay is ReleasableOverlay =>
  typeof (overlay as Partial<ReleasableOverlay>).release === "function";

export class OverlayRegistry {
  private readonly entries = new Map<MapOverlay, Entry>();
  private map: MapLibreMap | null = null;
  /** 스타일이 준비되지 않았으면 null */
  private anchors: OverlayAnchors | null = null;

  /** 돌려받은 함수를 부르면 등록을 푼다. */
  register(overlay: MapOverlay, level: OverlayLevel = "top"): () => void {
    let entry = this.entries.get(overlay);
    if (entry === undefined) {
      entry = { level };
      this.entries.set(overlay, entry);
      if (this.map && this.anchors) this.attach(overlay, level);
    }
    const registered = entry;
    return () => {
      if (this.entries.get(overlay) !== registered) return;
      this.entries.delete(overlay);
      if (this.map) this.run(() => overlay.detach(this.map as MapLibreMap), "지도에서 그림을 지우지 못했습니다.");
    };
  }

  /** 지도를 만든 직후. 스타일은 아직 준비되지 않았다. */
  mapCreated(map: MapLibreMap): void {
    this.map = map;
    this.anchors = null;
  }

  /** 스타일을 바꾸기 직전. 넣어 둔 레이어가 곧 사라진다. */
  styleCleared(): void {
    this.anchors = null;
    this.releaseAll();
  }

  /** 새 스타일이 준비됐다. 아래 층부터 넣는다. */
  styleReady(map: MapLibreMap, anchors: OverlayAnchors): void {
    this.map = map;
    this.anchors = anchors;
    for (const level of LEVELS) {
      for (const [overlay, entry] of [...this.entries]) {
        if (entry.level === level && this.entries.get(overlay) === entry) this.attach(overlay, level);
      }
    }
  }

  /** 지도를 없앤다. 등록은 남겨 두고 다음 지도에 다시 넣는다. */
  mapRemoved(map: MapLibreMap): void {
    if (this.map !== map) return;
    this.releaseAll();
    this.map = null;
    this.anchors = null;
  }

  private releaseAll(): void {
    for (const overlay of this.entries.keys()) {
      if (isReleasable(overlay)) this.run(() => overlay.release(), "지도에서 그림을 떼지 못했습니다.");
    }
  }

  private attach(overlay: MapOverlay, level: OverlayLevel): void {
    const map = this.map;
    const anchors = this.anchors;
    if (!map || !anchors) return;
    this.run(() => overlay.attach(map, anchors[level]), "지도에 그림을 넣지 못했습니다.");
  }

  /** 한 그림의 실패가 다른 그림까지 막지 않게 한다. */
  private run(action: () => void, message: string): void {
    try {
      action();
    } catch (error) {
      console.error(message, error);
    }
  }
}

/** 화면 전체가 함께 쓰는 목록 */
export const mapOverlays = new OverlayRegistry();

/** 지도가 아직 없으면 준비된 뒤에 attach를 부른다. 돌려받은 함수를 부르면 등록을 푼다. */
export function registerMapOverlay(overlay: MapOverlay): () => void {
  return mapOverlays.register(overlay, "top");
}

/** 분석 결과와 참고 레이어처럼 다른 그림보다 아래에 두는 것 */
export function registerBaseOverlay(overlay: MapOverlay): () => void {
  return mapOverlays.register(overlay, "base");
}

/** 분석 결과보다도 아래, 배경지도 바로 위에 까는 것. 늦게 등록해도 그 자리에 들어간다. */
export function registerBackdropOverlay(overlay: MapOverlay): () => void {
  return mapOverlays.register(overlay, "backdrop");
}
