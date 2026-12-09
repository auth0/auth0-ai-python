"""Small validation and normalization helpers."""

import math
from typing import Any


def is_finite_number(value: Any) -> bool:
    """True when the value is a finite int or float, and not a bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def normalize_domain(domain: str | None) -> str:
    """Strip whitespace, a leading https:// and trailing slashes from a domain, and lowercase it."""
    value = (domain or "").strip()
    if value.lower().startswith("https://"):
        value = value[len("https://"):]
    return value.rstrip("/").lower()
