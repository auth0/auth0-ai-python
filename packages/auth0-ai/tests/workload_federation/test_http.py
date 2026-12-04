"""Tests for the built-in aiohttp client."""
import asyncio
import json

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from auth0_ai.workload_federation import (
    AiohttpClient,
)


class TestAiohttpClient:
    @pytest.mark.asyncio
    async def test_posts_a_form_and_returns_the_response(self):
        seen = {}

        async def handler(request):
            seen["content_type"] = request.content_type
            seen["form"] = dict(await request.post())
            return web.json_response({"access_token": "a"}, status=201, headers={"Retry-After": "2"})

        app = web.Application()
        app.router.add_post("/oauth/token", handler)
        async with TestServer(app) as server:
            response = await AiohttpClient().post_form(str(server.make_url("/oauth/token")), {"a": "1", "b": "two"}, 5)

        assert seen == {"content_type": "application/x-www-form-urlencoded", "form": {"a": "1", "b": "two"}}
        assert response.status == 201
        assert json.loads(response.body) == {"access_token": "a"}
        assert response.headers["Retry-After"] == "2"

    @pytest.mark.asyncio
    async def test_redirect_is_returned_and_not_followed(self):
        reached = []

        async def target(request):
            reached.append(dict(await request.post()))
            return web.json_response({"access_token": "a"})

        target_app = web.Application()
        target_app.router.add_post("/oauth/token", target)
        async with TestServer(target_app) as target_server:
            location = str(target_server.make_url("/oauth/token"))

            async def redirect(request):
                raise web.HTTPTemporaryRedirect(location)

            app = web.Application()
            app.router.add_post("/oauth/token", redirect)
            async with TestServer(app) as server:
                response = await AiohttpClient().post_form(
                    str(server.make_url("/oauth/token")), {"client_assertion": "secret"}, 5)

        assert response.status == 307
        assert reached == []

    @pytest.mark.asyncio
    async def test_proxy_environment_variables_are_honored(self, monkeypatch):
        seen = []

        async def proxy(request):
            seen.append(str(request.url))
            return web.json_response({"access_token": "a"})

        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", proxy)
        async with TestServer(app) as server:
            monkeypatch.setenv("HTTP_PROXY", str(server.make_url("/")))
            monkeypatch.delenv("NO_PROXY", raising=False)
            monkeypatch.delenv("no_proxy", raising=False)

            response = await AiohttpClient().post_form("http://tenant.invalid/oauth/token", {}, 5)

        assert response.status == 200
        assert len(seen) == 1

    @pytest.mark.asyncio
    async def test_slow_server_times_out(self):
        async def handler(request):
            await asyncio.sleep(1)
            return web.Response(text="late")

        app = web.Application()
        app.router.add_post("/oauth/token", handler)
        async with TestServer(app) as server:
            with pytest.raises(asyncio.TimeoutError):
                await AiohttpClient().post_form(str(server.make_url("/oauth/token")), {}, 0.05)
