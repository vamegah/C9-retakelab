"""Suite-wide test configuration. Every test runs offline against local files."""

import logging
import os
from collections.abc import Iterator

import pytest
from hypothesis import settings

from src.service.logging_config import shutdown_logging

settings.register_profile(
    "retakelab", deadline=None, derandomize=True, max_examples=100, database=None
)
settings.load_profile("retakelab")


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Remove every ``C9_*`` variable and undo logging changes after each test."""
    for name in list(os.environ):
        if name.upper().startswith("C9_"):
            monkeypatch.delenv(name)
    root_level = logging.getLogger().level
    yield
    shutdown_logging()
    logging.getLogger().setLevel(root_level)
