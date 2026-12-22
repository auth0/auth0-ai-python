# Auth0 AI SDK

`auth0-ai` is an SDK for building secure AI-powered applications using [Auth0](https://www.auth0.ai/).

This SDK provides base abstractions for authentication and authorization in AI applications including a set of tools for implementing [asynchronous authorization](https://auth0.com/ai/docs/intro/asynchronous-authorization) using the [Client Initiated Backchannel Authentication (CIBA)](https://openid.net/specs/openid-client-initiated-backchannel-authentication-core-1_0.html) protocol.

![Release](https://img.shields.io/pypi/v/auth0-ai) ![Downloads](https://img.shields.io/pypi/dw/auth0-ai) [![License](https://img.shields.io/:license-APACHE%202.0-blue.svg?style=flat)](https://opensource.org/license/apache-2-0)

## Installation

> ⚠️ **WARNING**: `auth0-ai` is currently **under heavy development**. We strictly follow [Semantic Versioning (SemVer)](https://semver.org/), meaning all **breaking changes will only occur in major versions**. However, please note that during this early phase, **major versions may be released frequently** as the API evolves. We recommend locking versions when using this in production.

```bash
pip install auth0-ai
```

## Workload Federation

`WorkloadFederation` gets Auth0 access tokens for a workload (for example a GitHub Actions job) by presenting the JWT its platform already issues. There is no client secret and no private key to manage.

```python
from auth0_ai.workload_federation import WorkloadFederation


async def get_platform_token(audience: str) -> str:
    # Return the JWT your platform issues for the given audience.
    ...


federation = WorkloadFederation(get_platform_token)  # reads AUTH0_DOMAIN and AUTH0_CLIENT_ID

token = await federation.get_access_token("https://api.example.com")
```

See the [Workload Federation guide](https://github.com/auth0/auth0-ai-python/blob/main/packages/auth0-ai/docs/workload-federation.md) for configuration, getting the platform token, error handling and the one-time tenant setup.

## Telemetry

Requests to Auth0 carry an `Auth0-Client` header with the SDK name and version, and the Python and `auth0-python` versions, plus a `User-Agent` header. Set `telemetry` to `False` in the `auth0` options of the authorizers to turn it off. `WorkloadFederation` has no such option, so pass a custom `http_client` that does not send the headers. The header value is a base64 encoded JSON object, so you can check what is sent.

---

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="https://cdn.auth0.com/website/sdks/logos/auth0_light_mode.png"   width="150">
    <source media="(prefers-color-scheme: dark)" srcset="https://cdn.auth0.com/website/sdks/logos/auth0_dark_mode.png" width="150">
    <img alt="Auth0 Logo" src="https://cdn.auth0.com/website/sdks/logos/auth0_light_mode.png" width="150">
  </picture>
</p>
<p align="center">Auth0 is an easy to implement, adaptable authentication and authorization platform. To learn more checkout <a href="https://auth0.com/why-auth0">Why Auth0?</a></p>
<p align="center">
This project is licensed under the Apache 2.0 license. See the <a href="https://github.com/auth0/auth0-ai-python/blob/main/LICENSE"> LICENSE</a> file for more info.</p>
