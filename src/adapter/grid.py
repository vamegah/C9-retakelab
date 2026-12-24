"""GRID source stub (v1 FR-1, ADR-0001).

No GRID endpoint, field name, or authentication flow has been verified against
official GRID documentation, so this adapter contains no network code and no
GRID field mapping. Every method raises ``NotConfigured``. A real
implementation must first record the verified contract in ADR-0001.
"""

from typing import NoReturn

from src.core.errors import NotConfigured
from src.core.records import BuyRecord, RoundRecord, SeriesRef


class GridAdapter:
    """Exposes exactly the three v1 data-contract methods."""

    def __init__(self, *, api_key: str | None = None) -> None:
        self._has_credentials = bool(api_key)

    def _not_configured(self) -> NoReturn:
        if not self._has_credentials:
            raise NotConfigured(
                "grid source: no GRID credentials are configured (C9_GRID_API_KEY is not set)"
            )
        raise NotConfigured(
            "grid source: the GRID API contract has not been verified against official "
            "documentation, so live access is disabled in this build (ADR-0001)"
        )

    def list_series(self, league: str, season: str) -> list[SeriesRef]:
        self._not_configured()

    def get_rounds(self, series_id: str) -> list[RoundRecord]:
        self._not_configured()

    def get_economy(self, series_id: str) -> list[BuyRecord]:
        self._not_configured()
