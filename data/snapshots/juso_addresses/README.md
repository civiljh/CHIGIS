# 도로명주소와 지번 (경주시) — `juso_addresses`

`chigis fetch`가 이 폴더의 파일을 검사해 `data/raw/`에 옮긴다. 원본은 자동으로 받지 않는다.
이 파일들과 README는 `uv run python -m chigis.address.snapshot`이 만든다. 직접 고치지 않는다.

- 출처: 행정안전부, 주소기반산업지원서비스(business.juso.go.kr)의 '도로명주소 한글' 전체분
- 출처 주소: <https://www.data.go.kr/data/15050417/fileData.do>
- 이용 조건: 공공데이터포털에 "이용허락범위 제한 없음"으로 표기(15050417). 파일은 주소기반산업지원서비스(business.juso.go.kr)의 "도로명주소 한글" 전체분을 받았다.
- 표기: 행정안전부 도로명주소
- 자료 기준일: 2026년 11월 자료(ZIP 안 파일의 날짜 2026-12-02)
- 원본 파일: `RNADDR_KOR_2611.zip`, 92,218,998바이트, sha256 `7f17e1240f70b9d25d540833095d3c819ffced45eef9ef41c258cfd4e4b2bee6`
- 원본을 받은 시각(UTC): 2026-12-24T07:03:05Z

## 추출 조건

- `rnaddrkor_gyeongbuk.txt`에서 도로명코드 앞 다섯 자리가 47130(경주시)인 줄
- `jibun_rnaddrkor_gyeongbuk.txt`에서 위 주소의 관련 지번
- `names.json`은 그 주소들의 도로명코드·법정동코드와 이름(읍·면·동, 리)

## 파일과 열

- `addresses.csv.gz` (77,855건): `road_code` 도로명코드(12자리), `underground` 지하여부(0 지상, 1 지하, 2 공중), `main` 건물본번, `sub` 건물부번(없으면 0), `town_code` 법정동코드(10자리), `mountain` 산 여부, `lot_main` 지번 본번, `lot_sub` 지번 부번(없으면 0), `postal_code` 우편번호, `building_name` 건축물대장 건물명, 없으면 시군구 건물명
- `lots.csv.gz` (10,405건): `road_code` 도로명코드(12자리), `underground` 지하여부(0 지상, 1 지하, 2 공중), `main` 건물본번, `sub` 건물부번(없으면 0), `town_code` 법정동코드(10자리), `mountain` 산 여부, `lot_main` 지번 본번, `lot_sub` 지번 부번(없으면 0)
- `names.json` (도로 1,495개, 법정동 186개): `roads` 도로명코드 → 도로명, `towns` 법정동코드 → [읍·면·동, 리]
