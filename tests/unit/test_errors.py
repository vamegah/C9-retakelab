import re

import pytest

from src.core.errors import (
    ERROR_TYPES,
    RESERVED_ERROR_CODES,
    ConfigError,
    DataIntegrityError,
    InsufficientDataError,
    NotConfigured,
    NotFoundError,
    RetakeLabError,
    ValidationError,
)

CODE_PATTERN = re.compile(r"^C9-[A-Z]+-[0-9]{3}$")


def test_typed_errors_inherit_from_common_base() -> None:
    assert issubclass(RetakeLabError, Exception)
    assert issubclass(ConfigError, RetakeLabError)
    assert issubclass(DataIntegrityError, RetakeLabError)
    assert issubclass(InsufficientDataError, RetakeLabError)
    assert issubclass(NotFoundError, RetakeLabError)
    assert issubclass(ValidationError, RetakeLabError)


def test_typed_errors_preserve_error_messages() -> None:
    message = "validation failed"

    assert str(ConfigError(message)) == message
    assert str(DataIntegrityError(message)) == message
    assert str(InsufficientDataError(message)) == message
    assert str(NotFoundError(message)) == message
    assert str(ValidationError(message)) == message


@pytest.mark.parametrize(
    ("error_type", "code", "http_status"),
    [
        (DataIntegrityError, "C9-DATA-001", 503),
        (InsufficientDataError, "C9-INSUFFICIENT-003", 422),
        (ConfigError, "C9-CONFIG-005", 500),
        (NotFoundError, "C9-NOTFOUND-006", 404),
        (ValidationError, "C9-VALIDATION-007", 422),
        (RetakeLabError, "C9-INTERNAL-008", 500),
    ],
)
def test_each_error_type_maps_to_a_stable_code_and_http_status(
    error_type: type[RetakeLabError], code: str, http_status: int
) -> None:
    assert error_type.code == code
    assert error_type.http_status == http_status
    assert error_type("boom").code == code


def test_error_codes_follow_the_c9_pattern_and_are_unique() -> None:
    codes = [error_type.code for error_type in ERROR_TYPES]

    assert all(CODE_PATTERN.match(code) for code in codes)
    assert len(set(codes)) == len(codes)
    assert {int(code.rsplit("-", 1)[1]) for code in codes} == {1, 3, 5, 6, 7, 8}


def test_reserved_codes_are_not_assigned_to_an_implemented_type() -> None:
    assert set(RESERVED_ERROR_CODES) == {"C9-MODEL-002", "C9-RATE-004"}
    assert not set(RESERVED_ERROR_CODES) & {error_type.code for error_type in ERROR_TYPES}


def test_http_statuses_are_standard_client_or_server_error_codes() -> None:
    assert {error_type.http_status for error_type in ERROR_TYPES} <= {404, 422, 500, 503}


def test_envelope_has_exactly_the_four_contract_fields() -> None:
    envelope = NotFoundError("dataset 'x' is not registered").envelope("req-123")

    assert envelope == {
        "code": "C9-NOTFOUND-006",
        "message": "dataset 'x' is not registered",
        "request_id": "req-123",
        "remediation": NotFoundError.default_remediation,
    }


def test_every_error_type_has_a_non_empty_default_remediation() -> None:
    for error_type in (*ERROR_TYPES, NotConfigured):
        assert error_type("boom").remediation.strip()


def test_explicit_remediation_overrides_the_default() -> None:
    error = ConfigError("port: out of range", remediation="Set C9_PORT to 1..65535.")

    assert error.remediation == "Set C9_PORT to 1..65535."
    assert error.envelope("r")["remediation"] == "Set C9_PORT to 1..65535."


def test_not_configured_is_a_config_error_with_the_config_code() -> None:
    error = NotConfigured("GRID source is not configured")

    assert isinstance(error, ConfigError)
    assert error.code == "C9-CONFIG-005"
    assert "fixture" in error.remediation


def test_data_integrity_error_carries_row_index_and_field() -> None:
    error = DataIntegrityError("rounds[4].site: bad value", row_index=4, field="site")

    assert (error.row_index, error.field) == (4, "site")
    assert DataIntegrityError("sha256 mismatch").row_index is None
    assert DataIntegrityError("sha256 mismatch").field is None
