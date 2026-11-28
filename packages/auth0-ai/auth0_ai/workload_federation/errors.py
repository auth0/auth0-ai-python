"""
Errors raised by the workload federation module.
"""


class WorkloadFederationError(Exception):
    """
    Error raised by WorkloadFederation when an access token cannot be obtained.

    Attributes:
        code: One of CONFIG_MISSING, PROVIDER_FAILED, INVALID_CLIENT, ACCESS_DENIED, NETWORK, RATE_LIMITED or UNEXPECTED_RESPONSE.
        cause: The underlying error, when there is one.
    """

    CONFIG_MISSING = "CONFIG_MISSING"
    PROVIDER_FAILED = "PROVIDER_FAILED"
    INVALID_CLIENT = "INVALID_CLIENT"
    ACCESS_DENIED = "ACCESS_DENIED"
    NETWORK = "NETWORK"
    RATE_LIMITED = "RATE_LIMITED"
    UNEXPECTED_RESPONSE = "UNEXPECTED_RESPONSE"

    def __init__(self, code: str, message: str, cause: BaseException | None = None):
        super().__init__(message)
        self.code = code
        self.cause = cause
        if cause is not None:
            self.__cause__ = cause
