"""
HTTP client abstraction used by WorkloadFederation to call the token endpoint.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass

import aiohttp

from auth0_ai._internal import telemetry


@dataclass
class HttpResponse:
    """
    Response returned by an HttpClient.

    Attributes:
        status: The HTTP status code.
        headers: The response headers.
        body: The response body as text.
    """

    status: int
    headers: Mapping[str, str]
    body: str


class HttpClient(ABC):
    """
    The HTTP client WorkloadFederation uses to call the token endpoint.

    Any exception raised by post_form is treated as a network failure.
    A custom client should not follow redirects, because a 307 or 308 would send the platform token to another address.
    A custom client must set its own Auth0-Client and User-Agent headers. Only the default client sends them.
    """

    @abstractmethod
    async def post_form(self, url: str, data: Mapping[str, str], timeout: float) -> HttpResponse:
        """
        Send a form encoded POST request.

        Args:
            url: The URL to post to.
            data: The form fields.
            timeout: The total timeout in seconds.

        Returns:
            HttpResponse with the status, headers and body text of the response.
        """


class AiohttpClient(HttpClient):
    """
    The default HttpClient, built on aiohttp. It sends the Auth0-Client and User-Agent headers.
    """

    async def post_form(self, url: str, data: Mapping[str, str], timeout: float) -> HttpResponse:
        """
        Send a form encoded POST request.

        Args:
            url: The URL to post to.
            data: The form fields.
            timeout: The total timeout in seconds.

        Returns:
            HttpResponse with the status, headers and body text of the response.
        """
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=timeout), trust_env=True, headers=telemetry.build_headers()
        ) as session:
            async with session.post(url, data=dict(data), allow_redirects=False) as response:
                return HttpResponse(
                    status=response.status,
                    headers=dict(response.headers),
                    body=await response.text(),
                )
