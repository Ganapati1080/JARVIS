"""Tests for credential-store validation and delegation."""

import unittest
from unittest.mock import MagicMock, patch

import credential_store


class CredentialStoreTests(unittest.TestCase):
    def test_get_api_key_uses_system_service(self):
        backend = MagicMock()
        backend.get_password.return_value = "secret"
        with patch("credential_store._keyring_module", return_value=backend):
            self.assertEqual(credential_store.get_api_key("openai"), "secret")
        backend.get_password.assert_called_once_with("JARVIS", "openai")

    def test_rejects_empty_key(self):
        with self.assertRaises(ValueError):
            credential_store.set_api_key("openai", "  ")

    @patch("credential_store.sys.platform", "linux")
    @patch("credential_store.keyring.get_keyring")
    def test_rejects_non_secretservice_linux_backend(self, get_backend):
        backend = MagicMock()
        backend.__class__.__module__ = "keyrings.alt.file"
        backend.__class__.__name__ = "PlaintextKeyring"
        backend.priority = 1
        get_backend.return_value = backend
        with self.assertRaises(RuntimeError):
            credential_store._keyring_module()


if __name__ == "__main__":
    unittest.main()
