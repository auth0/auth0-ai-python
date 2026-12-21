from abc import ABC

from auth0_ai.authorizers.async_authorization import AsyncAuthorizerBase, AsyncAuthorizerParams
from auth0_ai.authorizers.types import Auth0ClientParams
from auth0_ai.interrupts.async_authorization_interrupts import (
    AuthorizationPendingInterrupt,
    AuthorizationPollingInterrupt,
)
from langchain_core.tools import BaseTool

from auth0_ai_langchain._internal import telemetry
from auth0_ai_langchain.utils.interrupt import to_graph_interrupt
from auth0_ai_langchain.utils.tool_wrapper import tool_wrapper


class AsyncAuthorizer(AsyncAuthorizerBase, ABC):
    def __init__(self, params: AsyncAuthorizerParams, auth0: Auth0ClientParams = None):
        super().__init__(params, telemetry.with_identity(auth0))

    def _handle_authorization_interrupts(self, err: AuthorizationPendingInterrupt | AuthorizationPollingInterrupt) -> None:
        raise to_graph_interrupt(err)

    def authorizer(self):
        def wrap_tool(tool: BaseTool) -> BaseTool:
            return tool_wrapper(tool, self.protect)

        return wrap_tool
