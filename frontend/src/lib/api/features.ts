/** 후속 기능의 결과가 있는지 `GET /api/v1/features`. 만들지 않은 서버는 404로 답한다. */
import { request, type RequestOptions } from "./client";
import { object, oneOf, optional, type Check } from "./validate";

const NAMES = [
  "georef",
  "graph",
  "oldmap",
  "embedding",
  "timeline",
  "terrain",
  "literature",
  "laws",
  "workflow",
  "runs",
] as const;

export type FeatureName = (typeof NAMES)[number];
export type FeatureStatus = "available" | "missing" | "broken";
export type Features = Readonly<Record<FeatureName, FeatureStatus>>;

const featuresOf = (status: (name: FeatureName) => FeatureStatus): Features =>
  Object.fromEntries(NAMES.map((name) => [name, status(name)])) as Features;

const status = optional(oneOf("available", "missing", "broken"));
const checkGiven = object(Object.fromEntries(NAMES.map((name) => [name, status])) as Record<FeatureName, typeof status>);

/** 옛 서버는 새 이름을 모른다. 응답에 없는 열쇠는 "missing"이고, 셋이 아닌 값은 오류다. */
const checkFeatures: Check<Features> = (value, path) => {
  const given = checkGiven(value, path);
  return featuresOf((name) => given[name] ?? "missing");
};

const NONE = featuresOf(() => "missing");

export function getFeatures(options?: RequestOptions): Promise<Features> {
  return request({ url: "/api/v1/features", check: checkFeatures, timeoutMs: 20_000, whenMissing: NONE }, options);
}
