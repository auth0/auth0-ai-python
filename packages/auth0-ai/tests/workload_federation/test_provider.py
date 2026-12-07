"""Tests for the subject token provider and platform token handling."""
import json
import traceback

import pytest

from auth0_ai.workload_federation import (
    HttpResponse,
    WorkloadFederationError,
)

from .helpers import (
    AUDIENCE,
    PLATFORM_TOKEN,
    StubHttpClient,
    StubProvider,
    async_raiser,
    error_response,
    make,
)


class TestProviderFailures:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("make_provider", [
        lambda cause: (lambda audience: (_ for _ in ()).throw(cause)),
        async_raiser,
    ])
    async def test_provider_error_is_wrapped(self, make_provider):
        cause = RuntimeError("the platform said no")
        wf, http, _ = make(provider=make_provider(cause))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "PROVIDER_FAILED"
        assert err.value.cause is cause
        assert err.value.__cause__ is cause
        assert http.calls == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("value", ["", "   ", None, 123, b"bytes"])
    async def test_provider_must_return_a_non_empty_string(self, value):
        wf, http, _ = make(provider=StubProvider(value))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "PROVIDER_FAILED"
        assert http.calls == []

    @pytest.mark.asyncio
    async def test_provider_failure_is_not_retried(self, sleeps):
        calls = []

        def provider(audience):
            calls.append(audience)
            raise RuntimeError("nope")

        wf, _, _ = make(provider=provider)

        with pytest.raises(WorkloadFederationError):
            await wf.get_access_token(AUDIENCE)

        assert len(calls) == 1
        assert sleeps == []


class TestPlatformTokenHandling:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("response", [
        error_response(401, f'{{"echo":"{PLATFORM_TOKEN}"}}'),
        error_response(403, f'{{"error":"access_denied","error_description":"{PLATFORM_TOKEN}"}}'),
        error_response(403, f'{{"error":"access_denied","error_description":"{PLATFORM_TOKEN} and {PLATFORM_TOKEN}"}}'),
        error_response(400, f'{{"error":"bad","error_description":"{PLATFORM_TOKEN}"}}'),
        error_response(400, f'{{"error":"bad","error_description":"{PLATFORM_TOKEN} and {PLATFORM_TOKEN}"}}'),
        error_response(503),
        error_response(429),
        ConnectionError(f"failed sending {PLATFORM_TOKEN}"),
        HttpResponse(200, {}, "not json"),
    ])
    async def test_platform_token_never_appears_in_errors(self, response):
        wf, _, _ = make(http=StubHttpClient(response), provider=StubProvider(PLATFORM_TOKEN))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert PLATFORM_TOKEN not in str(err.value)
        assert PLATFORM_TOKEN not in repr(err.value)
        assert PLATFORM_TOKEN not in repr(err.value.cause)
        assert PLATFORM_TOKEN not in repr(err.value.__cause__)
        assert PLATFORM_TOKEN not in "".join(traceback.format_exception(err.value))

    @pytest.mark.asyncio
    async def test_invalid_json_response_keeps_the_body_out_of_the_error(self):
        wf, _, _ = make(http=StubHttpClient(HttpResponse(200, {}, f"echo {PLATFORM_TOKEN}")))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "UNEXPECTED_RESPONSE"
        assert err.value.cause is None
        assert err.value.__cause__ is None
        assert err.value.__context__ is None

    @pytest.mark.asyncio
    async def test_platform_token_is_not_kept_in_the_store(self):
        wf, _, _ = make()

        await wf.get_access_token(AUDIENCE)

        assert PLATFORM_TOKEN not in json.dumps(await wf._token_store.get([], AUDIENCE))
