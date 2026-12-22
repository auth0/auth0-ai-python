"""Tests for the client_info this package sends to Auth0."""
import base64
import importlib.metadata
import json

import pytest
from auth0_ai.authorizers.token_vault_authorizer import TokenVaultAuthorizerParams

from auth0_ai_llamaindex import auth0_ai as auth0_ai_module
from auth0_ai_llamaindex._internal import telemetry
from auth0_ai_llamaindex.async_authorization.async_authorizer import AsyncAuthorizer
from auth0_ai_llamaindex.auth0_ai import Auth0AI
from auth0_ai_llamaindex.token_vault.token_vault_authorizer import TokenVaultAuthorizer

CONFIG = {"domain": "test.auth0.com", "client_id": "client", "client_secret": "secret"}


def decode(header: str) -> dict:
    return json.loads(base64.b64decode(header))


def token_vault(auth0: dict | None = None) -> TokenVaultAuthorizer:
    params = TokenVaultAuthorizerParams(scopes=["read"], connection="google-oauth2", refresh_token="rt")
    return TokenVaultAuthorizer(params, auth0)


def sent_by(authorizer) -> dict:
    return decode(authorizer.get_token.client.base_headers["Auth0-Client"])


class TestBuildClientInfo:
    def test_reports_this_package_and_the_framework(self):
        assert telemetry.build_client_info() == {
            "name": "auth0-ai-llamaindex",
            "version": importlib.metadata.version("auth0-ai-llamaindex"),
            "env": {"llama-index": importlib.metadata.version("llama-index-core")},
        }

    def test_unknown_when_a_package_is_not_installed(self, monkeypatch):
        def missing(package):
            raise importlib.metadata.PackageNotFoundError(package)

        monkeypatch.setattr(importlib.metadata, "version", missing)

        assert telemetry.build_client_info() == {"name": "auth0-ai-llamaindex", "version": "unknown", "env": {"llama-index": "unknown"}}

    def test_supplied_client_info_stays_the_client_and_this_package_goes_under_env(self):
        info = telemetry.build_client_info({"name": "app", "version": "1", "env": {"x": "2"}})

        assert info["name"] == "app"
        assert info["env"] == {
            "x": "2",
            "auth0-ai-llamaindex": importlib.metadata.version("auth0-ai-llamaindex"),
            "llama-index": importlib.metadata.version("llama-index-core"),
        }

    def test_malformed_client_info_is_passed_on_unchanged(self):
        assert telemetry.build_client_info("app") == "app"
        assert telemetry.build_client_info({"name": "app", "version": "1", "env": "x"}) == {
            "name": "app",
            "version": "1",
            "env": "x",
        }


class TestTokenVaultAuthorizer:
    def test_reports_this_package_as_the_client(self):
        info = sent_by(token_vault(CONFIG))

        assert info["name"] == "auth0-ai-llamaindex"
        assert info["env"]["llama-index"] == importlib.metadata.version("llama-index-core")
        assert info["env"]["auth0-ai"] == importlib.metadata.version("auth0-ai")

    def test_works_without_options(self, monkeypatch):
        monkeypatch.setenv("AUTH0_DOMAIN", "test.auth0.com")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "client")

        assert sent_by(token_vault())["name"] == "auth0-ai-llamaindex"

    def test_does_not_modify_the_options_it_was_given(self):
        options = dict(CONFIG)

        token_vault(options)

        assert options == CONFIG

    def test_supplied_client_info_is_reported_as_the_client(self):
        info = sent_by(token_vault({**CONFIG, "client_info": {"name": "app", "version": "1"}}))

        assert info["name"] == "app"
        assert info["env"]["auth0-ai-llamaindex"] == importlib.metadata.version("auth0-ai-llamaindex")
        assert info["env"]["auth0-ai"] == importlib.metadata.version("auth0-ai")

    def test_malformed_client_info_is_rejected(self):
        with pytest.raises(ValueError, match="client_info"):
            token_vault({**CONFIG, "client_info": {"name": "app"}})

    def test_no_header_when_telemetry_is_off(self):
        authorizer = token_vault({**CONFIG, "telemetry": False})

        assert "Auth0-Client" not in authorizer.get_token.client.base_headers

    def test_malformed_client_info_is_ignored_when_telemetry_is_off(self):
        authorizer = token_vault({**CONFIG, "telemetry": False, "client_info": {"name": "app"}})

        assert "Auth0-Client" not in authorizer.get_token.client.base_headers


class TestAuth0AI:
    def test_with_token_vault_reports_this_package(self, monkeypatch):
        captured = []

        class Spy(TokenVaultAuthorizer):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                captured.append(self)

        monkeypatch.setattr(auth0_ai_module, "TokenVaultAuthorizer", Spy)

        Auth0AI(CONFIG).with_token_vault(scopes=["read"], connection="google-oauth2", refresh_token="rt")

        assert sent_by(captured[0])["name"] == "auth0-ai-llamaindex"


class TestAsyncAuthorizer:
    PARAMS = {"scopes": ["openid"], "binding_message": "msg", "user_id": "user"}

    def test_reports_this_package_on_both_clients(self):
        authorizer = AsyncAuthorizer(self.PARAMS, CONFIG)

        for client in (authorizer.get_token, authorizer.back_channel_login):
            info = decode(client.client.base_headers["Auth0-Client"])
            assert info["name"] == "auth0-ai-llamaindex"
            assert info["env"]["llama-index"] == importlib.metadata.version("llama-index-core")

    def test_supplied_client_info_is_reported_as_the_client(self):
        authorizer = AsyncAuthorizer(self.PARAMS, {**CONFIG, "client_info": {"name": "app", "version": "1"}})

        info = decode(authorizer.back_channel_login.client.base_headers["Auth0-Client"])

        assert info["name"] == "app"
        assert info["env"]["auth0-ai-llamaindex"] == importlib.metadata.version("auth0-ai-llamaindex")

    def test_no_header_when_telemetry_is_off(self):
        authorizer = AsyncAuthorizer(self.PARAMS, {**CONFIG, "telemetry": False, "client_info": {"name": "app"}})

        assert "Auth0-Client" not in authorizer.back_channel_login.client.base_headers

    def test_with_async_authorization_reports_this_package(self, monkeypatch):
        captured = []

        class Spy(AsyncAuthorizer):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                captured.append(self)

        monkeypatch.setattr(auth0_ai_module, "AsyncAuthorizer", Spy)

        Auth0AI(CONFIG).with_async_authorization(**self.PARAMS)

        info = decode(captured[0].back_channel_login.client.base_headers["Auth0-Client"])
        assert info["name"] == "auth0-ai-llamaindex"
