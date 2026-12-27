"""FastAPI application entrypoint for WebPilot AI."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from app.api.routes import automations, health, metrics
from app.core.config import get_settings
from app.core.exceptions import ErrorCode, WebPilotError
from app.core.logging import configure_logging

_ERROR_STATUS_MAP: dict[ErrorCode, int] = {
    ErrorCode.INVALID_URL: status.HTTP_400_BAD_REQUEST,
    ErrorCode.DOMAIN_NOT_ALLOWED: status.HTTP_403_FORBIDDEN,
    ErrorCode.UNSAFE_DESTINATION: status.HTTP_403_FORBIDDEN,
    ErrorCode.NAVIGATION_TIMEOUT: status.HTTP_504_GATEWAY_TIMEOUT,
    ErrorCode.PAGE_NOT_AVAILABLE: status.HTTP_502_BAD_GATEWAY,
    ErrorCode.CONTENT_TOO_LARGE: status.HTTP_413_CONTENT_TOO_LARGE,
    ErrorCode.LLM_PROVIDER_ERROR: status.HTTP_502_BAD_GATEWAY,
    ErrorCode.LLM_INVALID_OUTPUT: status.HTTP_502_BAD_GATEWAY,
    ErrorCode.VALIDATION_ERROR: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ErrorCode.EXPORT_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
    ErrorCode.UNAUTHORIZED: status.HTTP_401_UNAUTHORIZED,
    ErrorCode.INTERNAL_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title="WebPilot AI",
        description=(
            "AI-powered web automation and structured data extraction API "
            "using Python, Playwright, FastAPI and Gemini."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    @application.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=()",
        )
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @application.exception_handler(WebPilotError)
    async def webpilot_error_handler(_: Request, exc: WebPilotError) -> JSONResponse:
        http_status = _ERROR_STATUS_MAP.get(exc.code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        return JSONResponse(
            status_code=http_status,
            content={"error_code": str(exc.code), "message": exc.message},
        )

    @application.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error_code": str(ErrorCode.INTERNAL_ERROR),
                "message": "An unexpected internal error occurred.",
            },
        )

    @application.get("/", tags=["root"])
    async def root() -> dict[str, str]:
        return {
            "name": "WebPilot AI",
            "version": "0.1.0",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    application.include_router(health.router, prefix="/api/v1")
    application.include_router(automations.router, prefix="/api/v1")
    application.include_router(metrics.router, prefix="/api/v1")
    return application


app = create_app()
