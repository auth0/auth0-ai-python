"""
Workload federation for auth0-ai.

Gets Auth0 access tokens for a workload by presenting the JWT its platform issues, with no client secret.
"""

from .client import WorkloadFederation
from .errors import WorkloadFederationError
from .http import AiohttpClient, HttpClient, HttpResponse
from .types import SubjectTokenProvider, WorkloadFederationToken

__all__ = [
    "AiohttpClient",
    "HttpClient",
    "HttpResponse",
    "SubjectTokenProvider",
    "WorkloadFederation",
    "WorkloadFederationError",
    "WorkloadFederationToken",
]
