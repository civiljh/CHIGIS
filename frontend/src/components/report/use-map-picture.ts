/** 보고서의 지도 그림을 만들고 그 상태를 알려 준다. 인쇄 단추와 그림 자리가 같은 값을 본다. */
import { useEffect, useState } from "react";
import type { Language } from "@/lib/i18n/language";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { renderMapImage, type MapImage } from "./render-map-image";
import type { MetaState } from "./report-sections";

export type MapPictureState = MapImage | { status: "pending" } | { status: "failed"; reason: "meta" };

/** 그림 안의 글(축척, 출처, 지도 글자)이 화면의 언어를 따르도록 언어가 바뀌면 다시 만든다. */
export function useMapPicture(input: ZoneReportInput, meta: MetaState, language: Language): MapPictureState {
  const [made, setMade] = useState<{ language: Language; image: MapImage } | null>(null);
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
      (image) => {
        if (!controller.signal.aborted) setMade({ language, image });
      },
      (error: unknown) => {
        console.error("지도 그림을 만들지 못했습니다.", error);
        if (!controller.signal.aborted) setMade({ language, image: { status: "failed", reason: "load" } });
      },
    );
    return () => controller.abort();
  }, [data, input, language]);

  if (meta.status === "failed") return { status: "failed", reason: "meta" };
  return made?.language === language ? made.image : { status: "pending" };
}
