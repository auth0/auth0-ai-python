"""Tests for WorkloadFederation construction and configuration."""

import pytest

from auth0_ai.workload_federation import (
    WorkloadFederation,
    WorkloadFederationError,
)

from .helpers import (
    AUDIENCE,
    CLIENT_ID,
    DOMAIN,
    StubHttpClient,
    StubProvider,
    make,
)


class TestConfiguration:
    def test_missing_domain(self, clean_env):
        with pytest.raises(WorkloadFederationError) as err:
            WorkloadFederation(StubProvider(), client_id=CLIENT_ID)
        assert err.value.code == "CONFIG_MISSING"
        assert "AUTH0_DOMAIN" in str(err.value)

    def test_missing_client_id(self, clean_env):
        with pytest.raises(WorkloadFederationError) as err:
            WorkloadFederation(StubProvider(), domain=DOMAIN)
        assert err.value.code == "CONFIG_MISSING"
        assert "AUTH0_CLIENT_ID" in str(err.value)

    def test_blank_values_count_as_missing(self, clean_env):
        with pytest.raises(WorkloadFederationError) as err:
            WorkloadFederation(StubProvider(), domain="  ", client_id=CLIENT_ID)
        assert err.value.code == "CONFIG_MISSING"
        with pytest.raises(WorkloadFederationError) as err:
            WorkloadFederation(StubProvider(), domain=DOMAIN, client_id="  ")
        assert err.value.code == "CONFIG_MISSING"

    @pytest.mark.parametrize("provider", [None, "not-a-function"])
    def test_provider_must_be_callable(self, provider):
        with pytest.raises(WorkloadFederationError) as err:
            WorkloadFederation(provider, domain=DOMAIN, client_id=CLIENT_ID)
        assert err.value.code == "CONFIG_MISSING"

    @pytest.mark.asyncio
    async def test_reads_environment(self, monkeypatch):
        monkeypatch.setenv("AUTH0_DOMAIN", "env.auth0.com")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "env_client")
        http, provider = StubHttpClient(), StubProvider()

        await WorkloadFederation(provider, http_client=http).get_access_token(AUDIENCE)

        assert http.calls[0]["url"] == "https://env.auth0.com/oauth/token"
        assert http.calls[0]["data"]["client_id"] == "env_client"

    @pytest.mark.asyncio
    async def test_arguments_win_over_environment(self, monkeypatch):
        monkeypatch.setenv("AUTH0_DOMAIN", "env.auth0.com")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "env_client")
        wf, http, _ = make()

        await wf.get_access_token(AUDIENCE)

        assert http.calls[0]["url"] == f"https://{DOMAIN}/oauth/token"
        assert http.calls[0]["data"]["client_id"] == CLIENT_ID

    @pytest.mark.asyncio
    @pytest.mark.parametrize("domain", [
        DOMAIN, f"https://{DOMAIN}", f"https://{DOMAIN}/", f" {DOMAIN}/ ", f"HTTPS://{DOMAIN}", DOMAIN.upper(),
    ])
    async def test_domain_is_normalized(self, domain):
        wf, http, provider = make(domain=domain)

        await wf.get_access_token(AUDIENCE)

        assert http.calls[0]["url"] == f"https://{DOMAIN}/oauth/token"
        assert provider.audiences == [f"https://{DOMAIN}/"]

    @pytest.mark.parametrize("domain", [
        f"{DOMAIN}/oauth/token", f"http://{DOMAIN}", f"HTTP://{DOMAIN}/", "my tenant.com", f"user@{DOMAIN}", f"{DOMAIN}?x=1", f"{DOMAIN}#top", f"{DOMAIN}\\path",
    ])
    def test_domain_must_be_a_plain_host_name(self, domain):
        with pytest.raises(ValueError, match="domain"):
            make(domain=domain)

    @pytest.mark.parametrize("secret", [{"client_secret": "secret"}, {"client_assertion_signing_key": "key"}])
    def test_does_not_accept_secrets(self, secret):
        with pytest.raises(TypeError):
            WorkloadFederation(StubProvider(), domain=DOMAIN, client_id=CLIENT_ID, **secret)

    @pytest.mark.parametrize("expiry_buffer", [-1, "60", None, True, float("nan"), float("inf")])
    def test_expiry_buffer_must_be_zero_or_more(self, expiry_buffer):
        with pytest.raises(ValueError, match="expiry_buffer"):
            make(expiry_buffer=expiry_buffer)

    @pytest.mark.parametrize("timeout", [0, -1, "10", None, True, float("nan"), float("inf")])
    def test_timeout_must_be_above_zero(self, timeout):
        with pytest.raises(ValueError, match="timeout"):
            make(timeout=timeout)

    @pytest.mark.asyncio
    async def test_zero_expiry_buffer_is_allowed(self):
        wf, http, _ = make(expiry_buffer=0)

        await wf.get_access_token(AUDIENCE)
        await wf.get_access_token(AUDIENCE)

        assert len(http.calls) == 1
