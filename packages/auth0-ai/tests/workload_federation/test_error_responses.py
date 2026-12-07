"""Tests for how token endpoint error responses map to errors."""
import json

import pytest

from auth0_ai.workload_federation import (
    HttpResponse,
    WorkloadFederationError,
)

from .helpers import (
    AUDIENCE,
    DOMAIN,
    StubHttpClient,
    error_response,
    make,
    token_response,
)


class TestErrorResponses:
    @pytest.mark.asyncio
    async def test_401_is_invalid_client_and_never_retried(self, sleeps):
        wf, http, _ = make(http=StubHttpClient(error_response(401, '{"error":"invalid_client"}')))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "INVALID_CLIENT"
        assert "feccft" in str(err.value)
        assert "details.client_authentication_error" in str(err.value)
        assert f"https://{DOMAIN}/" in str(err.value)
        assert len(http.calls) == 1
        assert sleeps == []

    @pytest.mark.asyncio
    async def test_403_access_denied_is_access_denied_and_never_retried(self, sleeps):
        body = json.dumps({"error": "access_denied", "error_description": "Client is not authorized"})
        wf, http, _ = make(http=StubHttpClient(error_response(403, body)))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "ACCESS_DENIED"
        assert str(err.value) == (
            "Auth0 refused the token request (access_denied: Client is not authorized). "
            "Check that the client has a grant for the API and that the API identifier is registered.")
        assert len(http.calls) == 1
        assert sleeps == []

    @pytest.mark.asyncio
    async def test_403_access_denied_without_a_description(self):
        wf, _, _ = make(http=StubHttpClient(error_response(403, '{"error":"access_denied"}')))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "ACCESS_DENIED"
        assert "(access_denied)." in str(err.value)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("body", ["", "<html>forbidden</html>", '{"error":"insufficient_scope"}', "[1]"])
    async def test_403_that_is_not_access_denied_is_unexpected(self, body):
        wf, http, _ = make(http=StubHttpClient(error_response(403, body)))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "UNEXPECTED_RESPONSE"
        assert "403" in str(err.value)
        assert len(http.calls) == 1

    @pytest.mark.asyncio
    async def test_other_client_errors_are_unexpected_and_carry_the_server_reason(self):
        body = json.dumps({"error": "invalid_request", "error_description": "Missing parameter"})
        wf, http, _ = make(http=StubHttpClient(error_response(400, body)))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "UNEXPECTED_RESPONSE"
        assert "400" in str(err.value)
        assert "invalid_request" in str(err.value)
        assert "Missing parameter" in str(err.value)
        assert len(http.calls) == 1

    @pytest.mark.asyncio
    @pytest.mark.parametrize("body", ["", "not json", "[1, 2]", "null"])
    async def test_other_client_errors_without_a_readable_body(self, body):
        wf, _, _ = make(http=StubHttpClient(error_response(400, body)))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "UNEXPECTED_RESPONSE"
        assert "400" in str(err.value)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("status", [201, 202, 204])
    async def test_success_status_other_than_200_is_unexpected(self, status):
        wf, _, _ = make(http=StubHttpClient(HttpResponse(status, {}, token_response().body)))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "UNEXPECTED_RESPONSE"
        assert str(status) in str(err.value)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("body", [
        "not json",
        "[]",
        "{}",
        json.dumps({"expires_in": 3600}),
        json.dumps({"access_token": "a"}),
        json.dumps({"access_token": "", "expires_in": 3600}),
        json.dumps({"access_token": 5, "expires_in": 3600}),
        json.dumps({"access_token": "a", "expires_in": "3600"}),
        json.dumps({"access_token": "a", "expires_in": True}),
        json.dumps({"access_token": "a", "expires_in": 0}),
        json.dumps({"access_token": "a", "expires_in": -5}),
        '{"access_token": "a", "expires_in": NaN}',
        '{"access_token": "a", "expires_in": Infinity}',
    ])
    async def test_malformed_success_response(self, body):
        wf, http, _ = make(http=StubHttpClient(HttpResponse(200, {}, body)))

        with pytest.raises(WorkloadFederationError) as err:
            await wf.get_access_token(AUDIENCE)

        assert err.value.code == "UNEXPECTED_RESPONSE"
        assert len(http.calls) == 1
