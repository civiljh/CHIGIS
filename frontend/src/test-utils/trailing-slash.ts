/**
 * 빌드는 next.config의 `trailingSlash`를 따르지만 시험에는 그 설정이 없어 `next/link`가 끝의 `/`를 뗀다.
 * 안의 링크 주소를 보는 시험 파일이 가져와 빌드와 같게 맞춘다.
 */
process.env["__NEXT_TRAILING_SLASH"] = "true";
