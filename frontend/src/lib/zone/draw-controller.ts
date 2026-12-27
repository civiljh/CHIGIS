/**
 * 그리기와 편집의 흐름. 지도에 붙는 그림(overlay)이라 배경지도가 바뀌면 도구를 새로 만든다.
 * 그리는 동안에는 지도 누름이 격자를 고르지 않고, 끝나면(취소 포함) 원래대로 돌린다.
 */
import type { Map as MapLibreMap } from "maplibre-gl";
import type { Bounds, PolygonGeometry } from "@/lib/api";
import type { ReleasableOverlay } from "@/lib/map/overlays";
import type { DrawEngine, DrawEngineEvents, DrawEngineFactory } from "./draw-engine";
import { announce, useDrawStore, type DrawNote, type DrawSession, type DrawingKind, type LostDraft } from "./draw-store";
import { boundsOf } from "./geometry";
import { MAX_ZONES } from "./record";
import { sameGeometry } from "./request";
import { MAX_VERTICES, cleanRing, findShapeProblem, simplifyRing } from "./shape";
import { useZoneStore } from "./store";

export type DrawOutcome = "created" | "saved" | "unchanged" | "cancelled" | "failed";

export interface DrawHost {
  setCellSelectionEnabled: (enabled: boolean) => void;
  showBounds: (bounds: Bounds) => void;
  /** 그리기나 편집이 끝났다(화면에서 사라져 치운 것은 빼고) */
  onEnd: (outcome: DrawOutcome) => void;
}

/** 마지막 누름의 click·dblclick이 지나간 뒤에 지도 누름과 두 번 누르기 확대를 되돌린다(ms). */
export const RESTORE_DELAY_MS = 400;
/** 편집할 구역이 화면에서 이보다 작게(대각선 px) 보이면 지도를 맞춘다. */
const MIN_EDIT_PIXELS = 80;

export class DrawController implements ReleasableOverlay {
  private map: MapLibreMap | null = null;
  private engine: DrawEngine | null = null;
  /** 도구를 만들기를 기다리는 동안 상황이 바뀌면 늘린다. */
  private generation = 0;
  /** 편집을 시작할 때의 모양과, 배경지도를 바꿀 때 지켜 두는 지금 모양 */
  private original: PolygonGeometry | null = null;
  private working: PolygonGeometry | null = null;
  private lostDraft: LostDraft | null = null;
  private holding = false;
  private restoreTimer: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly host: DrawHost,
    private readonly loadEngine: () => Promise<DrawEngineFactory>,
  ) {}

  private readonly events: DrawEngineEvents = {
    onFinish: (geometry) => this.complete(geometry),
    onChange: () => useDrawStore.setState({ problem: null }),
    onNotice: (notice) => this.warn({ kind: "notice", notice }),
  };

  async start(shape: DrawingKind): Promise<void> {
    if (useZoneStore.getState().zones.length >= MAX_ZONES) return;
    this.begin({ type: "draw", shape });
    announce({ kind: "hint", hint: shape });
    await this.mount();
  }

  async edit(zoneId: string): Promise<void> {
    const zone = useZoneStore.getState().zones.find((item) => item.id === zoneId);
    // 편집 도구는 구멍이 있는 면을 다루지 못한다. 시작하면 구멍을 잃는다.
    if (!zone || zone.geometry.coordinates.length > 1) return;
    this.begin({ type: "edit", zoneId, deleting: false });
    this.original = zone.geometry;
    this.working = zone.geometry;
    useZoneStore.getState().selectZone(zoneId);
    this.frame(zone.geometry);
    announce({ kind: "hint", hint: "edit" });
    await this.mount();
  }

  /** "그리기 완료", "편집 완료", 지도에서의 Enter */
  finish(): void {
    const { session } = useDrawStore.getState();
    if (!session || !this.engine) return;
    if (session.type === "edit") {
      this.save(session.zoneId, this.engine);
      return;
    }
    const geometry = this.engine.current();
    if (geometry) this.complete(geometry);
    else if (session.shape === "polygon") this.warn({ kind: "notice", notice: "needThreePoints" });
  }

  cancel(): void {
    const { session } = useDrawStore.getState();
    if (!session) return;
    this.end("cancelled", { kind: "notice", notice: session.type === "draw" ? "drawCancelled" : "editCancelled" });
  }

  setDeleting(deleting: boolean): void {
    const { session } = useDrawStore.getState();
    if (session?.type !== "edit") return;
    useDrawStore.setState({ session: { ...session, deleting }, problem: null });
    this.engine?.setDeleting(deleting);
    announce({ kind: "hint", hint: deleting ? "delete" : "edit" });
  }

  dismiss(): void {
    useDrawStore.setState({ failure: null });
  }

  /** 다른 화면으로 옮긴다. 하던 일을 맡겨 두고 치운다. 찍던 점은 도구와 함께 사라진다. */
  park(): void {
    const { session } = useDrawStore.getState();
    if (session) {
      this.release();
      const lostDraft = this.lostDraft && "screenChanged";
      useDrawStore.setState({ parked: { session, original: this.original, working: this.working, lostDraft } });
    }
    this.dispose();
  }

  /** 맡겨 둔 그리기·편집을 이어 간다. 도구는 지도가 붙을 때(attach) 만든다. */
  resume(): void {
    const { parked } = useDrawStore.getState();
    if (!parked) return;
    useDrawStore.setState({ parked: null });
    this.begin(parked.session);
    this.original = parked.original;
    this.working = parked.working;
    this.lostDraft = parked.lostDraft;
    const { session } = parked;
    announce({ kind: "hint", hint: session.type === "draw" ? session.shape : session.deleting ? "delete" : "edit" });
  }

  /** 화면에서 사라진다. 기다리지 않고 모두 원래대로 돌린다. */
  dispose(): void {
    this.generation += 1;
    this.destroyEngine();
    clearTimeout(this.restoreTimer);
    useDrawStore.setState({ session: null, problem: null, failure: null });
    this.restore();
  }

  attach(map: MapLibreMap): void {
    this.map = map;
    if (!useDrawStore.getState().session) return;
    if (this.lostDraft) {
      this.warn({ kind: "notice", notice: this.lostDraft });
      this.lostDraft = null;
    }
    void this.mount();
  }

  /** 배경지도를 바꾸기 직전: 도구를 치우고, 고치던 모양은 지켜 둔다. */
  release(): void {
    this.generation += 1;
    if (this.engine) {
      if (useDrawStore.getState().session?.type === "edit") this.working = this.engine.current() ?? this.working;
      else if (this.engine.hasDraft()) this.lostDraft = "basemapChanged";
      this.destroyEngine();
    }
    this.map = null;
  }

  detach(): void {
    this.release();
  }

  private begin(session: DrawSession): void {
    this.generation += 1;
    this.destroyEngine();
    clearTimeout(this.restoreTimer);
    this.original = null;
    this.working = null;
    this.lostDraft = null;
    useDrawStore.setState({ session, problem: null, failure: null });
    this.holding = true;
    this.host.setCellSelectionEnabled(false);
  }

  private async mount(): Promise<void> {
    const generation = ++this.generation;
    let factory: DrawEngineFactory;
    try {
      factory = await this.loadEngine();
    } catch {
      console.error("그리기 도구를 불러오지 못했습니다.");
      if (generation === this.generation) this.fail();
      return;
    }
    const { session } = useDrawStore.getState();
    const map = this.map;
    // 기다리는 동안 취소했거나 스타일이 바뀌는 중이면 그만둔다(다음 attach가 다시 부른다).
    if (generation !== this.generation || !session || !map || this.engine) return;
    let engine: DrawEngine | null = null;
    try {
      engine = factory(map, this.events);
      if (session.type === "draw") {
        engine.draw(session.shape);
      } else {
        engine.edit(this.working!);
        engine.setDeleting(session.deleting);
      }
    } catch {
      // 오류 문장에는 좌표가 있을 수 있어 남기지 않는다.
      console.error("지도에서 그리기를 시작하지 못했습니다.");
      this.engine = engine;
      this.fail();
      return;
    }
    this.engine = engine;
    map.doubleClickZoom.disable();
    map.getCanvas().focus({ preventScroll: true });
  }

  private complete(geometry: PolygonGeometry): void {
    const { session } = useDrawStore.getState();
    if (session?.type !== "draw" || !this.engine) return;
    let ring = cleanRing(geometry.coordinates[0] ?? []);
    if (session.shape === "freehand") ring = simplifyRing(ring, MAX_VERTICES);
    const shaped: PolygonGeometry = { type: "Polygon", coordinates: [ring] };
    const problem = findShapeProblem(shaped);
    if (problem) {
      this.engine.reset();
      this.warn({ kind: "problem", problem, editing: false });
      return;
    }
    const id = useZoneStore.getState().addZone(shaped);
    const zone = useZoneStore.getState().zones.find((item) => item.id === id);
    if (!zone) {
      this.fail({ kind: "full", max: MAX_ZONES });
      return;
    }
    this.end("created", { kind: "created", name: zone.name });
  }

  private save(zoneId: string, engine: DrawEngine): void {
    const geometry = engine.current() ?? this.working!;
    const shaped: PolygonGeometry = { type: "Polygon", coordinates: [cleanRing(geometry.coordinates[0] ?? [])] };
    const problem = findShapeProblem(shaped);
    if (problem) {
      this.warn({ kind: "problem", problem, editing: true });
    } else if (this.original && sameGeometry(this.original, shaped)) {
      this.end("unchanged", { kind: "notice", notice: "unchanged" });
    } else {
      useZoneStore.getState().updateGeometry(zoneId, shaped);
      this.end("saved", { kind: "notice", notice: "saved" });
    }
  }

  private frame(geometry: PolygonGeometry): void {
    const map = this.map;
    if (!map) return;
    const [west, south, east, north] = boundsOf(geometry);
    const view = map.getBounds();
    const from = map.project([west, south]);
    const to = map.project([east, north]);
    const visible = view.contains([west, south]) && view.contains([east, north]);
    if (!visible || Math.hypot(to.x - from.x, to.y - from.y) < MIN_EDIT_PIXELS) {
      this.host.showBounds([west, south, east, north]);
    }
  }

  private warn(problem: DrawNote): void {
    useDrawStore.setState({ problem });
    announce(problem);
  }

  private fail(note: DrawNote = { kind: "notice", notice: "unavailable" }): void {
    if (useDrawStore.getState().session) this.end("failed", note, note);
  }

  private end(outcome: DrawOutcome, announcement: DrawNote, failure: DrawNote | null = null): void {
    this.generation += 1;
    this.destroyEngine();
    this.original = null;
    this.working = null;
    this.lostDraft = null;
    useDrawStore.setState({ session: null, problem: null, failure });
    announce(announcement);
    clearTimeout(this.restoreTimer);
    this.restoreTimer = setTimeout(() => this.restore(), RESTORE_DELAY_MS);
    this.host.onEnd(outcome);
  }

  private destroyEngine(): void {
    const engine = this.engine;
    this.engine = null;
    if (!engine) return;
    try {
      engine.destroy();
    } catch {
      console.error("그리기 도구를 치우지 못했습니다.");
    }
    const map = this.map;
    if (!map) return;
    // 끄는 중에 치웠으면 지도 끌기가 꺼진 채 남는다. 도구가 두 번 누르기 확대를 켜 두므로 다시 끈다.
    map.dragPan.enable();
    map.doubleClickZoom.disable();
    map.getCanvas().style.removeProperty("cursor");
  }

  private restore(): void {
    if (!this.holding) return;
    this.holding = false;
    this.host.setCellSelectionEnabled(true);
    this.map?.doubleClickZoom.enable();
  }
}
