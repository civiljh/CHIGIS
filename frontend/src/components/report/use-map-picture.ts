/** 보고서의 지도 그림을 한 번 만들고 그 상태를 알려 준다. 인쇄 단추와 그림 자리가 같은 값을 본다. */
import { useEffect, useState } from "react";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { renderMapImage, type MapImage } from "./render-map-image";
import type { MetaState } from "./report-sections";

export type MapPictureState = MapImage | { status: "pending" } | { status: "failed"; reason: "meta" };

export function useMapPicture(input: ZoneReportInput, meta: MetaState): MapPictureState {
  const [image, setImage] = useState<MapImage | null>(null);
  const data = meta.status === "ready" ? meta.meta : null;

  useEffect(() => {
    if (!data) return;
    const controller = new AbortController();
    const { request, analysis } = input;
    renderMapImage(
      {
        meta: data,
        geometry: request.geometry,
        bounds: analysis.zone.bounds,
        bufferM: analysis.surroundings.buffer_m,
      },
      controller.signal,
    ).then(
      (result) => {
        if (!controller.signal.aborted) setImage(result);
      },
      (error: unknown) => {
        console.error("지도 그림을 만들지 못했습니다.", error);
        if (!controller.signal.aborted) setImage({ status: "failed", reason: "load" });
      },
    );
    return () => controller.abort();
  }, [data, input]);

  if (meta.status === "failed") return { status: "failed", reason: "meta" };
  return image ?? { status: "pending" };
}
