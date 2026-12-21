"""Tests for the Auth0-Client and User-Agent headers."""
import base64
import importlib.metadata
import json
import platform

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from auth0_ai._internal import telemetry
from auth0_ai.authorizers.async_authorization import AsyncAuthorizerBase
from auth0_ai.authorizers.token_vault_authorizer import (
    TokenVaultAuthorizerBase,
    TokenVaultAuthorizerParams,
)
from auth0_ai.workload_federation import AiohttpClient

CONFIG = {"domain": "test.auth0.com", "client_id": "client", "client_secret": "secret"}
ASYNC_PARAMS = {"scopes": ["openid"], "binding_message": "msg", "user_id": "user"}


def decode(header: str) -> dict:
    return json.loads(base64.b64decode(header))


def token_vault(config=None):
    params = TokenVaultAuthorizerParams(scopes=["read"], connection="google-oauth2", refresh_token="rt")
    return TokenVaultAuthorizerBase(params, {**CONFIG, **(config or {})})


def async_authorizer(config=None):
    return AsyncAuthorizerBase(ASYNC_PARAMS, {**CONFIG, **(config or {})})


def installed(package: str) -> str:
    return importlib.metadata.version(package)


class TestBuildClientInfo:
    def test_reports_this_package(self):
        assert telemetry.build_client_info() == {
            "name": "auth0-ai",
            "version": installed("auth0-ai"),
            "env": {"auth0-python": installed("auth0-python"), "python": platform.python_version()},
        }

    def test_unknown_when_a_package_is_not_installed(self, monkeypatch):
        def missing(package):
            raise importlib.metadata.PackageNotFoundError(package)

        monkeypatch.setattr(importlib.metadata, "version", missing)

        info = telemetry.build_client_info()

        assert info["version"] == "unknown"
        assert info["env"]["auth0-python"] == "unknown"

    def test_wrapper_is_the_client_and_this_package_goes_under_env(self):
        info = telemetry.build_client_info({"name": "auth0-ai-langchain", "version": "1.2.3", "env": {"langchain": "0.3"}})

        assert info["name"] == "auth0-ai-langchain"
        assert info["version"] == "1.2.3"
        assert info["env"] == {
            "langchain": "0.3",
            "auth0-ai": installed("auth0-ai"),
            "auth0-python": installed("auth0-python"),
            "python": platform.python_version(),
        }

    def test_wrapper_without_env(self):
        info = telemetry.build_client_info({"name": "app", "version": "1"})

        assert info["env"]["auth0-ai"] == installed("auth0-ai")

    def test_does_not_modify_the_wrapper(self):
        wrapper = {"name": "app", "version": "1", "env": {"x": "1"}}

        telemetry.build_client_info(wrapper)

        assert wrapper == {"name": "app", "version": "1", "env": {"x": "1"}}

    @pytest.mark.parametrize(
        "wrapper",
        [
            "app",
            {},
            {"name": "app"},
            {"version": "1"},
            {"name": "", "version": "1"},
            {"name": "  ", "version": "1"},
            {"name": "app", "version": 1},
            {"name": "app", "version": "1", "env": "x"},
            {"name": "app", "version": "1", "env": {"x": 1}},
            {"name": "app", "version": "1", "env": {1: "x"}},
        ],
    )
    def test_rejects_a_malformed_wrapper(self, wrapper):
        with pytest.raises(ValueError, match="client_info"):
            telemetry.build_client_info(wrapper)


class TestBuildHeaders:
    def test_header_carries_the_encoded_client_info(self):
        headers = telemetry.build_headers()

        assert decode(headers["Auth0-Client"]) == telemetry.build_client_info()
        assert headers["User-Agent"] == f"Python/{platform.python_version()}"


class TestAuthorizers:
    @pytest.mark.parametrize("make", [token_vault, async_authorizer])
    def test_sends_this_package_as_the_client(self, make):
        authorizer = make()

        assert decode(authorizer.get_token.client.base_headers["Auth0-Client"]) == telemetry.build_client_info()

    def test_back_channel_login_sends_it_too(self):
        authorizer = async_authorizer()

        header = authorizer.back_channel_login.client.base_headers["Auth0-Client"]

        assert decode(header) == telemetry.build_client_info()

    @pytest.mark.parametrize("make", [token_vault, async_authorizer])
    def test_wrapper_identity_reaches_the_client(self, make):
        wrapper = {"name": "auth0-ai-langchain", "version": "9.9.9", "env": {"langchain": "1"}}

        authorizer = make({"client_info": wrapper})

        info = decode(authorizer.get_token.client.base_headers["Auth0-Client"])
        assert info["name"] == "auth0-ai-langchain"
        assert info["env"]["auth0-ai"] == installed("auth0-ai")
        assert info["env"]["langchain"] == "1"

    @pytest.mark.parametrize("make", [token_vault, async_authorizer])
    def test_malformed_client_info_is_rejected(self, make):
        with pytest.raises(ValueError, match="client_info"):
            make({"client_info": {"name": "app"}})

    @pytest.mark.parametrize("make", [token_vault, async_authorizer])
    def test_no_header_when_telemetry_is_off(self, make):
        authorizer = make({"telemetry": False})

        assert "Auth0-Client" not in authorizer.get_token.client.base_headers

    @pytest.mark.parametrize("make", [token_vault, async_authorizer])
    def test_malformed_client_info_is_ignored_when_telemetry_is_off(self, make):
        authorizer = make({"telemetry": False, "client_info": {"name": "app"}})

        assert "Auth0-Client" not in authorizer.get_token.client.base_headers

    def test_back_channel_login_sends_the_wrapper_identity(self):
        authorizer = async_authorizer({"client_info": {"name": "app", "version": "1"}})

        info = decode(authorizer.back_channel_login.client.base_headers["Auth0-Client"])

        assert info["name"] == "app"
        assert info["env"]["auth0-ai"] == installed("auth0-ai")

    def test_back_channel_login_sends_no_header_when_telemetry_is_off(self):
        authorizer = async_authorizer({"telemetry": False})

        assert "Auth0-Client" not in authorizer.back_channel_login.client.base_headers

    @pytest.mark.parametrize("make", [token_vault, async_authorizer])
    def test_client_info_stays_out_of_the_hashed_config(self, make):
        authorizer = make({"client_info": {"name": "app", "version": "1"}})

        assert "client_info" not in authorizer.auth0

    def test_token_vault_instance_id_does_not_change_with_client_info(self):
        assert token_vault()._get_instance_id() == token_vault({"client_info": {"name": "app", "version": "2"}})._get_instance_id()

    def test_async_instance_id_does_not_change_with_client_info(self):
        params = {"scopes": ["openid"]}

        first = async_authorizer()._get_instance_id(params)
        second = async_authorizer({"client_info": {"name": "app", "version": "2"}})._get_instance_id(params)

        assert first == second


class TestWorkloadFederationHeaders:
    @pytest.mark.asyncio
    async def test_default_client_sends_the_headers(self):
        seen = {}

        async def handler(request):
            seen.update(request.headers)
            return web.json_response({})

        app = web.Application()
        app.router.add_post("/oauth/token", handler)
        async with TestServer(app) as server:
            await AiohttpClient().post_form(str(server.make_url("/oauth/token")), {"a": "1"}, 5)

        assert decode(seen["Auth0-Client"]) == telemetry.build_client_info()
        assert seen["User-Agent"] == f"Python/{platform.python_version()}"
