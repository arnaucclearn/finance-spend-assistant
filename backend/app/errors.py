"""The errors of the API. The analyst gets a clear message and the log gets the cause."""

import logging
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.agent.agent import LLMError, LLMTimeoutError, NoVerifiedAnswerError

logger = logging.getLogger(__name__)


class LLMNotConfiguredError(Exception):
    """There is no API key."""


@dataclass(frozen=True)
class ApiError:
    status: int
    code: str
    message: str


API_ERRORS = {
    RequestValidationError: ApiError(422, "invalid_question", "Write a question of 1 to 500 characters."),
    LLMError: ApiError(502, "llm_error", "The AI service failed. Try again later."),
    NoVerifiedAnswerError: ApiError(
        502, "no_verified_answer", "I couldn't produce an answer I can verify. Try again or rephrase."
    ),
    LLMNotConfiguredError: ApiError(503, "llm_not_configured", "The AI service is not configured: add an API key."),
    LLMTimeoutError: ApiError(504, "llm_timeout", "The AI service took too long. Try again."),
}


def add_error_handlers(app: FastAPI) -> None:
    for error_type in API_ERRORS:
        app.add_exception_handler(error_type, _handle_error)


def _handle_error(request: Request, error: Exception) -> JSONResponse:
    api_error = API_ERRORS[type(error)]
    logger.error("%s: %s", api_error.code, error)
    content = {"error": {"code": api_error.code, "message": api_error.message}}
    response = JSONResponse(content, status_code=api_error.status)
    return response
