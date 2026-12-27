import logging
from collections.abc import Mapping
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, JsonValue
from starlette.exceptions import HTTPException

from chigis.i18n.language import is_translated_path, language_of

logger = logging.getLogger(__name__)

NOT_FOUND_MESSAGE: Final = "요청한 API를 찾을 수 없습니다."
METHOD_NOT_ALLOWED_MESSAGE: Final = "허용되지 않은 요청 방식입니다."
VALIDATION_MESSAGE: Final = "요청 형식이 올바르지 않습니다."
INTERNAL_ERROR_MESSAGE: Final = "서버에서 오류가 발생했습니다."
# 처리하지 못한 예외의 응답은 언어 미들웨어 밖에서 나가므로 영어 문장을 여기에도 둔다.
INTERNAL_ERROR_MESSAGE_EN: Final = "A server error occurred."
HTTP_ERROR_MESSAGE: Final = "요청을 처리할 수 없습니다."
# 틀린 항목을 모두 적으면 작은 본문(수백 KB)이 수 MB의 응답이 되어 작은 서버의 메모리가 넘친다.
MAX_VALIDATION_DETAILS: Final = 100


class ErrorBody(BaseModel):
    code: str = Field(description="오류 종류를 나타내는 영문 식별자")
    message: str = Field(description="사용자에게 보여 줄 한국어 설명")
    details: JsonValue = Field(
        default=None,
        description="추가 정보. validation_error에서는 [{field, reason}] 목록이고, 없으면 null",
    )


class ErrorResponse(BaseModel):
    error: ErrorBody


class AppError(Exception):
    """응답 형식이 정해진 오류. 발생시키면 공통 오류 형식으로 응답한다."""

    def __init__(
        self, code: str, message: str, status_code: int, details: JsonValue = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


# OpenAPI 문서에 오류 스키마를 보이게 하고, FastAPI 기본 422 스키마(HTTPValidationError)를 대체한다.
ERROR_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    404: {"model": ErrorResponse, "description": NOT_FOUND_MESSAGE},
    405: {"model": ErrorResponse, "description": METHOD_NOT_ALLOWED_MESSAGE},
    422: {"model": ErrorResponse, "description": VALIDATION_MESSAGE},
    500: {"model": ErrorResponse, "description": INTERNAL_ERROR_MESSAGE},
}

_HTTP_ERRORS: Final[Mapping[int, tuple[str, str]]] = {
    404: ("not_found", NOT_FOUND_MESSAGE),
    405: ("method_not_allowed", METHOD_NOT_ALLOWED_MESSAGE),
}
_OTHER_HTTP_ERROR: Final = ("http_error", HTTP_ERROR_MESSAGE)

_REASON_REQUIRED: Final = "필수 항목입니다."
_REASON_FORMAT: Final = "값의 형식이 올바르지 않습니다."
_REASON_RANGE: Final = "허용 범위를 벗어났습니다."
_REASON_SIZE: Final = "길이 또는 항목 수가 허용 범위를 벗어났습니다."
_REASON_CHOICE: Final = "허용되지 않은 값입니다."
_REASON_EXTRA: Final = "허용되지 않은 항목입니다."
_REASON_JSON: Final = "JSON 형식이 올바르지 않습니다."
_REASON_DEFAULT: Final = "값이 올바르지 않습니다."

# pydantic 오류 type별 한국어 사유. pydantic의 msg는 영어이고 입력값을 포함할 수 있어 쓰지 않는다.
_REASON_BY_TYPE: Final[Mapping[str, str]] = {
    "missing": _REASON_REQUIRED,
    "json_invalid": _REASON_JSON,
    "extra_forbidden": _REASON_EXTRA,
    "literal_error": _REASON_CHOICE,
    "enum": _REASON_CHOICE,
    "greater_than": _REASON_RANGE,
    "greater_than_equal": _REASON_RANGE,
    "less_than": _REASON_RANGE,
    "less_than_equal": _REASON_RANGE,
    "string_too_short": _REASON_SIZE,
    "string_too_long": _REASON_SIZE,
    "too_short": _REASON_SIZE,
    "too_long": _REASON_SIZE,
    "string_pattern_mismatch": _REASON_FORMAT,
}
_FORMAT_SUFFIXES: Final = ("_type", "_parsing")


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: JsonValue = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, details=details))
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        headers=dict(headers) if headers else None,
    )


def _validation_reason(error_type: str) -> str:
    reason = _REASON_BY_TYPE.get(error_type)
    if reason is not None:
        return reason
    if error_type.endswith(_FORMAT_SUFFIXES):
        return _REASON_FORMAT
    return _REASON_DEFAULT


def _validation_field(error_type: str, location: tuple[Any, ...]) -> str:
    if error_type == "json_invalid":
        # 위치 정보가 문자 번호(body.12)로 나오므로 본문 전체로 묶는다.
        return "body"
    return ".".join(str(part) for part in location)


def validation_details(exc: RequestValidationError) -> list[JsonValue]:
    """사용자가 보낸 값은 빼고 어느 항목이 왜 틀렸는지만, 앞의 `MAX_VALIDATION_DETAILS`개만."""
    details: list[JsonValue] = [
        {
            "field": _validation_field(error["type"], tuple(error["loc"])),
            "reason": _validation_reason(error["type"]),
        }
        for error in exc.errors()[:MAX_VALIDATION_DETAILS]
    ]
    return details


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    code, message = _HTTP_ERRORS.get(exc.status_code, _OTHER_HTTP_ERROR)
    # exc.detail은 영어이거나 입력값을 포함할 수 있어 쓰지 않는다. Allow 같은 헤더는 유지한다.
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(422, "validation_error", VALIDATION_MESSAGE, validation_details(exc))


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # 예외 내용은 서버 로그에만 남기고 응답에는 넣지 않는다.
    logger.error("처리되지 않은 예외: %s %s", request.method, request.url.path, exc_info=exc)
    # 이 응답은 언어 미들웨어를 거치지 않으므로 여기서 언어를 고른다(ADR-0014).
    if not is_translated_path(request.scope["path"]):
        return error_response(500, "internal_error", INTERNAL_ERROR_MESSAGE)
    language = language_of(request.scope)
    message = INTERNAL_ERROR_MESSAGE_EN if language == "en" else INTERNAL_ERROR_MESSAGE
    headers = {"Vary": "Accept-Language", "Content-Language": language}
    return error_response(500, "internal_error", message, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    # 데코레이터 형태로 등록해야 mypy가 핸들러의 구체적인 예외 타입을 문제 삼지 않는다.
    app.exception_handler(AppError)(handle_app_error)
    app.exception_handler(HTTPException)(handle_http_exception)
    app.exception_handler(RequestValidationError)(handle_validation_error)
    app.exception_handler(Exception)(handle_unexpected_error)
