import { vi } from "vitest";
import type { MapLibreModule } from "@/lib/map/controller";

type Handler = (event: never) => void;

interface ControlLike {
  onAdd?: (map: unknown) => HTMLElement;
}

export interface FakeLayer {
  id: string;
  type: string;
  source?: string;
  paint?: Record<string, unknown>;
  layout?: Record<string, unknown>;
  filter?: unknown;
  [key: string]: unknown;
}

export class FakeSource {
  data: unknown;
  readonly setData = vi.fn((data: unknown) => {
    this.data = data;
  });

  constructor(readonly spec: Record<string, unknown>) {
    this.data = spec["data"];
  }
}

interface StyleLike {
  sources?: Record<string, Record<string, unknown>>;
  layers?: FakeLayer[];
  glyphs?: string;
}

/** MapController가 쓰는 부분만 흉내 낸 가짜 지도. 이벤트는 emit으로 직접 일으킨다. */
export class FakeMap {
  static instances: FakeMap[] = [];
  static failOnConstruct: Error | null = null;

  readonly options: Record<string, unknown>;
  readonly handlers = new Map<string, Set<Handler>>();
  readonly onceHandlers = new Map<string, Set<Handler>>();
  readonly controls: { control: ControlLike; position: string | undefined }[] = [];
  readonly styleCalls: { style: unknown; options: unknown }[] = [];
  readonly keyboard = { disableRotation: vi.fn() };
  readonly touchZoomRotate = { disableRotation: vi.fn() };
  readonly fitBounds = vi.fn();
  readonly resize = vi.fn();
  readonly canvas = document.createElement("canvas");
  removeCount = 0;
  center = { lng: 129.2247, lat: 35.8562 };
  zoom = 10.4;
  /** 지금 스타일. `setStyle`이 통째로 바꾼다(실제 지도의 diff: false와 같다). */
  private style: StyleLike = {};
  layers: FakeLayer[] = [];
  sources = new Map<string, FakeSource>();
  images = new Map<string, unknown>();
  /** `queryRenderedFeatures`가 돌려줄 값 */
  renderedFeatures: { properties: Record<string, unknown> }[] = [];
  readonly queryRenderedFeatures = vi.fn<(point: unknown, options?: unknown) => { properties: Record<string, unknown> }[]>(
    () => this.renderedFeatures,
  );
  /** 화면 점의 좌표. 지도 중심이 (400, 300)에 있고 화소마다 0.001도 */
  readonly unproject = vi.fn(([x, y]: [number, number]) => ({
    lng: this.center.lng + (x - 400) / 1000,
    lat: this.center.lat - (y - 300) / 1000,
  }));
  /** 여기 있는 소스는 아직 받는 중이다. */
  loadingSources = new Set<string>();

  constructor(options: Record<string, unknown>) {
    if (FakeMap.failOnConstruct) throw FakeMap.failOnConstruct;
    this.options = options;
    this.loadStyle(options["style"]);
    // 실제 지도처럼 초점을 받을 수 있는 캔버스를 지도 칸 안에 넣는다.
    this.canvas.tabIndex = 0;
    this.setCanvasBox(0, 0, 800, 600);
    if (options["container"] instanceof HTMLElement) options["container"].appendChild(this.canvas);
    FakeMap.instances.push(this);
  }

  /** 그림판의 화면 위치와 크기. jsdom은 배치를 하지 않으므로 직접 준다. */
  setCanvasBox(left: number, top: number, width: number, height: number): void {
    const box = { left, top, width, height, right: left + width, bottom: top + height, x: left, y: top };
    this.canvas.getBoundingClientRect = () => box as DOMRect;
  }

  private loadStyle(style: unknown): void {
    this.style = typeof style === "object" && style !== null ? (structuredClone(style) as StyleLike) : {};
    this.layers = [...(this.style.layers ?? [])];
    this.sources = new Map(Object.entries(this.style.sources ?? {}).map(([id, spec]) => [id, new FakeSource(spec)]));
    this.images = new Map();
  }

  static reset(): void {
    FakeMap.instances = [];
    FakeMap.failOnConstruct = null;
  }

  static get last(): FakeMap {
    const map = FakeMap.instances.at(-1);
    if (!map) throw new Error("만들어진 가짜 지도가 없다");
    return map;
  }

  on(type: string, handler: Handler): this {
    const set = this.handlers.get(type) ?? new Set<Handler>();
    set.add(handler);
    this.handlers.set(type, set);
    return this;
  }

  once(type: string, handler: Handler): this {
    const set = this.onceHandlers.get(type) ?? new Set<Handler>();
    set.add(handler);
    this.onceHandlers.set(type, set);
    return this;
  }

  off(type: string, handler: Handler): this {
    this.handlers.get(type)?.delete(handler);
    this.onceHandlers.get(type)?.delete(handler);
    return this;
  }

  /** 등록된 처리기를 실제 지도처럼 호출한다. */
  emit(type: string, event: object = {}): void {
    for (const handler of [...(this.handlers.get(type) ?? [])]) handler(event as never);
    const once = [...(this.onceHandlers.get(type) ?? [])];
    this.onceHandlers.delete(type);
    for (const handler of once) handler(event as never);
  }

  /** 실제 지도의 `fire`. 이 가짜는 `emit`과 같다. */
  fire(type: string, event: object = {}): this {
    this.emit(type, event);
    return this;
  }

  listenerCount(type: string): number {
    return (this.handlers.get(type)?.size ?? 0) + (this.onceHandlers.get(type)?.size ?? 0);
  }

  addControl(control: ControlLike, position?: string): this {
    this.controls.push({ control, position });
    control.onAdd?.(this);
    return this;
  }

  setStyle(style: unknown, options?: unknown): this {
    this.styleCalls.push({ style, options });
    this.loadStyle(style);
    return this;
  }

  getStyle(): StyleLike & { layers: FakeLayer[] } {
    return { ...this.style, layers: [...this.layers] };
  }

  addSource(id: string, spec: Record<string, unknown>): this {
    if (this.sources.has(id)) throw new Error(`이미 있는 소스: ${id}`);
    this.sources.set(id, new FakeSource(spec));
    return this;
  }

  getSource(id: string): FakeSource | undefined {
    return this.sources.get(id);
  }

  removeSource(id: string): this {
    if (this.layers.some((layer) => layer.source === id)) throw new Error(`레이어가 쓰는 소스: ${id}`);
    if (!this.sources.delete(id)) throw new Error(`없는 소스: ${id}`);
    return this;
  }

  isSourceLoaded(id: string): boolean {
    return this.sources.has(id) && !this.loadingSources.has(id);
  }

  addLayer(layer: FakeLayer, beforeId?: string): this {
    if (this.getLayer(layer.id)) throw new Error(`이미 있는 레이어: ${layer.id}`);
    if (layer.source !== undefined && !this.sources.has(layer.source)) throw new Error(`없는 소스: ${layer.source}`);
    const index = beforeId === undefined ? this.layers.length : this.layerIndex(beforeId);
    this.layers.splice(index, 0, structuredClone(layer));
    return this;
  }

  getLayer(id: string): FakeLayer | undefined {
    return this.layers.find((layer) => layer.id === id);
  }

  removeLayer(id: string): this {
    this.layers.splice(this.layerIndex(id), 1);
    return this;
  }

  private layerIndex(id: string): number {
    const index = this.layers.findIndex((layer) => layer.id === id);
    if (index < 0) throw new Error(`없는 레이어: ${id}`);
    return index;
  }

  private layer(id: string): FakeLayer {
    return this.layers[this.layerIndex(id)] as FakeLayer;
  }

  setPaintProperty(id: string, name: string, value: unknown): this {
    const layer = this.layer(id);
    layer.paint = { ...layer.paint, [name]: value };
    return this;
  }

  setLayoutProperty(id: string, name: string, value: unknown): this {
    const layer = this.layer(id);
    layer.layout = { ...layer.layout, [name]: value };
    return this;
  }

  setFilter(id: string, filter: unknown): this {
    this.layer(id).filter = filter;
    return this;
  }

  addImage(id: string, image: unknown, options?: unknown): this {
    if (this.images.has(id)) throw new Error(`이미 있는 그림: ${id}`);
    this.images.set(id, { image, options });
    return this;
  }

  hasImage(id: string): boolean {
    return this.images.has(id);
  }

  removeImage(id: string): this {
    this.images.delete(id);
    return this;
  }

  getCenter(): { lng: number; lat: number } {
    return { ...this.center };
  }

  getZoom(): number {
    return this.zoom;
  }

  getCanvas(): HTMLCanvasElement {
    return this.canvas;
  }

  remove(): void {
    this.removeCount += 1;
  }
}

export class FakeControl {
  readonly args: unknown[];
  constructor(...args: unknown[]) {
    this.args = args;
  }
  onAdd(): HTMLElement {
    return document.createElement("div");
  }
}

export class FakeNavigationControl extends FakeControl {}
export class FakeScaleControl extends FakeControl {}

/** `vi.mock("maplibre-gl", ...)`로 가짜 모듈을 만들 때 쓰는 워커 주소 설정 함수 */
export const setWorkerUrl = vi.fn<(url: string) => void>();
export const addProtocol = vi.fn<(scheme: string, handler: unknown) => void>();

export const fakeMapLibre = {
  Map: FakeMap,
  NavigationControl: FakeNavigationControl,
  ScaleControl: FakeScaleControl,
} as unknown as MapLibreModule;
