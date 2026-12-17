"""Tests for the client_info this package sends to Auth0."""
import base64
import importlib.metadata
import json

import pytest
from auth0_ai.authorizers.token_vault_authorizer import TokenVaultAuthorizerParams

from auth0_ai_ms_agent._internal import telemetry
from auth0_ai_ms_agent.auth0_ai import Auth0AI
from auth0_ai_ms_agent.token_vault.token_vault_authorizer import TokenVaultAuthorizer

CONFIG = {"domain": "test.auth0.com", "client_id": "client", "client_secret": "secret"}


def decode(header: str) -> dict:
    return json.loads(base64.b64decode(header))


def sent_by(auth0: dict) -> dict:
    params = TokenVaultAuthorizerParams(scopes=["read"], connection="google-oauth2", refresh_token="rt")
    authorizer = TokenVaultAuthorizer(params, auth0)
    return decode(authorizer.get_token.client.base_headers["Auth0-Client"])


class TestBuildClientInfo:
    def test_reports_this_package_and_the_framework(self):
        assert telemetry.build_client_info() == {
            "name": "auth0-ai-ms-agent",
            "version": importlib.metadata.version("auth0-ai-ms-agent"),
            "env": {"agent-framework": importlib.metadata.version("agent-framework-core")},
        }

    def test_unknown_when_a_package_is_not_installed(self, monkeypatch):
        def missing(package):
            raise importlib.metadata.PackageNotFoundError(package)

        monkeypatch.setattr(importlib.metadata, "version", missing)

        assert telemetry.build_client_info() == {"name": "auth0-ai-ms-agent", "version": "unknown", "env": {"agent-framework": "unknown"}}

    def test_supplied_client_info_stays_the_client_and_this_package_goes_under_env(self):
        info = telemetry.build_client_info({"name": "app", "version": "1", "env": {"x": "2"}})

        assert info["name"] == "app"
        assert info["env"] == {
            "x": "2",
            "auth0-ai-ms-agent": importlib.metadata.version("auth0-ai-ms-agent"),
            "agent-framework": importlib.metadata.version("agent-framework-core"),
        }

    def test_malformed_client_info_is_passed_on_unchanged(self):
        assert telemetry.build_client_info("app") == "app"
        assert telemetry.build_client_info({"name": "app", "version": "1", "env": "x"}) == {
            "name": "app",
            "version": "1",
            "env": "x",
        }


class TestAuth0AI:
    def test_adds_client_info_and_keeps_the_other_options(self):
        auth0 = Auth0AI({**CONFIG, "timeout": 3.0}).auth0

        assert auth0["domain"] == "test.auth0.com"
        assert auth0["timeout"] == 3.0
        assert auth0["client_info"] == telemetry.build_client_info()

    def test_works_without_options(self):
        assert Auth0AI().auth0 == {"client_info": telemetry.build_client_info()}

    def test_does_not_modify_the_options_it_was_given(self):
        options = dict(CONFIG)

        Auth0AI(options)

        assert options == CONFIG

    def test_header_reaches_the_client_with_this_package_as_the_client(self):
        info = sent_by(Auth0AI(CONFIG).auth0)

        assert info["name"] == "auth0-ai-ms-agent"
        assert info["env"]["agent-framework"] == importlib.metadata.version("agent-framework-core")
        assert info["env"]["auth0-ai"] == importlib.metadata.version("auth0-ai")

    def test_supplied_client_info_is_reported_as_the_client(self):
        info = sent_by(Auth0AI({**CONFIG, "client_info": {"name": "app", "version": "1"}}).auth0)

        assert info["name"] == "app"
        assert info["env"]["auth0-ai-ms-agent"] == importlib.metadata.version("auth0-ai-ms-agent")
        assert info["env"]["auth0-ai"] == importlib.metadata.version("auth0-ai")

    def test_malformed_client_info_is_rejected(self):
        auth0 = Auth0AI({**CONFIG, "client_info": {"name": "app"}}).auth0

        with pytest.raises(ValueError, match="client_info"):
            sent_by(auth0)

    def test_no_header_when_telemetry_is_off(self):
        params = TokenVaultAuthorizerParams(scopes=["read"], connection="google-oauth2", refresh_token="rt")

        authorizer = TokenVaultAuthorizer(params, Auth0AI({**CONFIG, "telemetry": False}).auth0)

        assert "Auth0-Client" not in authorizer.get_token.client.base_headers
