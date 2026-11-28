"""Shared stubs and builders for the workload federation tests."""
import asyncio
import json

from auth0_ai.workload_federation import (
    HttpClient,
    HttpResponse,
    WorkloadFederation,
)

PLATFORM_TOKEN = "platform.jwt.value"
DOMAIN = "test.auth0.com"
CLIENT_ID = "test_client_id"
AUDIENCE = "https://api.example.com"


def token_response(access_token="access-1", expires_in=3600, **extra):  # noqa: S107
    body = {"access_token": access_token, "token_type": "Bearer", "expires_in": expires_in, **extra}
    return HttpResponse(200, {}, json.dumps(body))


def error_response(status, body="", headers=None):
    return HttpResponse(status, headers or {}, body)


class StubHttpClient(HttpClient):
    """Answers each call with the next queued response, or raises it when it is an exception."""

    def __init__(self, *responses):
        self.responses = list(responses) or [token_response()]
        self.calls = []

    async def post_form(self, url, data, timeout):
        self.calls.append({"url": url, "data": dict(data), "timeout": timeout})
        await asyncio.sleep(0)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return response


class StubProvider:
    def __init__(self, token=PLATFORM_TOKEN):
        self.token = token
        self.audiences = []

    def __call__(self, audience):
        self.audiences.append(audience)
        return self.token


class StubAsyncProvider(StubProvider):
    async def __call__(self, audience):
        await asyncio.sleep(0)
        return super().__call__(audience)


def make(http=None, provider=None, **kwargs):
    http = http or StubHttpClient()
    provider = provider or StubProvider()
    kwargs.setdefault("domain", DOMAIN)
    kwargs.setdefault("client_id", CLIENT_ID)
    return WorkloadFederation(provider, http_client=http, **kwargs), http, provider


def async_raiser(cause):
    async def provider(audience):
        raise cause
    return provider
