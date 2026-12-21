"""What the Auth0-Client header reports about this package."""

import importlib.metadata

_PACKAGE = "auth0-ai-ms-agent"
_FRAMEWORK = ("agent-framework", "agent-framework-core")


def package_version(package: str) -> str:
    """Return the installed version of a package, or "unknown" when it is not installed."""
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def build_client_info(client_info: dict | None = None) -> dict:
    """
    Build the client_info this package hands to auth0-ai.

    Args:
        client_info: Optional. An identity the application supplied. It stays the reported client, and this package is added to its env.

    Returns:
        The client_info dict. A malformed client_info is returned unchanged so auth0-ai rejects it.
    """
    framework, dist = _FRAMEWORK
    env = {framework: package_version(dist)}
    version = package_version(_PACKAGE)
    if client_info is None:
        return {"name": _PACKAGE, "version": version, "env": env}

    if not isinstance(client_info, dict) or not isinstance(client_info.get("env", {}), dict):
        return client_info
    return {**client_info, "env": {**client_info.get("env", {}), _PACKAGE: version, **env}}


def with_identity(auth0: dict | None) -> dict:
    """Return the auth0 options with the client_info this package reports."""
    options = auth0 or {}
    return {**options, "client_info": build_client_info(options.get("client_info"))}
