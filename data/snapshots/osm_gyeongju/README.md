# OpenStreetMap 스냅샷 — 경주시 행정경계·하천 (`osm_gyeongju`)

이 폴더의 두 파일은 Overpass API에서 받은 OpenStreetMap 자료를 저장소에 보관한 것이다.
`chigis fetch`는 기본으로 이 스냅샷을 쓰고, `--force`일 때만 서버에서 새로 받아 바꾼다.
이 파일들과 README는 수집기가 만든다. 직접 고치지 않는다.

- 출처: OpenStreetMap, Overpass API <https://overpass-api.de/api/interpreter>
- 라이선스: Open Data Commons Open Database License (ODbL) 1.0
  <https://opendatacommons.org/licenses/odbl/1-0/>
- 표기: © OpenStreetMap contributors
- 좌표계: EPSG:4326(경도, 위도), 소수점 6자리

## 자료 시점

| 파일 | 내용 | 자료 시점 (`osm3s.timestamp_osm_base`) | 받은 시각 (UTC) |
|---|---|---|---|
| `boundary.geojson` | 경주시 행정경계(relation 7740688), 바다를 포함한다 | 2026-12-22T00:43:49Z | 2026-12-22T00:44:55Z |
| `waterways.geojson.gz` | 하천 선 1039건(river 85 · stream 929 · canal 25) | 2026-12-22T00:44:51Z | 2026-12-22T00:46:37Z |

## 추출 조건

- 경계: `[out:json][timeout:90];relation(7740688);out geom;`
- 하천: `[out:json][timeout:150][bbox:35.58,128.92,36.13,129.58];way["waterway"~"^(river|stream|canal)$"];out geom;`
- 경계는 outer 역할의 선을 이어 MultiPolygon으로 만들었다. 닫히지 않으면 저장하지 않는다.
- 하천은 way의 선을 그대로 썼다. 질의 범위에 걸치는 선은 범위 밖 부분까지 담긴다.
- 유적·문화재 객체는 받지 않는다.
