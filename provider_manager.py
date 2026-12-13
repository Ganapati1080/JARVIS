"""Create the configured JARVIS AI provider."""

import os

from MEMORIES.memory_manager import load_config
from model_catalog import DEFAULT_MODELS
from credential_store import get_api_key
from providers.ollama_provider import OllamaProvider
from providers.openai_provider import OpenAIProvider
from providers.google_provider import GoogleProvider

PROVIDER_CLASSES = {
    "ollama": OllamaProvider,
    "openai": OpenAIProvider,
    "google": GoogleProvider,
}


class ProviderManager:
    def __init__(self, provider_name=None, model=None, api_key=None):
        config = load_config().get("ai", {})
        self.provider_name = provider_name or config.get("provider", "ollama")
        provider_models = DEFAULT_MODELS.get(self.provider_name, {})
        self.model = model or config.get("model") or next(iter(provider_models), "llama3.1")
        if self.model not in provider_models:
            raise ValueError(
                f"Unknown model '{self.model}' for provider '{self.provider_name}'."
            )
        if api_key is None and self.provider_name != "ollama":
            environment_names = {
                "openai": "OPENAI_API_KEY",
                "google": "GEMINI_API_KEY",
            }
            environment_key = os.environ.get(environment_names.get(self.provider_name, ""))
            if self.provider_name == "google":
                environment_key = environment_key or os.environ.get("GOOGLE_API_KEY")
            api_key = environment_key or get_api_key(self.provider_name)
        provider_class = PROVIDER_CLASSES.get(self.provider_name)
        if provider_class is None:
            raise ValueError(f"Unsupported AI provider: {self.provider_name}")
        self.provider = provider_class(self.model, api_key=api_key)

    def chat(self, **kwargs):
        return self.provider.chat(**kwargs)

    def test_connection(self):
        return self.provider.test_connection()


def get_active_provider():
    """Return a provider instance for the current config."""
    return ProviderManager()
