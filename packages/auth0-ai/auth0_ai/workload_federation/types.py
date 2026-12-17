"""
Type definitions for the workload federation module.
"""

from collections.abc import Awaitable, Callable
from typing import TypedDict


class WorkloadFederationToken(TypedDict):
    """
    Access token returned by WorkloadFederation.

    Attributes:
        access_token: The Auth0 access token.
        token_type: The token type, usually "Bearer".
        expires_at: Absolute expiry as Unix time in seconds.
    """

    access_token: str
    token_type: str
    expires_at: int


SubjectTokenProvider = Callable[[str], str | Awaitable[str]]
