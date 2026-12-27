"""Validated three-dimensional source vectors used by ability evidence (FR-37)."""

from dataclasses import dataclass
from math import isfinite

from src.core.errors import ValidationError


@dataclass(frozen=True)
class Vector3:
    x: float
    y: float
    z: float

    def __post_init__(self) -> None:
        for field_name in ("x", "y", "z"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValidationError(f"{field_name}: vector component must be numeric")
            if not isfinite(value):
                raise ValidationError(f"{field_name}: vector component must be finite")
