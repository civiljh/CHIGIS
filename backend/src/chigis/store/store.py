"""분석 결과 저장소. 지금은 `data/build`의 파일을 읽는다.

API는 이 모듈의 좁은 인터페이스(`current`, `sources`, `model_comparison`)와 스냅샷만 쓰므로,
저장소를 PostGIS로 바꿔도 API는 그대로다 (ADR-0006).

- 처음 필요할 때 한 번 읽는다. 서버 기동과 health는 분석 결과가 없어도 된다.
- 요청마다 manifest 바이트를 비교해 바뀌었으면 다시 읽는다. 동시에 온 요청은 한 번만 읽는다.
- manifest가 없으면 이전 결과를 계속 주지 않는다.
- 읽기에 실패하면 manifest나 산출물 파일이 바뀌기 전까지 다시 읽지 않는다.
"""

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from chigis.catalog.store import catalog_path, load_catalog
from chigis.store import loader
from chigis.store.documents import ModelComparisonDocument
from chigis.store.errors import DataNotReadyError
from chigis.store.snapshot import AnalysisSnapshot, Source

logger = logging.getLogger(__name__)

_BUILD_DIRNAME: Final = "build"
_MANIFEST: Final = "manifest.json"


@dataclass(frozen=True)
class _Loaded:
    manifest: bytes
    snapshot: AnalysisSnapshot


@dataclass(frozen=True)
class _Failure:
    manifest: bytes
    files: loader.Fingerprint
    message: str


class AnalysisStore:
    """`data_dir`의 분석 결과를 읽기 전용으로 내준다."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._build_dir = data_dir / _BUILD_DIRNAME
        self._lock = threading.Lock()
        self._loaded: _Loaded | None = None
        self._failure: _Failure | None = None
        self._warned: set[tuple[str, str]] = set()
        self._warned_lock = threading.Lock()

    def current(self) -> AnalysisSnapshot:
        """지금 manifest의 분석 결과. 쓸 수 없으면 `DataNotReadyError`.

        한 요청에서는 한 번만 불러 그 스냅샷을 계속 쓴다.
        """
        manifest = self._read_manifest()
        loaded = self._loaded
        if loaded is not None and loaded.manifest == manifest:
            return loaded.snapshot
        with self._lock:
            # 기다리는 동안 결과가 다시 만들어졌을 수 있으므로 manifest를 다시 읽는다.
            manifest = self._read_manifest()
            loaded = self._loaded
            if loaded is not None and loaded.manifest == manifest:
                return loaded.snapshot
            return self._load(manifest)

    def _read_manifest(self) -> bytes:
        try:
            return (self._build_dir / _MANIFEST).read_bytes()
        except FileNotFoundError:
            self._loaded = None
            raise DataNotReadyError("분석 결과가 없습니다(manifest.json이 없음).") from None
        except OSError as error:
            logger.error("manifest.json을 읽지 못했습니다: %s", error)
            raise DataNotReadyError(str(error), transient=True) from error

    def _load(self, manifest: bytes) -> AnalysisSnapshot:
        """잠금을 잡은 상태에서만 부른다."""
        files = loader.fingerprint(self._build_dir)
        failure = self._failure
        if failure is not None and (failure.manifest, failure.files) == (manifest, files):
            raise DataNotReadyError(failure.message)
        # 옛 결과와 새 결과를 함께 메모리에 두지 않는다.
        self._loaded = None
        try:
            snapshot = loader.load_snapshot(self._build_dir, manifest)
        except DataNotReadyError as error:
            logger.error("분석 결과를 사용할 수 없습니다: %s", error)
            self._failure = None if error.transient else _Failure(manifest, files, str(error))
            raise
        self._failure = None
        self._loaded = _Loaded(manifest, snapshot)
        logger.info("분석 결과를 읽었습니다: %s", snapshot.analysis.analysis_id)
        return snapshot

    def sources(self, snapshot: AnalysisSnapshot) -> tuple[Source, ...]:
        """분석에 쓴 데이터셋을 카탈로그의 제목·출처 표시와 합친다.

        카탈로그는 부를 때마다 읽는다. 읽을 수 없으면 `CatalogError`. 카탈로그에 없는
        데이터셋은 빼지 않고 ID를 제목으로 쓴다.
        """
        records = {r.dataset_id: r for r in load_catalog(catalog_path(self._data_dir))}
        result = []
        for dataset_id, retrieved_at in snapshot.inputs.items():
            record = records.get(dataset_id)
            if record is None:
                self._warn_missing(snapshot.analysis.analysis_id, dataset_id)
            result.append(
                Source(
                    dataset_id=dataset_id,
                    title=dataset_id if record is None else record.title,
                    attribution=() if record is None else tuple(record.attribution or ()),
                    retrieved_at=retrieved_at,
                )
            )
        return tuple(result)

    def model_comparison(self, snapshot: AnalysisSnapshot) -> ModelComparisonDocument | None:
        """`chigis compare-models`의 결과. 없거나 다른 분석의 비교면 None, 깨졌으면
        `DataNotReadyError`.

        manifest에 없는 파일이라 분석 결과와 따로, 부를 때마다 읽는다.
        """
        try:
            return loader.load_model_comparison(self._build_dir, snapshot.analysis.analysis_id)
        except DataNotReadyError as error:
            logger.error("모델 비교 결과를 사용할 수 없습니다: %s", error)
            raise

    def _warn_missing(self, analysis_id: str, dataset_id: str) -> None:
        with self._warned_lock:
            if (analysis_id, dataset_id) in self._warned:
                return
            self._warned.add((analysis_id, dataset_id))
        logger.warning("카탈로그에 없는 데이터셋입니다: %s", dataset_id)
