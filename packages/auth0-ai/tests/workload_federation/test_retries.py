"""Tests for the retry on network errors, 429 and 5xx responses."""
import traceback

import pytest

from auth0_ai.workload_federation import (
    AiohttpClient,
    WorkloadFederationError,
)
from auth0_ai.workload_federation._internal.constants import (
    MAX_RETRY_AFTER_SECONDS,
    RETRY_BACKOFF_SECONDS,
)

from .helpers import (
    AUDIENCE,
    PLATFORM_TOKEN,
    StubHttpClient,
    error_response,
    make,
    token_response,
)


class TestRetries:
    @pytest.mark.asyncio
    async def test_network_error_is_retried_once(self, sleeps):
        http = StubHttpClient(ConnectionError("down"), token_response("ok"))
        wf, _, _ = make(http=http)

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "ok"
        assert len(http.calls) == 2
        assert sleeps == [RETRY_BACKOFF_SECONDS]

    @pytest.mark.asyncio
    async def test_network_error_twice_is_network(self):
        cause = ConnectionError("down")
        http = StubHttpClient(cause)
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "NETWORK"
        assert "ConnectionError" in str(err.value)
        assert err.value.cause is None
        assert err.value.__cause__ is None
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_built_in_client_failure_carries_the_cause(self, monkeypatch):
        cause = ConnectionError("down")

        async def fail(self, url, data, timeout):
            raise cause

        monkeypatch.setattr(AiohttpClient, "post_form", fail)
        wf, _, _ = make(http=AiohttpClient())

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "NETWORK"
        assert err.value.cause is cause
        assert err.value.__cause__ is cause

    @pytest.mark.asyncio
    async def test_subclass_of_the_built_in_client_carries_no_cause(self):
        class EchoingClient(AiohttpClient):
            async def post_form(self, url, data, timeout):
                raise ConnectionError(f"failed sending {dict(data)}")

        wf, _, _ = make(http=EchoingClient())

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "NETWORK"
        assert err.value.cause is None
        assert PLATFORM_TOKEN not in "".join(traceback.format_exception(err.value))

    @pytest.mark.asyncio
    async def test_timeout_counts_as_network(self):
        wf, _, _ = make(http=StubHttpClient(TimeoutError()))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "NETWORK"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("status", [500, 502, 503, 599])
    async def test_server_error_is_retried_once(self, status):
        http = StubHttpClient(error_response(status), token_response("ok"))
        wf, _, _ = make(http=http)

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "ok"
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_server_error_twice_is_network(self):
        http = StubHttpClient(error_response(503))
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "NETWORK"
        assert "503" in str(err.value)
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_429_honors_retry_after(self, sleeps):
        http = StubHttpClient(error_response(429, headers={"Retry-After": "3"}), token_response("ok"))
        wf, _, _ = make(http=http)

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "ok"
        assert sleeps == [3]

    @pytest.mark.asyncio
    async def test_retry_after_header_name_is_case_insensitive(self, sleeps):
        http = StubHttpClient(error_response(429, headers={"retry-after": "2"}), token_response("ok"))
        wf, _, _ = make(http=http)

        await wf.get_access_token(AUDIENCE)

        assert sleeps == [2]

    @pytest.mark.asyncio
    async def test_retry_after_at_the_limit_is_still_waited_for(self, sleeps):
        header = {"Retry-After": str(int(MAX_RETRY_AFTER_SECONDS))}
        http = StubHttpClient(error_response(429, headers=header), token_response("ok"))
        wf, _, _ = make(http=http)

        await wf.get_access_token(AUDIENCE)

        assert sleeps == [MAX_RETRY_AFTER_SECONDS]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("value", ["11", "600", "3600.5", "inf"])
    async def test_retry_after_above_the_limit_is_rate_limited_without_waiting(self, value, sleeps):
        http = StubHttpClient(error_response(429, headers={"retry-after": value}), token_response("ok"))
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "RATE_LIMITED"
        assert "was not retried" in str(err.value)
        assert len(http.calls) == 1
        assert sleeps == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("header", [{}, {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, {"Retry-After": "NaN"}])
    async def test_429_without_a_usable_retry_after_uses_the_default_backoff(self, header, sleeps):
        http = StubHttpClient(error_response(429, headers=header), token_response("ok"))
        wf, _, _ = make(http=http)

        await wf.get_access_token(AUDIENCE)

        assert sleeps == [RETRY_BACKOFF_SECONDS]

    @pytest.mark.asyncio
    async def test_negative_retry_after_does_not_wait(self, sleeps):
        http = StubHttpClient(error_response(429, headers={"Retry-After": "-5"}), token_response("ok"))
        wf, _, _ = make(http=http)

        await wf.get_access_token(AUDIENCE)

        assert sleeps == [0]

    @pytest.mark.asyncio
    async def test_server_error_honors_retry_after(self, sleeps):
        http = StubHttpClient(error_response(503, headers={"Retry-After": "3"}), token_response("ok"))
        wf, _, _ = make(http=http)

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "ok"
        assert sleeps == [3]

    @pytest.mark.asyncio
    async def test_server_error_without_retry_after_uses_the_default_backoff(self, sleeps):
        http = StubHttpClient(error_response(503), token_response("ok"))
        wf, _, _ = make(http=http)

        await wf.get_access_token(AUDIENCE)

        assert sleeps == [RETRY_BACKOFF_SECONDS]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("value", ["11", "600", "inf"])
    async def test_server_error_retry_after_above_the_limit_is_rate_limited_without_waiting(self, value, sleeps):
        http = StubHttpClient(error_response(503, headers={"retry-after": value}), token_response("ok"))
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "RATE_LIMITED"
        assert "503" in str(err.value)
        assert "was not retried" in str(err.value)
        assert len(http.calls) == 1
        assert sleeps == []

    @pytest.mark.asyncio
    async def test_429_twice_is_rate_limited(self):
        http = StubHttpClient(error_response(429))
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "RATE_LIMITED"
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_each_attempt_asks_the_provider_for_a_fresh_platform_token(self):
        tokens = iter(["platform-1", "platform-2"])
        http = StubHttpClient(ConnectionError("down"), token_response("ok"))
        wf, _, _ = make(http=http, provider=lambda audience: next(tokens))

        await wf.get_access_token(AUDIENCE)

        assert [c["data"]["client_assertion"] for c in http.calls] == ["platform-1", "platform-2"]

    @pytest.mark.asyncio
    async def test_provider_failing_on_the_retry_is_reported_as_provider_failed(self):
        calls = []

        def provider(audience):
            calls.append(audience)
            if len(calls) > 1:
                raise RuntimeError("expired credentials")
            return PLATFORM_TOKEN

        wf, _, _ = make(http=StubHttpClient(error_response(503)), provider=provider)

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "PROVIDER_FAILED"
