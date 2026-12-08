"""
Errors raised by the workload federation module.
"""

from typing import Final, Literal

ErrorCode = Literal[
    "CONFIG_MISSING",
    "PROVIDER_FAILED",
    "INVALID_CLIENT",
    "ACCESS_DENIED",
    "NETWORK",
    "RATE_LIMITED",
    "UNEXPECTED_RESPONSE",
]


class WorkloadFederationError(Exception):
    """
    Error raised by WorkloadFederation when an access token cannot be obtained.

    Attributes:
        code: One of CONFIG_MISSING, PROVIDER_FAILED, INVALID_CLIENT, ACCESS_DENIED, NETWORK, RATE_LIMITED or UNEXPECTED_RESPONSE.
        cause: The underlying error, when there is one.
    """

    CONFIG_MISSING: Final = "CONFIG_MISSING"
    PROVIDER_FAILED: Final = "PROVIDER_FAILED"
    INVALID_CLIENT: Final = "INVALID_CLIENT"
    ACCESS_DENIED: Final = "ACCESS_DENIED"
    NETWORK: Final = "NETWORK"
    RATE_LIMITED: Final = "RATE_LIMITED"
    UNEXPECTED_RESPONSE: Final = "UNEXPECTED_RESPONSE"

    def __init__(self, code: ErrorCode, message: str, cause: BaseException | None = None):
        super().__init__(message)
        self.code = code
        self.cause = cause
        if cause is not None:
            self.__cause__ = cause

    def __reduce__(self):
        return (type(self), (self.code, str(self), self.cause))
