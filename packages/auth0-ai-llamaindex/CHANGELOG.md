# Change Log

## [1.1.0](https://github.com/auth0/auth0-ai-python/tree/auth0-ai-llamaindex-1.1.0) (2026-12-22)

**⚠️ Breaking: `auth0-ai` 1.2.0 and `auth0-python` 5.2 or newer are now required**
- This package now needs `auth0-ai` 1.2.0 or later, which needs `auth0-python` 5.2 or later, so an app that pins `auth0-python` 4.x must upgrade it. From `auth0-python` 5 the `Auth0Error` class is imported from `auth0.authentication.exceptions` and no longer from `auth0`, so code that catches it from the old path needs the new import.

**Added**
- feat: send Auth0-Client and User-Agent headers on requests to Auth0 [\#223](https://github.com/auth0/auth0-ai-python/pull/223) ([kishore7snehil](https://github.com/kishore7snehil))
