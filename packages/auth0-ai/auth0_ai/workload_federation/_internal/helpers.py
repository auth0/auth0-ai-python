"""Small validation and normalization helpers."""

import math
from typing import Any


def is_finite_number(value: Any) -> bool:
    """True when the value is a finite int or float, and not a bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def normalize_domain(domain: str | None) -> str:
    """Strip whitespace, a leading http:// or https:// and trailing slashes from a domain."""
    value = (domain or "").strip()
    for prefix in ("https://", "http://"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
    return value.rstrip("/").lower()
