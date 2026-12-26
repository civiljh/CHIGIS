/**
 * 배경지도 스타일(JSON)을 받아 검증하고 지명을 화면의 언어로 바꾸는 함수 모음.
 * maplibre-gl을 불러오지 않으므로 브라우저 밖(vitest)에서도 실행된다.
 */
import { currentLanguage, type Language } from "@/lib/i18n/language";

export type JsonObject = Record<string, unknown>;

/** 최소한의 구조만 확인한 MapLibre 스타일. 나머지 검증은 MapLibre가 한다. */
export interface StyleJson {
  version: 8;
  sources: JsonObject;
  layers: JsonObject[];
  [key: string]: unknown;
}

export const DEFAULT_BASEMAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
export const BASEMAP_STYLE_TIMEOUT_MS = 8000;
export const FALLBACK_BACKGROUND = "#e9eef0";

export const BLANK_STYLE: StyleJson = {
  version: 8,
  name: "CHIGIS 단색 배경",
  sources: {},
  layers: [
    {
      id: "background",
      type: "background",
      paint: { "background-color": FALLBACK_BACKGROUND },
    },
  ],
};

/** MapLibre가 객체를 가공할 수 있으므로 매번 새 복사본을 쓴다. */
export function createBlankStyle(): StyleJson {
  return structuredClone(BLANK_STYLE);
}

/** 환경변수 값이 비어 있으면 기본 주소를 쓴다. */
export function resolveBasemapStyleUrl(raw: string | undefined): string {
  const trimmed = raw?.trim();
  return trimmed ? trimmed : DEFAULT_BASEMAP_STYLE_URL;
}

function isPlainObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isStyleJson(value: unknown): value is StyleJson {
  if (!isPlainObject(value)) return false;
  if (value["version"] !== 8) return false;
  if (!isPlainObject(value["sources"])) return false;
  const layers = value["layers"];
  if (!Array.isArray(layers)) return false;
  return layers.every(
    (layer) =>
      isPlainObject(layer) && typeof layer["id"] === "string" && typeof layer["type"] === "string",
  );
}

// ---- 지명 ------------------------------------------------------------------

/** `name`, `name:ko`, `name:latin`, `name_en` 같은 지명 속성 이름. `ref`, `housename` 등은 해당하지 않는다. */
const NAME_PROPERTY = /^name(?:[:_].*)?$/;
/** 예전 문자열 표기의 지명 토큰. 예: `{name}`, `{name:latin}` */
const NAME_TOKEN = /\{name(?:[:_][^}]*)?\}/;

/** `text-field`가 지명 속성을 쓰는가 */
export function referencesPlaceName(value: unknown): boolean {
  if (typeof value === "string") return NAME_TOKEN.test(value);
  if (Array.isArray(value)) {
    const [operator, property] = value;
    if (operator === "get" && typeof property === "string" && NAME_PROPERTY.test(property)) {
      return true;
    }
    return value.some(referencesPlaceName);
  }
  if (isPlainObject(value)) return Object.values(value).some(referencesPlaceName);
  return false;
}

/**
 * 그 언어의 지명 표현식. 한국어는 한글 이름을, 영어는 영어·로마자 이름을 먼저 쓰고 없으면 현지 이름을 쓴다.
 * 레이어마다 새 배열을 만든다.
 */
export function placeNameExpression(language: Language): unknown[] {
  return language === "en"
    ? ["coalesce", ["get", "name:en"], ["get", "name:latin"], ["get", "name"]]
    : ["coalesce", ["get", "name:ko"], ["get", "name"]];
}

/**
 * 지명을 쓰는 `text-field`만 그 언어의 표현식으로 바꾼 새 스타일을 돌려준다. 이미 바꾼 스타일에 다시 해도 된다.
 * 도로 번호(`ref`)처럼 지명이 아닌 표기와 입력 객체는 건드리지 않는다.
 */
export function localizeLabels(style: StyleJson, language: Language): StyleJson {
  const converted = structuredClone(style);
  for (const layer of converted.layers) {
    if (layer["type"] !== "symbol") continue;
    const layout = layer["layout"];
    if (!isPlainObject(layout)) continue;
    if (referencesPlaceName(layout["text-field"])) {
      layout["text-field"] = placeNameExpression(language);
    }
  }
  return converted;
}

// ---- 불러오기 ---------------------------------------------------------------

export type BasemapStyleErrorKind = "timeout" | "http" | "network" | "invalid";

export class BasemapStyleError extends Error {
  readonly kind: BasemapStyleErrorKind;
  readonly status: number | undefined;

  constructor(kind: BasemapStyleErrorKind, message: string, status?: number) {
    super(message);
    this.name = "BasemapStyleError";
    this.kind = kind;
    this.status = status;
  }
}

export interface FetchStyleOptions {
  fetchFn?: typeof fetch;
  timeoutMs?: number;
  /** 호출한 쪽의 취소 신호. 취소하면 BasemapStyleError가 아니라 AbortError를 던진다. */
  signal?: AbortSignal;
}

function createAbortError(): DOMException {
  return new DOMException("배경지도 스타일 요청이 취소되었습니다.", "AbortError");
}

/** 스타일 JSON을 제한 시간 안에 받아 구조를 검증한다. 지명은 바꾸지 않는다. */
export async function fetchStyleJson(
  url: string,
  options: FetchStyleOptions = {},
): Promise<StyleJson> {
  const { timeoutMs = BASEMAP_STYLE_TIMEOUT_MS, signal } = options;
  const fetchFn = options.fetchFn ?? globalThis.fetch.bind(globalThis);

  if (signal?.aborted) throw createAbortError();

  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const forwardAbort = (): void => controller.abort();
  signal?.addEventListener("abort", forwardAbort, { once: true });

  /** 취소·시간 초과·그 밖의 실패를 구분해 알맞은 오류로 바꾼다. */
  const toFailure = (cause: unknown, fallbackKind: "network" | "invalid"): Error => {
    if (timedOut) {
      return new BasemapStyleError(
        "timeout",
        `배경지도 스타일을 ${timeoutMs}ms 안에 받지 못했습니다.`,
      );
    }
    if (signal?.aborted) return createAbortError();
    const detail = cause instanceof Error ? cause.message : String(cause);
    return new BasemapStyleError(
      fallbackKind,
      fallbackKind === "network"
        ? `배경지도 스타일 서버에 연결하지 못했습니다: ${detail}`
        : `배경지도 스타일이 올바른 JSON이 아닙니다: ${detail}`,
    );
  };

  try {
    let response: Response;
    try {
      response = await fetchFn(url, {
        signal: controller.signal,
        credentials: "omit",
        headers: { Accept: "application/json" },
      });
    } catch (cause) {
      throw toFailure(cause, "network");
    }

    if (!response.ok) {
      throw new BasemapStyleError(
        "http",
        `배경지도 스타일 서버가 오류를 돌려주었습니다(HTTP ${response.status}).`,
        response.status,
      );
    }

    let body: unknown;
    try {
      body = await response.json();
    } catch (cause) {
      throw toFailure(cause, "invalid");
    }

    if (!isStyleJson(body)) {
      throw new BasemapStyleError("invalid", "배경지도 스타일의 형식이 올바르지 않습니다.");
    }
    return body;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", forwardAbort);
  }
}

export const toKoreanLabels = (style: StyleJson): StyleJson => localizeLabels(style, "ko");

/** 스타일을 받아 검증하고, 지명을 화면의 언어로 바꾼다. */
export async function loadBasemapStyle(
  url: string,
  options: FetchStyleOptions = {},
): Promise<StyleJson> {
  return localizeLabels(await fetchStyleJson(url, options), currentLanguage());
}
