"""Tests for safe credential-store backend selection."""

import unittest
from unittest.mock import MagicMock, patch

import credential_store


class CredentialStoreTests(unittest.TestCase):
    @patch("credential_store.sys.platform", "linux")
    @patch("credential_store._keyring_module")
    def test_get_api_key_uses_system_service(self, module):
        module.get_password.return_value = "secret"
        self.assertEqual(credential_store.get_api_key("openai"), "secret")
        module.get_password.assert_called_once_with("JARVIS", "openai")

    @patch("credential_store.keyring", create=True)
    def test_rejects_empty_key(self, _keyring):
        with self.assertRaises(ValueError):
            credential_store.set_api_key("openai", "  ")


if __name__ == "__main__":
    unittest.main()
