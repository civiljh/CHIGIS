# 도로 모양과 번지 (경주시, OpenStreetMap) — `osm_roads`

`chigis fetch`가 이 폴더의 파일을 검사해 `data/raw/`에 옮긴다. 원본은 자동으로 받지 않는다.
이 파일들과 README는 `uv run python -m chigis.address.snapshot`이 만든다. 직접 고치지 않는다.

- 출처: OpenStreetMap, Overpass API
- 출처 주소: <https://overpass-api.de/api/interpreter>
- 이용 조건: ODbL 1.0(https://opendatacommons.org/licenses/odbl/1-0/). 출처 표기가 필수이며, 이 자료를 고친 데이터베이스를 배포하면 같은 조건이 적용된다.
- 표기: © OpenStreetMap contributors
- 자료 기준일: OpenStreetMap 자료 시점 2026-12-24T07:05:45Z
- 원본 파일: `roads.json`, 14,129,820바이트, sha256 `c8dd6f54fa9ca1031cbc467d94e3b9858b1c701b075db40a26c8c6542b43222f`
- 원본을 받은 시각(UTC): 2026-12-24T07:07:33Z

## 추출 조건

- 주소 목록의 도로명과 이름이 같은 도로(highway)의 선. 경주시 경계와 만나지 않는 484개는 뺀다
- `addr:housenumber`가 '12' 또는 '12-3'이고 `addr:street`가 그 도로명인 객체의 자리(`addr:city`가 없거나 경주시). 경계 밖의 132곳은 뺀다
- 좌표는 WGS84 소수 6자리

## 파일과 열

- `roads.geojson.gz` (4,111건): GeoJSON LineString, 속성 `osm_id`, `name`(도로명)
- `houses.csv.gz` (496건): `road_code` 도로명코드(12자리), `main` 건물본번, `sub` 건물부번(없으면 0), `lon` 경도(WGS84, 소수 6자리), `lat` 위도(WGS84, 소수 6자리)
