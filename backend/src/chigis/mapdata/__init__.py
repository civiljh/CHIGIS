"""지도 자료 생성 (docs/API.md 2장).

분석 결과(data/build)와 원본 경계·하천·유산 자료로 벡터 타일(PMTiles), 참고 레이어(GeoJSON),
서버가 쓰는 공간 자료(context.gpkg)를 만든다. `chigis build`의 한 단계이며, 분석을 다시 하지 않고
이 단계만 실행할 때는 `python -m chigis.mapdata`를 쓴다.

하위 모듈은 여기서 불러오지 않는다. `-m` 실행 때 같은 모듈이 두 번 실행된다는 경고를 피한다.
"""
