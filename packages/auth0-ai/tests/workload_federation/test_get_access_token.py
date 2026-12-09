"""Tests for get_access_token, its cache and concurrent calls."""
import asyncio
import gc
import json
import time

import pytest

from auth0_ai.workload_federation import (
    HttpResponse,
    WorkloadFederationError,
)

from .helpers import (
    AUDIENCE,
    CLIENT_ID,
    DOMAIN,
    PLATFORM_TOKEN,
    StubAsyncProvider,
    StubHttpClient,
    error_response,
    make,
    token_response,
)


class TestGetAccessToken:
    @pytest.mark.asyncio
    async def test_timeout_defaults_to_five_seconds(self):
        wf, http, _ = make()

        await wf.get_access_token(AUDIENCE)

        assert http.calls[0]["timeout"] == 5

    @pytest.mark.asyncio
    async def test_exchanges_platform_token(self):
        wf, http, provider = make(timeout=7)
        before = time.time()

        token = await wf.get_access_token(AUDIENCE)

        assert token["access_token"] == "access-1"
        assert token["token_type"] == "Bearer"
        assert int(before) + 3600 <= token["expires_at"] <= time.time() + 3600
        assert provider.audiences == [f"https://{DOMAIN}/"]
        assert len(http.calls) == 1
        assert http.calls[0]["url"] == f"https://{DOMAIN}/oauth/token"
        assert http.calls[0]["timeout"] == 7
        assert http.calls[0]["data"] == {
            "grant_type": "client_credentials",
            "client_id": CLIENT_ID,
            "audience": AUDIENCE,
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": PLATFORM_TOKEN,
        }

    @pytest.mark.asyncio
    async def test_async_provider(self):
        wf, http, _ = make(provider=StubAsyncProvider())

        await wf.get_access_token(AUDIENCE)

        assert http.calls[0]["data"]["client_assertion"] == PLATFORM_TOKEN

    @pytest.mark.asyncio
    @pytest.mark.parametrize("token_type", [None, "", 5, ["Bearer"]])
    async def test_unusable_token_type_falls_back_to_bearer(self, token_type):
        wf, _, _ = make(http=StubHttpClient(token_response(token_type=token_type)))

        assert (await wf.get_access_token(AUDIENCE))["token_type"] == "Bearer"

    @pytest.mark.asyncio
    async def test_token_type_defaults_to_bearer(self):
        body = json.dumps({"access_token": "a", "expires_in": 3600})
        wf, _, _ = make(http=StubHttpClient(HttpResponse(200, {}, body)))

        assert (await wf.get_access_token(AUDIENCE))["token_type"] == "Bearer"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("audience", ["", "   ", None])
    async def test_blank_audience_is_rejected_before_any_work(self, audience):
        wf, http, provider = make()

        with pytest.raises(ValueError):
            await wf.get_access_token(audience)

        assert provider.audiences == []
        assert http.calls == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("audience", [123, ["https://api.example.com"], b"https://api.example.com"])
    async def test_non_string_audience_is_a_value_error(self, audience):
        wf, http, provider = make()

        with pytest.raises(ValueError):
            await wf.get_access_token(audience)

        assert provider.audiences == []
        assert http.calls == []

    @pytest.mark.asyncio
    async def test_audience_is_trimmed_and_shares_the_cache(self):
        wf, http, _ = make()

        await wf.get_access_token(f"  {AUDIENCE}  ")
        await wf.get_access_token(AUDIENCE)

        assert http.calls[0]["data"]["audience"] == AUDIENCE
        assert len(http.calls) == 1

    @pytest.mark.asyncio
    async def test_returned_token_is_a_copy(self):
        wf, _, _ = make()

        first = await wf.get_access_token(AUDIENCE)
        first["access_token"] = "changed"

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "access-1"

    @pytest.mark.asyncio
    async def test_cached_token_is_returned_as_a_copy(self):
        wf, _, _ = make()
        await wf.get_access_token(AUDIENCE)

        cached = await wf.get_access_token(AUDIENCE)
        cached["access_token"] = "changed"

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "access-1"


class TestCache:
    @pytest.mark.asyncio
    async def test_second_call_is_served_from_cache(self):
        wf, http, provider = make()

        first = await wf.get_access_token(AUDIENCE)
        second = await wf.get_access_token(AUDIENCE)

        assert first == second
        assert len(http.calls) == 1
        assert len(provider.audiences) == 1

    @pytest.mark.asyncio
    async def test_each_audience_has_its_own_entry(self):
        wf, http, _ = make(http=StubHttpClient(token_response("a"), token_response("b")))

        a = await wf.get_access_token("https://a.example.com")
        b = await wf.get_access_token("https://b.example.com")

        assert (a["access_token"], b["access_token"]) == ("a", "b")
        assert [c["data"]["audience"] for c in http.calls] == ["https://a.example.com", "https://b.example.com"]

    @pytest.mark.asyncio
    async def test_token_inside_the_expiry_buffer_is_replaced(self):
        http = StubHttpClient(token_response("old", expires_in=30), token_response("new"))
        wf, _, _ = make(http=http)

        await wf.get_access_token(AUDIENCE)
        second = await wf.get_access_token(AUDIENCE)

        assert second["access_token"] == "new"
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_token_is_reused_until_the_expiry_buffer_and_then_replaced(self, monkeypatch):
        now = [1_000_000.0]
        monkeypatch.setattr(time, "time", lambda: now[0])
        http = StubHttpClient(token_response("old", expires_in=3600), token_response("new"))
        wf, _, _ = make(http=http, expiry_buffer=60)

        await wf.get_access_token(AUDIENCE)
        now[0] += 3539
        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "old"
        assert len(http.calls) == 1

        now[0] += 2
        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "new"
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_expiry_buffer_is_configurable(self):
        http = StubHttpClient(token_response("old", expires_in=30), token_response("new"))
        wf, _, _ = make(http=http, expiry_buffer=0)

        await wf.get_access_token(AUDIENCE)
        second = await wf.get_access_token(AUDIENCE)

        assert second["access_token"] == "old"
        assert len(http.calls) == 1

    @pytest.mark.asyncio
    async def test_force_refresh_skips_the_cached_token(self):
        http = StubHttpClient(token_response("old"), token_response("new"))
        wf, _, provider = make(http=http)
        await wf.get_access_token(AUDIENCE)

        refreshed = await wf.get_access_token(AUDIENCE, force_refresh=True)

        assert refreshed["access_token"] == "new"
        assert len(http.calls) == 2
        assert len(provider.audiences) == 2

    @pytest.mark.asyncio
    async def test_force_refresh_replaces_the_cached_token(self):
        http = StubHttpClient(token_response("old"), token_response("new"))
        wf, _, _ = make(http=http)
        await wf.get_access_token(AUDIENCE)
        await wf.get_access_token(AUDIENCE, force_refresh=True)

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "new"
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_force_refresh_on_a_cold_cache_exchanges_once(self):
        wf, http, _ = make()

        assert (await wf.get_access_token(AUDIENCE, force_refresh=True))["access_token"] == "access-1"
        assert len(http.calls) == 1

    @pytest.mark.asyncio
    async def test_force_refresh_only_affects_its_own_audience(self):
        http = StubHttpClient(token_response("a"), token_response("b"), token_response("a2"))
        wf, _, _ = make(http=http)
        await wf.get_access_token("https://a.example.com")
        await wf.get_access_token("https://b.example.com")

        await wf.get_access_token("https://a.example.com", force_refresh=True)

        assert (await wf.get_access_token("https://b.example.com"))["access_token"] == "b"
        assert len(http.calls) == 3

    @pytest.mark.asyncio
    async def test_failure_is_not_cached(self):
        http = StubHttpClient(error_response(401), token_response("ok"))
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError):
            await wf.get_access_token(AUDIENCE)

        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "ok"


class TestConcurrency:
    @pytest.mark.asyncio
    async def test_concurrent_callers_share_one_exchange(self):
        wf, http, provider = make()

        tokens = await asyncio.gather(*(wf.get_access_token(AUDIENCE) for _ in range(5)))

        assert len(http.calls) == 1
        assert len(provider.audiences) == 1
        assert all(t == tokens[0] for t in tokens)

    @pytest.mark.asyncio
    async def test_force_refresh_joins_an_exchange_already_in_flight(self):
        wf, http, _ = make()

        await asyncio.gather(wf.get_access_token(AUDIENCE), wf.get_access_token(AUDIENCE, force_refresh=True))

        assert len(http.calls) == 1

    @pytest.mark.asyncio
    async def test_normal_call_during_a_forced_refresh_gets_the_new_token(self):
        release = asyncio.Event()
        platform_tokens = iter([PLATFORM_TOKEN, "second.platform.token"])

        async def provider(audience):
            token = next(platform_tokens)
            if token != PLATFORM_TOKEN:
                await release.wait()
            return token

        http = StubHttpClient(token_response("old"), token_response("new"))
        wf, _, _ = make(http=http, provider=provider)
        await wf.get_access_token(AUDIENCE)

        refresh = asyncio.ensure_future(wf.get_access_token(AUDIENCE, force_refresh=True))
        await asyncio.sleep(0)
        normal = asyncio.ensure_future(wf.get_access_token(AUDIENCE))
        await asyncio.sleep(0)
        release.set()

        assert (await normal)["access_token"] == "new"
        assert (await refresh)["access_token"] == "new"
        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_normal_call_during_a_failing_forced_refresh_gets_the_error(self):
        release = asyncio.Event()
        calls = []

        async def provider(audience):
            calls.append(audience)
            if len(calls) > 1:
                await release.wait()
                raise RuntimeError("expired credentials")
            return PLATFORM_TOKEN

        wf, _, _ = make(http=StubHttpClient(token_response("old")), provider=provider)
        await wf.get_access_token(AUDIENCE)

        refresh = asyncio.ensure_future(wf.get_access_token(AUDIENCE, force_refresh=True))
        await asyncio.sleep(0)
        normal = asyncio.ensure_future(wf.get_access_token(AUDIENCE))
        await asyncio.sleep(0)
        release.set()

        for caller in (refresh, normal):
            with pytest.raises(WorkloadFederationError) as err:
                await caller
            assert err.value.code == "PROVIDER_FAILED"
        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "old"

    @pytest.mark.asyncio
    async def test_a_call_from_another_event_loop_fails_fast(self):
        release = asyncio.Event()

        async def provider(audience):
            await release.wait()
            return PLATFORM_TOKEN

        wf, _, _ = make(provider=provider)
        first = asyncio.ensure_future(wf.get_access_token(AUDIENCE))
        await asyncio.sleep(0)

        with pytest.raises(RuntimeError, match="one event loop"):
            await asyncio.to_thread(asyncio.run, asyncio.wait_for(wf.get_access_token(AUDIENCE), 2))

        release.set()
        assert (await first)["access_token"] == "access-1"

    @pytest.mark.asyncio
    async def test_concurrent_callers_for_different_audiences_do_not_share(self):
        wf, http, _ = make()

        await asyncio.gather(wf.get_access_token("https://a.example.com"), wf.get_access_token("https://b.example.com"))

        assert len(http.calls) == 2

    @pytest.mark.asyncio
    async def test_separate_instances_do_not_share_an_exchange(self):
        first, _, _ = make(http=StubHttpClient(token_response("first")))
        second, _, _ = make(http=StubHttpClient(token_response("second")))

        results = await asyncio.gather(first.get_access_token(AUDIENCE), second.get_access_token(AUDIENCE))

        assert [r["access_token"] for r in results] == ["first", "second"]

    @pytest.mark.asyncio
    async def test_concurrent_callers_all_see_the_failure(self):
        wf, http, _ = make(http=StubHttpClient(error_response(401)))

        results = await asyncio.gather(*(wf.get_access_token(AUDIENCE) for _ in range(3)), return_exceptions=True)

        assert len(http.calls) == 1
        assert [r.code for r in results] == ["INVALID_CLIENT"] * 3

    @pytest.mark.asyncio
    async def test_cancelling_one_caller_does_not_cancel_the_others(self):
        wf, http, _ = make()
        first = asyncio.ensure_future(wf.get_access_token(AUDIENCE))
        second = asyncio.ensure_future(wf.get_access_token(AUDIENCE))
        await asyncio.sleep(0)

        first.cancel()

        assert (await second)["access_token"] == "access-1"
        assert len(http.calls) == 1

    @pytest.mark.asyncio
    async def test_failure_after_the_caller_was_cancelled_is_not_left_unreported(self):
        reported = []
        asyncio.get_running_loop().set_exception_handler(lambda loop, context: reported.append(context))
        release = asyncio.Event()

        async def provider(audience):
            await release.wait()
            raise RuntimeError("late failure")

        wf, _, _ = make(provider=provider)
        caller = asyncio.ensure_future(wf.get_access_token(AUDIENCE))
        await asyncio.sleep(0)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller

        release.set()
        for _ in range(3):
            await asyncio.sleep(0)
        gc.collect()

        assert wf._in_flight == {}
        assert reported == []

    @pytest.mark.asyncio
    async def test_failed_exchange_does_not_block_the_next_call(self):
        http = StubHttpClient(error_response(401), token_response("ok"))
        wf, _, _ = make(http=http)

        with pytest.raises(WorkloadFederationError):
            await wf.get_access_token(AUDIENCE)
        await asyncio.sleep(0)

        assert wf._in_flight == {}
        assert (await wf.get_access_token(AUDIENCE))["access_token"] == "ok"
