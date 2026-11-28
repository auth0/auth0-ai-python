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
    async def test_slow_server_times_out(self):
        async def handler(request):
            await asyncio.sleep(1)
            return web.Response(text="late")

        app = web.Application()
        app.router.add_post("/oauth/token", handler)
        async with TestServer(app) as server:
            with pytest.raises(asyncio.TimeoutError):
                await AiohttpClient().post_form(str(server.make_url("/oauth/token")), {}, 0.05)
