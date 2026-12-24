class RetakeLabError(Exception):
    """Base exception for RetakeLab errors."""


class ConfigError(RetakeLabError):
    """Raised when application configuration is invalid."""


class DataIntegrityError(RetakeLabError):
    """Raised when input data fails integrity checks."""


class InsufficientDataError(RetakeLabError):
    """Raised when there is not enough data to complete an operation."""


class NotFoundError(RetakeLabError):
    """Raised when a requested resource cannot be found."""


class ValidationError(RetakeLabError):
    """Raised when an input value fails validation."""
