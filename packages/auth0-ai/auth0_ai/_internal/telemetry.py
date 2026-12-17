"""What the Auth0-Client header reports about this package and the packages built on it."""

import base64
import importlib.metadata
import json
import platform

_PACKAGE = "auth0-ai"


def package_version(package: str) -> str:
    """Return the installed version of a package, or "unknown" when it is not installed."""
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _validate(client_info: object) -> None:
    env = client_info.get("env", {}) if isinstance(client_info, dict) else None
    valid = (
        isinstance(client_info, dict)
        and all(isinstance(client_info.get(key), str) and client_info[key].strip() for key in ("name", "version"))
        and isinstance(env, dict)
        and all(isinstance(key, str) and isinstance(value, str) for key, value in env.items())
    )
    if not valid:
        raise ValueError('client_info must be a dict with non-empty string "name" and "version" and an optional "env" dict of strings.')


def build_client_info(wrapper: dict | None = None) -> dict:
    """
    Build the client_info sent in the Auth0-Client header.

    Args:
        wrapper: Optional. The identity of a package built on this one. It is reported as the client, and this package is added to its env.

    Returns:
        The client_info dict, with the Python and auth0-python versions in env.

    Raises:
        ValueError: If wrapper is not a dict with non-empty string name and version and an optional env dict of strings.
    """
    versions = {"auth0-python": package_version("auth0-python"), "python": platform.python_version()}
    if wrapper is None:
        return {"name": _PACKAGE, "version": package_version(_PACKAGE), "env": versions}

    _validate(wrapper)
    return {**wrapper, "env": {**wrapper.get("env", {}), _PACKAGE: package_version(_PACKAGE), **versions}}


def build_headers() -> dict[str, str]:
    """Build the Auth0-Client and User-Agent headers for a request this package makes itself."""
    client_info = base64.b64encode(json.dumps(build_client_info()).encode("utf-8")).decode()
    return {"Auth0-Client": client_info, "User-Agent": f"Python/{platform.python_version()}"}
