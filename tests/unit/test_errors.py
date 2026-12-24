from src.core.errors import (
    ConfigError,
    DataIntegrityError,
    InsufficientDataError,
    NotFoundError,
    RetakeLabError,
    ValidationError,
)


def test_typed_errors_inherit_from_common_base():
    assert issubclass(RetakeLabError, Exception)
    assert issubclass(ConfigError, RetakeLabError)
    assert issubclass(DataIntegrityError, RetakeLabError)
    assert issubclass(InsufficientDataError, RetakeLabError)
    assert issubclass(NotFoundError, RetakeLabError)
    assert issubclass(ValidationError, RetakeLabError)


def test_typed_errors_preserve_error_messages():
    message = "validation failed"

    assert str(ConfigError(message)) == message
    assert str(DataIntegrityError(message)) == message
    assert str(InsufficientDataError(message)) == message
    assert str(NotFoundError(message)) == message
    assert str(ValidationError(message)) == message
