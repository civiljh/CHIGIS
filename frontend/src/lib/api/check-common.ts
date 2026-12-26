import type { AnalysisInfo, Bounds, HeritageRef, LonLat, NearbyHeritage, Warning } from "./types";
import { dateText, nullable, num, object, oneOf, optional, sized, text, type Check } from "./validate";

export const HERITAGE_TYPE_KEYS = ["tomb", "buddhist", "fortress", "living"] as const;
export const heritageTypeKey = oneOf(...HERITAGE_TYPE_KEYS);

export const analysisInfo: Check<AnalysisInfo> = object({
  analysis_id: text,
  created_at: dateText,
  model_version: text,
  feature_set_version: text,
  data_status: oneOf("real", "simulated", "experimental", "unknown"),
});

export const lonLat: Check<LonLat> = object({ lon: num, lat: num });

export const bounds = sized(4, num) as Check<Bounds>;

/** 자연유산처럼 유형을 정하지 않은 유산과 시대를 적지 않은 유산은 `null`이다. */
export const heritageShape = {
  code: text,
  name: text,
  name_ko: optional(text),
  designation: text,
  zone: oneOf("designated", "protection"),
  type: nullable(heritageTypeKey),
  era: nullable(text),
};

export const heritageRef: Check<HeritageRef> = object(heritageShape);

export const nearbyHeritage: Check<NearbyHeritage> = object({ ...heritageShape, distance_m: num });

export const warning: Check<Warning> = object({ code: text, message: text });
