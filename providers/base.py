"""Common interface for JARVIS AI providers."""

from abc import ABC, abstractmethod


class BaseProvider(ABC):
    """Provider contract used by the JARVIS conversation engine.

    Adapters accept the shared JARVIS message/tool format and return
    Ollama-shaped stream chunks so the existing conversation loop remains
    provider-independent.
    """

    def __init__(self, model: str, api_key: str | None = None):
        self.model = model
        self.api_key = api_key

    @abstractmethod
    def chat(self, *, model=None, messages, stream=True, tools=None, **kwargs):
        """Yield chunks containing message.content and optional tool_calls."""

    @abstractmethod
    def test_connection(self) -> tuple[bool, str]:
        """Return whether the provider can be reached and a useful message."""
