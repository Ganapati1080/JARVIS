"""Ollama adapter."""

from .base import BaseProvider


class OllamaProvider(BaseProvider):
    def __init__(self, model: str, api_key=None):
        super().__init__(model, api_key)
        try:
            import ollama
        except ImportError as exc:
            raise RuntimeError("Ollama support is missing. Install the 'ollama' Python package.") from exc
        self.client = ollama

    def chat(self, *, model=None, messages, stream=True, tools=None, **kwargs):
        request = {"model": model or self.model, "messages": messages, "stream": stream}
        if tools:
            request["tools"] = tools
        request.update(kwargs)
        yield from self.client.chat(**request)

    def test_connection(self):
        try:
            self.client.list()
            return True, "Connected to Ollama."
        except Exception as exc:
            return False, f"Could not connect to Ollama: {exc}"
