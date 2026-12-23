from importlib.metadata import PackageNotFoundError, version
from typing import Final

APP_NAME: Final = "CHIGIS"

try:
    __version__ = version("chigis")
except PackageNotFoundError:  # 설치하지 않고 소스 폴더에서 직접 불러온 경우
    __version__ = "0+unknown"

__all__ = ["APP_NAME", "__version__"]
