/** 개발 구역 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { checkStatusEn, dataStatusEn, developmentTypeEn, exportFileEn, zoneEn, zoneKindEn } from "./messages.en";
import { checkStatusKo, dataStatusKo, developmentTypeKo, exportFileKo, zoneKindKo, zoneKo } from "./messages.ko";

export const zoneMessages = localized(zoneKo, zoneEn);

/** 내보낸 GeoJSON 파일 안에 넣는 문구 */
export const exportFileMessages = localized(exportFileKo, exportFileEn);

/** 개발 유형의 이름. 보고서도 같은 이름을 쓴다. */
export const DEVELOPMENT_TYPE_LABELS = localized(developmentTypeKo, developmentTypeEn);
export const CHECK_STATUS_LABELS = localized(checkStatusKo, checkStatusEn);
export const ZONE_KIND_LABELS = localized(zoneKindKo, zoneKindEn);

/** 지도 화면과 같은 이름을 쓴다. 보고서도 여기서 가져간다. */
export const DATA_STATUS_LABELS = localized(dataStatusKo, dataStatusEn);
