from __future__ import annotations

from abc import ABC

from auth0_ai.authorizers.token_vault_authorizer import (
    TokenVaultAuthorizerBase,
    TokenVaultAuthorizerParams,
)
from auth0_ai.authorizers.types import Auth0ClientParams
from llama_index.core.tools import FunctionTool

from auth0_ai_llamaindex._internal import telemetry
from auth0_ai_llamaindex.utils.tool_wrapper import tool_wrapper


class TokenVaultAuthorizer(TokenVaultAuthorizerBase, ABC):
    def __init__(
        self,
        params: TokenVaultAuthorizerParams,
        auth0: Auth0ClientParams = None,
    ):
        super().__init__(params, telemetry.with_identity(auth0))

    def authorizer(self):
        def wrap_tool(tool: FunctionTool) -> FunctionTool:
            return tool_wrapper(tool, self.protect)

        return wrap_tool
