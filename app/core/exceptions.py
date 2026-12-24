"""Domain exceptions mapped to standardized error categories."""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Standardized error codes defined in the PRD."""

    INVALID_URL = "INVALID_URL"
    DOMAIN_NOT_ALLOWED = "DOMAIN_NOT_ALLOWED"
    UNSAFE_DESTINATION = "UNSAFE_DESTINATION"
    NAVIGATION_TIMEOUT = "NAVIGATION_TIMEOUT"
    PAGE_NOT_AVAILABLE = "PAGE_NOT_AVAILABLE"
    CONTENT_TOO_LARGE = "CONTENT_TOO_LARGE"
    LLM_PROVIDER_ERROR = "LLM_PROVIDER_ERROR"
    LLM_INVALID_OUTPUT = "LLM_INVALID_OUTPUT"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    EXPORT_ERROR = "EXPORT_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class WebPilotError(Exception):
    """Base exception for WebPilot AI."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


class InvalidURLError(WebPilotError):
    """Raised when a URL is malformed or uses a disallowed scheme."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.INVALID_URL, message)


class DomainNotAllowedError(WebPilotError):
    """Raised when a URL host is not in the configured domain allowlist."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.DOMAIN_NOT_ALLOWED, message)


class UnsafeDestinationError(WebPilotError):
    """Raised when a URL resolves to a blocked/internal network address."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.UNSAFE_DESTINATION, message)


class NavigationTimeoutError(WebPilotError):
    """Raised when browser navigation exceeds the configured timeout."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.NAVIGATION_TIMEOUT, message)


class PageNotAvailableError(WebPilotError):
    """Raised when a target page cannot be loaded or returns an error status."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.PAGE_NOT_AVAILABLE, message)


class LLMProviderError(WebPilotError):
    """Raised when the configured LLM provider fails or times out."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.LLM_PROVIDER_ERROR, message)


class LLMInvalidOutputError(WebPilotError):
    """Raised when the LLM returns non-JSON or structurally invalid output."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.LLM_INVALID_OUTPUT, message)


class DataValidationError(WebPilotError):
    """Raised when extracted data fails Pydantic validation."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.VALIDATION_ERROR, message)


class ExportError(WebPilotError):
    """Raised when generating or resolving an exported file fails."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.EXPORT_ERROR, message)


class UnauthorizedError(WebPilotError):
    """Raised when a request fails API key authentication."""

    def __init__(self, message: str = "Missing or invalid API key.") -> None:
        super().__init__(ErrorCode.UNAUTHORIZED, message)
