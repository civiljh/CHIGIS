"use client";

/**
 * 위치 맞춤 화면의 지도. 공통 틀은 `ScreenMap`이며 이 페이지만의 `OverlayRegistry`를 넣어 지도 화면의 저장소와
 * 섞이지 않게 한다. 옛 지도 그림은 `HistoryLayer`(아래 층), 벡터 그림은 `GeorefOverlay`다.
 */
import { useEffect, useRef, useState, type ReactNode, type Ref } from "react";
import { ScreenMap, type LoadedMapLibre, type ScreenMapHandle } from "@/components/screen-map/screen-map";
import type { LonLatPair } from "@/lib/api/georef";
import { georefMessages as text } from "@/lib/georef/messages";
import type { MapData } from "@/lib/georef/map-data";
import { GeorefOverlay, type Hit } from "@/lib/georef/overlay";
import { HistoryLayer, type HistoryPicture } from "@/lib/histmap/layer";
import { useLanguage } from "@/lib/i18n/language";
import { OverlayRegistry } from "@/lib/map/overlays";

export type { LoadedMapLibre };

/** 누른 자리에서 가장 가까운 것을 찾는 거리(화소). 손가락도 있으므로 지도 화면의 마우스보다 넉넉히 둔다. */
const CLICK_REACH_PX = 10;

/** 지도를 누른 자리. `hit`은 가장 위의 것, `pointKey`는 점만 찾은 것 */
export interface MapProbe {
  position: LonLatPair;
  hit: Hit | null;
  pointKey: string | null;
}

export type GeorefMapHandle = ScreenMapHandle;

interface GeorefMapProps {
  ref: Ref<GeorefMapHandle>;
  data: MapData;
  /** null이면 옛 지도 그림을 그리지 않는다. */
  picture: HistoryPicture | null;
  opacity: number;
  canDrag: boolean;
  /** 지도 가운데 십자를 늘 보인다(점을 더하는 중) */
  marked: boolean;
  tileRetry: number;
  onProbe: (probe: MapProbe) => void;
  onMoved: (key: string, position: LonLatPair) => void;
  onTileFailed: (failed: boolean) => void;
  /** 지도 위에 겹치는 안내 */
  children?: ReactNode;
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

function probeAt(overlay: GeorefOverlay | null, onProbe: (probe: MapProbe) => void, position: LonLatPair): void {
  if (!overlay) return;
  onProbe({
    position,
    hit: overlay.hitAt(position, CLICK_REACH_PX),
    pointKey: overlay.pointAt(position, CLICK_REACH_PX),
  });
}

export function GeorefMap({ ref, loadMaplibre, ...props }: GeorefMapProps) {
  const { data, picture, opacity, marked, tileRetry, children } = props;
  // 문구를 새 언어로 다시 읽는다.
  useLanguage();
  const [registry] = useState(() => new OverlayRegistry());
  const overlayRef = useRef<GeorefOverlay | null>(null);
  const historyRef = useRef<HistoryLayer | null>(null);

  /** 지도 안의 처리기와 효과가 언제나 지금의 값을 읽게 한다. */
  const latest = useRef(props);
  useEffect(() => {
    latest.current = props;
  });

  useEffect(() => {
    const overlay = new GeorefOverlay(latest.current.data, {
      canDrag: () => latest.current.canDrag,
      onMoved: (key, position) => latest.current.onMoved(key, position),
    });
    overlayRef.current = overlay;
    const unregister = registry.register(overlay, "top");
    return () => {
      unregister();
      overlayRef.current = null;
    };
  }, [registry]);

  useEffect(() => {
    overlayRef.current?.setData(data);
  }, [data]);

  const pictureUrl = picture?.tiles.url ?? null;
  // 그림을 바꾸면(지금 방식 ↔ 시험판) 소스를 새로 넣고, 다시 받기를 눌러도 그렇게 한다.
  useEffect(() => {
    const info = latest.current.picture;
    if (!info || info.tiles.url !== pictureUrl) return;
    const layer = new HistoryLayer(info, latest.current.opacity, (failed) => latest.current.onTileFailed(failed));
    historyRef.current = layer;
    const unregister = registry.register(layer, "backdrop");
    return () => {
      unregister();
      historyRef.current = null;
      // 그림을 끄거나 바꾸면 앞의 실패는 지난 일이다.
      latest.current.onTileFailed(false);
    };
  }, [registry, pictureUrl, tileRetry]);

  // 타일 주소가 같은 새 정보(언어를 바꿔 다시 받은 것)는 출처 표기만 고친다.
  useEffect(() => {
    if (picture) historyRef.current?.update(picture);
  }, [picture]);

  useEffect(() => {
    historyRef.current?.setOpacity(opacity);
  }, [opacity]);

  return (
    <ScreenMap
      ref={ref}
      registry={registry}
      text={text.map}
      marked={marked}
      onProbe={(position) => probeAt(overlayRef.current, latest.current.onProbe, position)}
      loadMaplibre={loadMaplibre}
    >
      {children}
    </ScreenMap>
  );
}
