/** 화면의 수 표기. 어긋남과 오차는 서버가 소수 첫째 자리까지 주므로 그대로 보인다. */
import type { LonLatPair } from "@/lib/api/georef";
import { messages } from "@/lib/messages";

const oneDecimalFormat = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** 표 안의 값(단위는 표의 제목에 있다) */
export const oneDecimal = (value: number): string => oneDecimalFormat.format(value + 0);

/** "29.1m"(영어는 "29.1 m") */
export const meters = (value: number): string => messages.format.meters(oneDecimal(value));

const atMostOneFormat = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 1 });

/** 끝의 0을 빼고 소수 첫째 자리까지: 설정값("2,457.6m")과 인쇄된 높이("101.8m", "295m") */
export const trimmedMeters = (value: number): string => messages.format.meters(atMostOneFormat.format(value + 0));

/** 범례처럼 짧게: 1km부터는 km, 끝의 0은 뺀다("2km", "1.5km", "800m") */
export const shortDistance = (value: number): string =>
  value >= 1000 ? messages.format.kilometers(atMostOneFormat.format(value / 1000)) : trimmedMeters(value);

/** 고치고 옮긴 자리를 서버의 경위도 자릿수(7)에 맞춘다. */
export const round7 = ([lon, lat]: LonLatPair): LonLatPair => [Math.round(lon * 1e7) / 1e7, Math.round(lat * 1e7) / 1e7];
