"""Turns a token endpoint response into a token or a typed error."""

import json
import time
from typing import Any

from ..errors import WorkloadFederationError
from ..http import HttpResponse
from ..types import WorkloadFederationToken
from .constants import MAX_RETRY_AFTER_SECONDS
from .helpers import is_finite_number
from .retry import RetryableError, parse_retry_after


def handle_response(response: HttpResponse, platform_token: str, token_audience: str) -> WorkloadFederationToken:
    """
    Map a token endpoint response to a token, or raise the error it stands for.

    Args:
        response: The response from the token endpoint.
        platform_token: The platform token that was sent, which is kept out of error messages.
        token_audience: The audience the platform token must carry, named in the 401 error message.

    Returns:
        WorkloadFederationToken for a 200 response.

    Raises:
        WorkloadFederationError: With code INVALID_CLIENT, ACCESS_DENIED, RATE_LIMITED, NETWORK or UNEXPECTED_RESPONSE.
        RetryableError: For a 429 or a 5xx response, so the caller can retry once.
    """
    status = response.status
    if status == 200:
        return parse_token(response)

    if status == 401:
        raise WorkloadFederationError(
            WorkloadFederationError.INVALID_CLIENT,
            "Auth0 rejected the workload token (invalid_client). The reason is in your tenant logs. "
            "Look for log type \"feccft\" and read details.client_authentication_error. Check the "
            f"issuer, the client's rules, and the token audience, which must be {token_audience}.")

    if status == 403:
        error = parse_error(response.body)
        if error.get("error") == "access_denied":
            text = str(error.get("error_description") or "").replace(platform_token, "[redacted]")
            raise WorkloadFederationError(
                WorkloadFederationError.ACCESS_DENIED,
                f"Auth0 refused the token request (access_denied{': ' + text if text else ''}). "
                "Check that the client has a grant for the API and that the API identifier is registered.")

    if status == 429 or status >= 500:
        if status == 429:
            code, summary = WorkloadFederationError.RATE_LIMITED, "Auth0 rate limited the token request (429)"
        else:
            code, summary = WorkloadFederationError.NETWORK, f"Auth0 answered the token request with status {status}"
        retry_after = parse_retry_after(response.headers)
        if retry_after is not None and retry_after > MAX_RETRY_AFTER_SECONDS:
            raise WorkloadFederationError(
                WorkloadFederationError.RATE_LIMITED,
                f"{summary} and asked to wait {retry_after:g} seconds, "
                f"which is above the {MAX_RETRY_AFTER_SECONDS:g} second limit, so it was not retried.")
        raise RetryableError(WorkloadFederationError(code, f"{summary}."), retry_after)

    reason = describe_error(response.body).replace(platform_token, "[redacted]")
    raise WorkloadFederationError(
        WorkloadFederationError.UNEXPECTED_RESPONSE,
        f"Auth0 answered the token request with status {status}{reason}.")


def parse_token(response: HttpResponse) -> WorkloadFederationToken:
    """
    Read the access token out of a 200 response.

    Args:
        response: The 200 response from the token endpoint.

    Returns:
        WorkloadFederationToken with the absolute expiry worked out from expires_in.

    Raises:
        WorkloadFederationError: With code UNEXPECTED_RESPONSE when the body is not valid JSON or lacks a usable access_token or expires_in.
    """
    try:
        body = json.loads(response.body)
        valid_json = True
    except ValueError:
        valid_json = False

    if not valid_json:
        raise WorkloadFederationError(
            WorkloadFederationError.UNEXPECTED_RESPONSE,
            "The token response is not valid JSON.")

    access_token = body.get("access_token") if isinstance(body, dict) else None
    expires_in = body.get("expires_in") if isinstance(body, dict) else None
    if not isinstance(access_token, str) or not access_token or not is_finite_number(expires_in) or expires_in <= 0:
        raise WorkloadFederationError(
            WorkloadFederationError.UNEXPECTED_RESPONSE,
            "The token response has no access_token or a valid expires_in.")

    token_type = body.get("token_type")
    return WorkloadFederationToken(
        access_token=access_token,
        token_type=token_type if isinstance(token_type, str) and token_type else "Bearer",
        expires_at=int(time.time() + expires_in),
    )


def parse_error(body: str) -> dict[str, Any]:
    """Read an OAuth error body as a dict, or an empty dict when it is not a JSON object."""
    try:
        parsed: Any = json.loads(body)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def describe_error(body: str) -> str:
    """Format the error and error_description of a body as " (error: description)", or an empty string."""
    parsed = parse_error(body)
    parts = [str(parsed[k]) for k in ("error", "error_description") if parsed.get(k)]
    return f" ({': '.join(parts)})" if parts else ""
