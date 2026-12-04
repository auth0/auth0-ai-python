"""Retry signalling for the token request."""

import math
from collections.abc import Mapping

from ..errors import WorkloadFederationError


class RetryableError(Exception):
    """Wraps an error that may succeed on a second attempt, with the wait Auth0 asked for."""

    def __init__(self, error: WorkloadFederationError, retry_after: float | None = None):
        super().__init__(str(error))
        self.error = error
        self.retry_after = retry_after


def parse_retry_after(headers: Mapping[str, str]) -> float | None:
    """Read the Retry-After header as seconds, or None when it is missing or not a number."""
    value = next((v for k, v in headers.items() if k.lower() == "retry-after"), None)
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(seconds):
        return None
    return max(seconds, 0)
