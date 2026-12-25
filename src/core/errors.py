"""Typed error taxonomy with stable codes and HTTP statuses (NFR-5).

Every error type maps to one stable ``C9-<DOMAIN>-<NNN>`` code and one standard
HTTP status. ``C9-MODEL-002`` and ``C9-RATE-004`` are named by FR-15 and FR-18
and stay reserved until those requirements are implemented.
"""

from typing import ClassVar, Final, TypedDict

RESERVED_ERROR_CODES: Final[dict[str, str]] = {
    "C9-MODEL-002": "model registry errors (FR-8, FR-15)",
    "C9-RATE-004": "rate limit and body size errors (FR-18)",
}


class ErrorEnvelope(TypedDict):
    """Wire shape of every API error (NFR-5, FR-15)."""

    code: str
    message: str
    request_id: str
    remediation: str


class RetakeLabError(Exception):
    """Base exception for RetakeLab errors."""

    code: ClassVar[str] = "C9-INTERNAL-008"
    http_status: ClassVar[int] = 500
    default_remediation: ClassVar[str] = (
        "Retry the request. If it fails again, find this request_id in the service log."
    )

    def __init__(self, message: str, *, remediation: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.remediation = remediation if remediation is not None else self.default_remediation

    def envelope(self, request_id: str) -> ErrorEnvelope:
        return ErrorEnvelope(
            code=self.code,
            message=self.message,
            request_id=request_id,
            remediation=self.remediation,
        )


class ConfigError(RetakeLabError):
    """Raised when application configuration is invalid."""

    code: ClassVar[str] = "C9-CONFIG-005"
    http_status: ClassVar[int] = 500
    default_remediation: ClassVar[str] = (
        "Correct the named setting in config/app.yaml, the C9_* environment, or the CLI flags."
    )


class NotConfigured(ConfigError):
    """Raised when a data source is selected without its required configuration."""

    default_remediation: ClassVar[str] = (
        "Use --source fixture, or configure the required local data source before selecting it."
    )


class DataIntegrityError(RetakeLabError):
    """Raised when input data fails integrity checks."""

    code: ClassVar[str] = "C9-DATA-001"
    http_status: ClassVar[int] = 503
    default_remediation: ClassVar[str] = (
        "Restore the dataset from a trusted copy and ingest it again; "
        "the service refuses to serve data that fails verification."
    )

    def __init__(
        self,
        message: str,
        *,
        row_index: int | None = None,
        field: str | None = None,
        remediation: str | None = None,
    ) -> None:
        super().__init__(message, remediation=remediation)
        self.row_index = row_index
        self.field = field


class InsufficientDataError(RetakeLabError):
    """Raised when there is not enough data to complete an operation."""

    code: ClassVar[str] = "C9-INSUFFICIENT-003"
    http_status: ClassVar[int] = 422
    default_remediation: ClassVar[str] = (
        "INSUFFICIENT DATA: no estimate is produced for this query. "
        "Use a query with more supporting rows."
    )


class NotFoundError(RetakeLabError):
    """Raised when a requested resource cannot be found."""

    code: ClassVar[str] = "C9-NOTFOUND-006"
    http_status: ClassVar[int] = 404
    default_remediation: ClassVar[str] = "Check the identifier and confirm the resource exists."


class ValidationError(RetakeLabError):
    """Raised when an input value fails validation."""

    code: ClassVar[str] = "C9-VALIDATION-007"
    http_status: ClassVar[int] = 422
    default_remediation: ClassVar[str] = "Correct the named field and send the request again."


ERROR_TYPES: Final[tuple[type[RetakeLabError], ...]] = (
    DataIntegrityError,
    InsufficientDataError,
    ConfigError,
    NotFoundError,
    ValidationError,
    RetakeLabError,
)
