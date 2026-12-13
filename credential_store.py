"""Secure storage for provider API credentials.

Credentials are stored in the operating system's credential manager.
There is deliberately no plaintext-file fallback.
"""

import sys

SERVICE_NAME = "JARVIS"


def _import_keyring():
    try:
        import keyring
    except ImportError as exc:
        raise RuntimeError(
            "Secure credential storage is unavailable. Install the 'keyring' package."
        ) from exc
    return keyring


def _keyring_module():
    keyring = _import_keyring()
    backend = keyring.get_keyring()
    backend_name = f"{backend.__class__.__module__}.{backend.__class__.__name__}".lower()
    priority = getattr(backend, "priority", 0)

    if priority <= 0 or "fail" in backend_name or "keyrings.alt" in backend_name:
        raise RuntimeError(
            "No secure system credential manager is available. "
            "On Linux, configure a Secret Service provider such as GNOME Keyring "
            "or KWallet, then restart JARVIS."
        )

    if sys.platform.startswith("linux") and not any(
        name in backend_name for name in ("secretservice", "kwallet")
    ):
        raise RuntimeError(
            "JARVIS requires a Secret Service or KWallet credential backend on Linux. "
            "No API key was saved."
        )

    return keyring


def get_api_key(provider: str) -> str | None:
    """Retrieve a provider API key, or None when none has been saved."""
    return _keyring_module().get_password(SERVICE_NAME, provider)


def set_api_key(provider: str, api_key: str) -> None:
    """Save a provider API key in the system credential manager."""
    if not api_key or not api_key.strip():
        raise ValueError("API key cannot be empty.")
    _keyring_module().set_password(SERVICE_NAME, provider, api_key.strip())


def delete_api_key(provider: str) -> None:
    """Delete a saved provider API key."""
    keyring = _keyring_module()
    try:
        keyring.delete_password(SERVICE_NAME, provider)
    except keyring.errors.PasswordDeleteError:
        pass
