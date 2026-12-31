"use client";

/**
 * 옛 지도 읽기 화면의 지도. 공통 틀은 `ScreenMap`이며 이 페이지만의 `OverlayRegistry`를 쓴다. 칸과 점은
 * `OldmapOverlay`, 옛 지도 그림은 `HistoryLayer`(아래 층)다.
 */
import { useEffect, useImperativeHandle, useRef, useState, type ReactNode, type Ref } from "react";
import { ScreenMap, type LoadedMapLibre, type ScreenMapHandle } from "@/components/screen-map/screen-map";
import type { LonLatPair } from "@/lib/api/georef";
import { HistoryLayer, type HistoryPicture } from "@/lib/histmap/layer";
import { useLanguage } from "@/lib/i18n/language";
import { OverlayRegistry } from "@/lib/map/overlays";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import { OldmapOverlay, type Lookup, type OldmapView, type TileKind } from "@/lib/oldmap/overlay";

export type { LoadedMapLibre };

export interface OldmapMapHandle {
  /** 지도 가운데. 지도가 없으면 null */
  center(): LonLatPair | null;
  lookup(position: LonLatPair): Lookup;
  /** 지도가 화면에 보이게 옮긴다(좁은 화면에서 패널 아래를 보고 있을 때) */
  reveal(): void;
}

interface OldmapMapProps {
  ref: Ref<OldmapMapHandle>;
  view: OldmapView;
  /** null이면 옛 지도 그림을 그리지 않는다. */
  picture: HistoryPicture | null;
  opacity: number;
  /** 늘어나면 그 지도 파일을 다시 받는다. */
  retries: Readonly<Record<TileKind | "picture", number>>;
  onProbe: (position: LonLatPair) => void;
  onZoom: (zoom: number) => void;
  onTileFailed: (kind: TileKind | "picture", failed: boolean) => void;
  /** 지도 위에 겹치는 안내 */
  children?: ReactNode;
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

export function OldmapMap({ ref, loadMaplibre, ...props }: OldmapMapProps) {
  const { view, picture, opacity, retries, children } = props;
  // 문구를 새 언어로 다시 읽는다.
  useLanguage();
  const [registry] = useState(() => new OverlayRegistry());
  const screenRef = useRef<ScreenMapHandle>(null);
  const overlayRef = useRef<OldmapOverlay | null>(null);
  const historyRef = useRef<HistoryLayer | null>(null);

  /** 지도 안의 처리기와 효과가 언제나 지금의 값을 읽게 한다. */
  const latest = useRef(props);
  useEffect(() => {
    latest.current = props;
  });

  useImperativeHandle(ref, () => ({
    center: () => screenRef.current?.center() ?? null,
    lookup: (position) => overlayRef.current?.lookup(position) ?? "waiting",
    reveal: () => screenRef.current?.reveal(),
  }));

  useEffect(() => {
    const overlay = new OldmapOverlay(latest.current.view, (kind, failed) => latest.current.onTileFailed(kind, failed));
    overlayRef.current = overlay;
    const unregister = registry.register(overlay, "top");
    return () => {
      unregister();
      overlayRef.current = null;
    };
  }, [registry]);

  useEffect(() => {
    overlayRef.current?.setView(view);
  }, [view]);

  useEffect(() => {
    if (retries.land > 0) overlayRef.current?.reload("land");
  }, [retries.land]);
  useEffect(() => {
    if (retries.symbols > 0) overlayRef.current?.reload("symbols");
  }, [retries.symbols]);

  const pictureUrl = picture?.tiles.url ?? null;
  useEffect(() => {
    const info = latest.current.picture;
    if (!info || info.tiles.url !== pictureUrl) return;
    const layer = new HistoryLayer(info, latest.current.opacity, (failed) => latest.current.onTileFailed("picture", failed));
    historyRef.current = layer;
    const unregister = registry.register(layer, "backdrop");
    return () => {
      unregister();
      historyRef.current = null;
      // 그림을 끄거나 바꾸면 앞의 실패는 지난 일이다.
      latest.current.onTileFailed("picture", false);
    };
  }, [registry, pictureUrl, retries.picture]);

  // 타일 주소가 같은 새 정보(언어를 바꿔 다시 받은 것)는 출처 표기만 고친다.
  useEffect(() => {
    if (picture) historyRef.current?.update(picture);
  }, [picture]);

  useEffect(() => {
    historyRef.current?.setOpacity(opacity);
  }, [opacity]);

  return (
    <ScreenMap
      ref={screenRef}
      registry={registry}
      text={text.map}
      onProbe={(position) => latest.current.onProbe(position)}
      onZoom={(zoom) => latest.current.onZoom(zoom)}
      overlayAlign="start"
      loadMaplibre={loadMaplibre}
    >
      {children}
    </ScreenMap>
  );
}
