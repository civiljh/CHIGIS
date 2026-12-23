"""모델 비교(MODEL-001): 환경 유사도를 랜덤 포레스트·XGBoost·두 모델의 평균으로 바꿔 본다.

지금 위험도와 같은 공간 블록 검증으로 견준다. 공식 지수와 `chigis build`의 산출물은 바꾸지 않는다.

`scikit-learn`과 `xgboost-cpu`는 `models` 의존성 묶음이고 `chigis compare-models`를 실행할 때만
가져온다. 서버와 `chigis build`는 두 패키지 없이 동작해야 하므로, 이 패키지의 어느 모듈도 파일
맨 위에서 두 패키지를 가져오지 않는다(`models.require_packages`).
"""
