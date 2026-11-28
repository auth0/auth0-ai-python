import pytest

from auth0_ai.workload_federation import client as client_module


@pytest.fixture(autouse=True)
def sleeps(monkeypatch):
    recorded = []

    async def stub_sleep(seconds):
        recorded.append(seconds)

    monkeypatch.setattr(client_module, "sleep", stub_sleep)
    return recorded


@pytest.fixture
def clean_env(monkeypatch):
    monkeypatch.delenv("AUTH0_DOMAIN", raising=False)
    monkeypatch.delenv("AUTH0_CLIENT_ID", raising=False)
