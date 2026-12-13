"""Basic tests for the provider-independent configuration layer."""

import unittest
from unittest.mock import patch

from model_catalog import DEFAULT_MODELS
from provider_manager import ProviderManager


class ProviderCatalogueTests(unittest.TestCase):
    def test_all_catalogue_providers_have_adapters(self):
        from provider_manager import PROVIDER_CLASSES
        self.assertEqual(set(DEFAULT_MODELS), set(PROVIDER_CLASSES))

    def test_each_provider_has_models(self):
        for provider, models in DEFAULT_MODELS.items():
            with self.subTest(provider=provider):
                self.assertTrue(models)
                for model_id, details in models.items():
                    self.assertTrue(model_id)
                    self.assertIn("name", details)
                    self.assertIn("description", details)
                    self.assertIn("requires_api_key", details)
                    self.assertIn("local", details)

    def test_unknown_provider_is_rejected(self):
        with patch("provider_manager.load_config", return_value={"ai": {}}):
            with self.assertRaises(ValueError):
                ProviderManager(provider_name="not-a-provider", model="example")


if __name__ == "__main__":
    unittest.main()
