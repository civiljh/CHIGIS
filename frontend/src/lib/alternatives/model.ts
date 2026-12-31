/**
 * 개발 대안 비교 계획의 모양(ADR-0019). 이 브라우저와 내려받는 파일에만 둔다.
 * 결과는 응답 전체가 아니라 표에 필요한 요약(`Digest`)만 남기고, 요약에는 언어에 매인 글을 되도록 담지 않는다.
 */
import type { CheckStatus, DataStatus, HeritageTypeKey, PolygonGeometry, ZoneConditions, ZoneKind } from "@/lib/api";
import type { Language } from "@/lib/i18n/language";
import type { ConditionForm } from "@/lib/zone/conditions";

export const MAX_PLANS = 10;
export const MAX_ALTERNATIVES = 6;
/** 서버가 대안 하나에 받는 구역의 수 */
export const MAX_ALTERNATIVE_ZONES = 10;
export const MAX_VERSIONS = 20;
export const MAX_MEMO_LENGTH = 1000;

/** 대안에 담은 구역. 지도의 구역을 만들 때 복사한 것이라 지도에서 고치거나 지워도 바뀌지 않는다. */
export interface PlanZone {
  id: string;
  name: string;
  geometry: PolygonGeometry;
  /** `form.buffer`는 쓰지 않는다. 주변 거리는 대안마다 하나다. */
  form: ConditionForm;
}

/** 서버로 보낸 값에서 이름을 뺀 것. 지금 입력과 같은지 볼 때 쓴다. */
export interface AlternativeInput {
  buffer_m: number;
  zones: readonly { geometry: PolygonGeometry; conditions: Required<ZoneConditions> }[];
}

export interface LevelShare {
  area: number;
  percent: number;
}

export interface DigestStats {
  /** 등급 1–5 순서 */
  shares: readonly LevelShare[];
  mean: number;
}

/** 표에 필요한 값만 남긴 분석 결과 */
export interface Digest {
  analysisId: string;
  dataStatus: DataStatus;
  analyzedAt: string;
  lawCheckedOn: string;
  sourceIds: readonly string[];
  /** 서버가 글을 만든 언어. 모르는 열쇠에만 쓰는 서버의 글에 붙인다. */
  language: Language;
  zoneCount: number;
  area: number;
  sumArea: number;
  overlapArea: number;
  analyzedArea: number;
  excludedArea: number;
  outsideArea: number;
  risk: DigestStats & { max: number };
  confidence: DigestStats & { min: number };
  uncertainty: DigestStats & { max: number };
  types: readonly { key: HeritageTypeKey; name: string; mean: number; max: number }[];
  heritage: {
    /** 겹치는 지정·보호구역. 이름은 한국어다(영어 이름은 화면이 코드로 찾는다). */
    overlaps: readonly { code: string; name: string; zone: ZoneKind }[];
    /** 주변 거리 안의 다른 지정·보호구역 수 */
    nearby: number;
    /** 가장 가까운 지정·보호구역까지의 거리(m). 자료가 없으면 `null` */
    nearest: number | null;
  };
  impact: {
    excavationArea: number;
    zonesAssumed: number;
    volume: number | null;
    zonesWithoutDepth: number;
    highRiskArea: number;
    overlapMin: number;
    overlapMax: number;
  };
  /** 요청의 구역 순서대로 '높음' 이상 비율 */
  zoneHighShares: readonly number[];
  checks: readonly { key: string; status: CheckStatus; title: string }[];
  opinion: { key: string; text: string; zoneIndexes: readonly number[] };
  warnings: readonly { code: string; message: string }[];
}

export interface StoredResult {
  input: AlternativeInput;
  digest: Digest;
}

export interface Alternative {
  id: string;
  name: string;
  /** 주변 거리의 입력값(글자). 비우면 500m다. */
  buffer: string;
  zones: readonly PlanZone[];
  result: StoredResult | null;
}

export interface PlanVersion {
  id: string;
  name: string;
  savedAt: string;
  /** 파일에서 불러온 기록인지. 그 결과는 이 브라우저에서 분석한 것이 아니다. */
  fromFile: boolean;
  baselineId: string | null;
  alternatives: readonly Alternative[];
}

export interface Plan {
  id: string;
  name: string;
  memo: string;
  /** 대안이 있으면 늘 그 가운데 하나다. 대안이 없으면 `null` */
  baselineId: string | null;
  alternatives: readonly Alternative[];
  versions: readonly PlanVersion[];
  createdAt: string;
  updatedAt: string;
}
