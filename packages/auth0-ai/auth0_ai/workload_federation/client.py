"""
WorkloadFederation, which gets Auth0 access tokens for a workload from its platform issued JWT.
"""

import asyncio
import inspect
import os
import re
import time

from auth0_ai.stores import InMemoryStore, SubStore

from ._internal.constants import (
    CLIENT_ASSERTION_TYPE_JWT_BEARER,
    DEFAULT_EXPIRY_BUFFER,
    DEFAULT_TIMEOUT,
    RETRY_BACKOFF_SECONDS,
)
from ._internal.helpers import is_finite_number, normalize_domain
from ._internal.responses import handle_response
from ._internal.retry import RetryableError
from .errors import WorkloadFederationError
from .http import AiohttpClient, HttpClient
from .types import SubjectTokenProvider, WorkloadFederationToken

# Replaced in tests so retries do not wait.
sleep = asyncio.sleep


class WorkloadFederation:
    """
    Gets Auth0 access tokens by presenting a platform issued JWT as a client assertion, with no client secret.
    """

    def __init__(
        self,
        subject_token_provider: SubjectTokenProvider,
        domain: str | None = None,
        client_id: str | None = None,
        expiry_buffer: float = DEFAULT_EXPIRY_BUFFER,
        timeout: float = DEFAULT_TIMEOUT,
        http_client: HttpClient | None = None,
    ):
        """
        Args:
            subject_token_provider: Returns the platform JWT (sync or async). It receives the token audience the JWT must carry.
            domain: Optional. The Auth0 tenant or custom domain (defaults to the AUTH0_DOMAIN environment variable).
            client_id: Optional. The ID of the Workload Federation client (defaults to the AUTH0_CLIENT_ID environment variable).
            expiry_buffer: Optional. Seconds before expiry at which a cached token is no longer reused (default: 60).
            timeout: Optional. Total timeout in seconds of each token request (default: 5).
            http_client: Optional. The HTTP client used for the token request (default: aiohttp based).

        Raises:
            WorkloadFederationError: With code CONFIG_MISSING when the provider, domain or client_id is missing.
            ValueError: If domain is not a plain host name, expiry_buffer is not a number of zero or more, or timeout is not a number above zero.
        """
        if not is_finite_number(expiry_buffer) or expiry_buffer < 0:
            raise ValueError("expiry_buffer must be a number of seconds, zero or more.")
        if not is_finite_number(timeout) or timeout <= 0:
            raise ValueError("timeout must be a number of seconds, above zero.")

        if not callable(subject_token_provider):
            raise WorkloadFederationError(
                WorkloadFederationError.CONFIG_MISSING,
                "subject_token_provider is required and must be a function.")

        domain = normalize_domain(domain or os.getenv("AUTH0_DOMAIN"))
        client_id = (client_id or os.getenv("AUTH0_CLIENT_ID") or "").strip()
        if not domain:
            raise WorkloadFederationError(
                WorkloadFederationError.CONFIG_MISSING,
                "The Auth0 domain is missing. Pass domain or set AUTH0_DOMAIN.")
        if re.search(r"[\s/\\?#@]", domain):
            raise ValueError(f"domain must be a host name such as example.us.auth0.com, or an https:// URL of one, without a path. Got {domain!r}.")
        if not client_id:
            raise WorkloadFederationError(
                WorkloadFederationError.CONFIG_MISSING,
                "The Auth0 client ID is missing. Pass client_id or set AUTH0_CLIENT_ID.")

        self._subject_token_provider = subject_token_provider
        self._client_id = client_id
        self._timeout = timeout
        self._http_client = http_client or AiohttpClient()
        self._token_audience = f"https://{domain}/"
        self._token_url = f"https://{domain}/oauth/token"

        sub_store = SubStore(InMemoryStore()).create_sub_store("AUTH0_AI_WORKLOAD_FEDERATION")
        self._token_store = SubStore[WorkloadFederationToken](sub_store, {
            "base_namespace": [domain, client_id],
            "get_ttl": lambda token: max(0, token["expires_at"] - expiry_buffer - time.time()) * 1000
        })
        self._in_flight: dict[str, asyncio.Task] = {}

    async def get_access_token(self, audience: str, force_refresh: bool = False) -> WorkloadFederationToken:
        """
        Gets an access token for the given API audience, reusing a cached one while it is still valid.

        Args:
            audience: The identifier of the API the access token is for.
            force_refresh: Optional. Skips the cached token and exchanges again (default: False).

        Returns:
            WorkloadFederationToken with the access token, its type and its absolute expiry.

        Raises:
            ValueError: If audience is not a non-blank string.
            WorkloadFederationError: With code PROVIDER_FAILED, INVALID_CLIENT, ACCESS_DENIED, NETWORK, RATE_LIMITED or UNEXPECTED_RESPONSE.
        """
        if not isinstance(audience, str) or not audience.strip():
            raise ValueError("audience is required and must be a non-blank string.")
        audience = audience.strip()

        # A call that arrives during a refresh waits for it instead of reading the stale cached token.
        task = self._in_flight.get(audience)
        if task is None and not force_refresh:
            cached = await self._token_store.get([], audience)
            if cached:
                return dict(cached)
            task = self._in_flight.get(audience)

        if task is None:
            task = asyncio.ensure_future(self._exchange_and_cache(audience))
            self._in_flight[audience] = task
            task.add_done_callback(lambda done: self._finish(audience, done))

        # Waiting on a task of another loop never wakes up, so fail fast instead.
        if task.get_loop() is not asyncio.get_running_loop():
            raise RuntimeError("A WorkloadFederation instance can only be used from one event loop at a time.")

        # Unlike shield, wait does not log when a cancelled caller's exchange fails later.
        await asyncio.wait({task})
        return dict(task.result())

    def _finish(self, audience: str, task: asyncio.Task) -> None:
        self._in_flight.pop(audience, None)
        if not task.cancelled():
            task.exception()

    async def _exchange_and_cache(self, audience: str) -> WorkloadFederationToken:
        token = await self._exchange(audience)
        await self._token_store.put([], audience, token)
        return token

    async def _exchange(self, audience: str) -> WorkloadFederationToken:
        last_error: RetryableError | None = None
        for attempt in range(2):
            if attempt:
                await sleep(last_error.retry_after if last_error.retry_after is not None else RETRY_BACKOFF_SECONDS)
            try:
                return await self._request_token(audience)
            except RetryableError as err:
                last_error = err
        raise last_error.error

    async def _request_token(self, audience: str) -> WorkloadFederationToken:
        platform_token = await self._get_platform_token()
        form = {
            "grant_type": "client_credentials",
            "client_id": self._client_id,
            "audience": audience,
            "client_assertion_type": CLIENT_ASSERTION_TYPE_JWT_BEARER,
            "client_assertion": platform_token,
        }

        try:
            response = await self._http_client.post_form(self._token_url, form, self._timeout)
        except Exception as err:
            # Only the built-in client is known not to echo the request form into its exceptions.
            cause = err if type(self._http_client) is AiohttpClient else None
            raise RetryableError(WorkloadFederationError(
                WorkloadFederationError.NETWORK,
                f"The token request to {self._token_url} failed: {type(err).__name__}.", cause))

        return handle_response(response, platform_token, self._token_audience)

    async def _get_platform_token(self) -> str:
        try:
            result = self._subject_token_provider(self._token_audience)
            if inspect.isawaitable(result):
                result = await result
        except Exception as err:
            raise WorkloadFederationError(
                WorkloadFederationError.PROVIDER_FAILED,
                f"subject_token_provider failed: {type(err).__name__}.", err)

        if not isinstance(result, str) or not result.strip():
            raise WorkloadFederationError(
                WorkloadFederationError.PROVIDER_FAILED,
                "subject_token_provider must return a non-empty string.")
        return result
