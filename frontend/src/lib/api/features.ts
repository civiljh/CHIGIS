/** 후속 기능의 결과가 있는지 `GET /api/v1/features`. 만들지 않은 서버는 404로 답한다. */
import { request, type RequestOptions } from "./client";
import { object, oneOf, type Check } from "./validate";

export type FeatureName = "georef" | "graph" | "oldmap" | "embedding";
export type FeatureStatus = "available" | "missing" | "broken";
export type Features = Readonly<Record<FeatureName, FeatureStatus>>;

const status = oneOf("available", "missing", "broken");

const checkFeatures: Check<Features> = object({ georef: status, graph: status, oldmap: status, embedding: status });

const NONE: Features = { georef: "missing", graph: "missing", oldmap: "missing", embedding: "missing" };

export function getFeatures(options?: RequestOptions): Promise<Features> {
  return request({ url: "/api/v1/features", check: checkFeatures, timeoutMs: 20_000, whenMissing: NONE }, options);
}
