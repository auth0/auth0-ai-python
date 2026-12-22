# Workload Federation

`WorkloadFederation` gets Auth0 access tokens for a workload, such as a GitHub Actions job or a Kubernetes pod, by presenting the JWT its platform already issues. There is no client secret and no private key to manage.

- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Getting the platform token](#getting-the-platform-token)
- [Caching](#caching)
- [Errors and retries](#errors-and-retries)
- [Using it in an agent tool](#using-it-in-an-agent-tool)
- [Testing your code](#testing-your-code)
- [One-time tenant setup](#one-time-tenant-setup)
- [Troubleshooting](#troubleshooting)

## Quick start

Complete the [tenant setup](#one-time-tenant-setup) once, then create a `WorkloadFederation` with a function that returns the platform token.

```python
from auth0_ai.workload_federation import WorkloadFederation


async def get_platform_token(audience: str) -> str:
    # Return the JWT your platform issues for the given audience.
    ...


federation = WorkloadFederation(get_platform_token)  # reads AUTH0_DOMAIN and AUTH0_CLIENT_ID

token = await federation.get_access_token("https://api.example.com")
# token["access_token"], token["token_type"], token["expires_at"] (Unix seconds)
```

## Configuration

| Parameter                | Description                                                                                                                                                                                        |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `subject_token_provider` | Required. A sync or async function that returns the platform JWT. It receives the audience the JWT must carry.                                                                                     |
| `domain`                 | The Auth0 tenant or custom domain. Defaults to the `AUTH0_DOMAIN` environment variable.                                                                                                            |
| `client_id`              | The ID of the Workload Federation client. Defaults to the `AUTH0_CLIENT_ID` environment variable.                                                                                                  |
| `expiry_buffer`          | Seconds before expiry at which a cached token is no longer reused. Defaults to `60`.                                                                                                               |
| `timeout`                | Total timeout in seconds of each token request. Defaults to `5`.                                                                                                                                   |
| `http_client`            | The HTTP client used for the token request. Defaults to an `aiohttp` based client that honors the `HTTPS_PROXY` and `NO_PROXY` environment variables. See [Testing your code](#testing-your-code). |

A missing provider, domain or client ID raises `WorkloadFederationError` with the code `CONFIG_MISSING`. A `domain` that is not a plain host name, an `expiry_buffer` below zero or a `timeout` of zero or less raises `ValueError`.

## Getting the platform token

`subject_token_provider` receives the audience the token must be issued for and returns the JWT your platform provides. The audience is `https://<your tenant or custom domain>/`, including the trailing slash.

For GitHub Actions, the job needs `permissions: id-token: write`.

```python
import os

import aiohttp


async def get_platform_token(audience: str) -> str:
    url = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]
    headers = {"Authorization": f"bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
        async with session.get(url, params={"audience": audience}, headers=headers) as response:
            return (await response.json())["value"]
```

On Kubernetes, read the projected service account token file. The audience is set in the pod spec and must be exactly `https://<your tenant or custom domain>/`, because this function ignores the audience it receives.

```python
def get_platform_token(audience: str) -> str:
    with open("/var/run/secrets/tokens/auth0-token") as token_file:
        return token_file.read().strip()
```

The function is called for every exchange, so where the platform allows it, return a newly issued token each time and keep its lifetime short. The Kubernetes file above returns the same token until the platform rotates it. Auth0 accepts platform tokens of up to 4096 characters and a lifetime of up to one hour.

A provider that raises, or returns something other than a non-empty string, fails with the code `PROVIDER_FAILED`. A sync function runs on the event loop, so use an async function when getting the token is slow. The `timeout` parameter applies only to the token request, so give the provider its own timeout. A provider that never returns keeps every call for that audience waiting, including calls with `force_refresh=True`.

## Caching

Tokens are cached in memory per tenant, client and audience, and are reused until `expiry_buffer` seconds before they expire. A token that lives `expiry_buffer` seconds or less is therefore exchanged again on every call.

Concurrent calls for the same audience share one request. Pass `force_refresh=True` to `get_access_token` to skip the cached token, for example after the client's rules changed. A refresh that arrives while another request for the same audience is running joins that request instead of starting its own. So does a normal call, which then gets the new token, or the error if the refresh fails. Auth0 can return the same `access_token` string when it is asked again within the same second.

Use each instance from one event loop. If your code runs `asyncio.run` in several threads, give each thread its own instance.

## Errors and retries

Every failure raises `WorkloadFederationError`. Read its `code` to decide what to do, and its `cause` for the underlying exception when there is one.

| Code                  | Meaning                                                                                                                              |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `CONFIG_MISSING`      | The provider, domain or client ID was not supplied.                                                                                  |
| `PROVIDER_FAILED`     | `subject_token_provider` raised or returned an unusable value.                                                                       |
| `INVALID_CLIENT`      | Auth0 rejected the platform token (HTTP 401). The reason is in the tenant logs. See [Troubleshooting](#troubleshooting).             |
| `ACCESS_DENIED`       | The client has no grant for the API, or the API is not registered (HTTP 403). The message carries the reason from Auth0.             |
| `NETWORK`             | The request failed, timed out, or Auth0 answered with a 5xx status.                                                                  |
| `RATE_LIMITED`        | Auth0 answered with a 429 status, or asked to wait longer than the SDK does.                                                         |
| `UNEXPECTED_RESPONSE` | Any other status, including a redirect, which is not followed. Also a 200 response without a usable `access_token` and `expires_in`. |

A network failure, a 429 and a 5xx are retried once. For a 429 or a 5xx the wait is the `Retry-After` value from Auth0, otherwise half a second. If Auth0 asks to wait more than 10 seconds, the error is raised right away as `RATE_LIMITED`, for a 5xx as well as a 429. A `Retry-After` given as an HTTP date is ignored and the half-second wait is used. A 401 and a 403 are never retried.

The platform token is never included in an error message. With a custom `http_client`, the underlying exception is also left out of `cause`, because it may contain the request form.

## Using it in an agent tool

```python
from langchain_core.tools import tool

federation = WorkloadFederation(get_platform_token)


@tool
async def list_deployments() -> str:
    """Lists the deployments from the internal API."""
    token = await federation.get_access_token("https://api.example.com")
    async with aiohttp.ClientSession() as session:
        headers = {"Authorization": f"Bearer {token['access_token']}"}
        async with session.get("https://api.example.com/deployments", headers=headers) as response:
            return await response.text()
```

## Testing your code

Pass an `http_client` to avoid calling Auth0. A real tenant always rejects a made-up platform token, so use this only for tests that do not call Auth0. Anything that subclasses `HttpClient` and implements an async `post_form(url, data, timeout)` returning an `HttpResponse` works. The default client sends the `Auth0-Client` and `User-Agent` headers. A custom client sends them only if it sets them itself, so it is also how you turn them off.

```python
from auth0_ai.workload_federation import HttpClient, HttpResponse, WorkloadFederation


class StubHttpClient(HttpClient):
    async def post_form(self, url, data, timeout):
        return HttpResponse(200, {}, '{"access_token": "test-token", "token_type": "Bearer", "expires_in": 3600}')


federation = WorkloadFederation(
    lambda audience: "any.platform.token", domain="test.auth0.com", client_id="test_client", http_client=StubHttpClient()
)
```

## One-time tenant setup

Workload Federation must be enabled for your tenant. While it is off, every token request is rejected with `INVALID_CLIENT`, the same as for a bad platform token.

Use the Management API with a token that has the scopes `create:workload_identity_issuers`, `create:clients`, `create:client_credentials`, `update:client_credentials` and `create:client_grants`. The client sets `client_authentication_methods`, which needs `create:client_credentials`, and changing it later needs `update:client_credentials`.

1. Register the platform as an issuer. `jwks_uri` is where the platform publishes its public keys, and `mappings` lists the platform token claims your client rules can use. Mapped claims are written to your tenant logs on every successful exchange, so only map claims you want to see there.

```
POST /api/v2/workload-identity-issuers
{ "display_name": "My platform", "issuer": "https://token.example.com", "jwks_uri": "https://token.example.com/.well-known/jwks.json",
  "mappings": [{ "source_claim": "repository", "target_claim": "repository" }] }
```

2. Create a client that trusts workloads from that issuer. A rule matches a mapped claim of the platform token, and a trailing `*` matches any ending.

```
POST /api/v2/clients
{ "name": "My workload", "app_type": "non_interactive",
  "client_authentication_methods": { "workload_federation": { "issuer_id": "<issuer id>", "rules": [{ "claim": "repository", "pattern": "my-org/*" }] } } }
```

3. Grant the client access to your API. The API's client access policy must be `require_client_grant`.

```
POST /api/v2/client-grants
{ "client_id": "<client id>", "audience": "https://api.example.com", "scope": ["read:data"], "subject_type": "client" }
```

The platform token must be issued for `https://<your tenant or custom domain>/`, which is the value `subject_token_provider` receives. It must also carry its own `sub` claim, even when you map a different claim. Make sure the platform token carries a `kid`. Without one, Auth0 may not find the right key when the issuer publishes several keys or has just rotated them.

## Troubleshooting

Every problem with the platform token returns `INVALID_CLIENT`, and the reason is in the tenant logs. Look for a `feccft` entry and read `details.client_authentication_error`. The usual causes are a platform token with the wrong audience or no `sub` claim, an issuer that does not match, a rule that does not match, and a tenant where Workload Federation is not enabled (see [One-time tenant setup](#one-time-tenant-setup)).

If the reason is `'sub' claim does not equal 'client_id'`, Auth0 did not handle the request as Workload Federation. Check that it is enabled for your tenant and that `client_id` is your Workload Federation client.

A 401 can also be temporary, for example while Auth0 cannot reach the issuer's `jwks_uri`. Try again after a short wait before changing the setup.

A client with no grant for the requested API, or an API that is not registered, is reported separately as `ACCESS_DENIED` with the reason from Auth0.
