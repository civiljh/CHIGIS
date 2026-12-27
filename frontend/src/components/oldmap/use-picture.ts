"use client";

/**
 * 겹쳐 보는 옛 지도 그림. 칸의 자리는 자동 맞춤 시험판으로 찾았으므로 시험판 타일을 쓰고, 없으면 지금 방식의
 * 그림을 쓴다(그때는 화면이 어긋날 수 있다고 알린다).
 */
import { useMemo } from "react";
import { getGeoref } from "@/lib/api/georef";
import { getHistoryMap } from "@/lib/api/history-map";
import { isAbortError, type RequestOptions } from "@/lib/api";
import type { HistoryPicture } from "@/lib/histmap/layer";
import { qualityMessages } from "@/lib/quality/messages";
import { useRequest } from "@/lib/quality/use-request";
import type { PictureState } from "./view-section";

export type FoundPicture = { kind: "trial" | "current"; picture: HistoryPicture } | { kind: "absent" };

/** 시험판의 결과가 없거나 받지 못하면 지금 방식의 그림으로 넘어간다. */
export async function loadPicture(options: RequestOptions): Promise<FoundPicture> {
  try {
    const { result } = await getGeoref(options);
    if (result) {
      const { sha256, min_zoom, max_zoom, tile_size, bounds } = result.tiles;
      const url = `/tiles/georef.pmtiles?v=${sha256.slice(0, 12)}`;
      const picture = { tiles: { url, min_zoom, max_zoom, tile_size, bounds }, attribution: result.attribution };
      return { kind: "trial", picture };
    }
  } catch (error) {
    if (isAbortError(error)) throw error;
  }
  const { map } = await getHistoryMap(options);
  return map ? { kind: "current", picture: map } : { kind: "absent" };
}

export function usePicture(): { state: PictureState; picture: HistoryPicture | null; retry: () => void } {
  const { state, retry } = useRequest(loadPicture);
  const picture = state.status === "ready" && state.data.kind !== "absent" ? state.data.picture : null;
  const shown = useMemo<PictureState>(() => {
    if (state.status === "loading") return { kind: "loading" };
    if (state.status === "ready") return { kind: state.data.kind };
    return { kind: "failed", message: state.error?.message ?? qualityMessages.unexpected };
  }, [state]);
  return { state: shown, picture, retry };
}
