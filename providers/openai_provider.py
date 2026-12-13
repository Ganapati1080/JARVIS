"""OpenAI Chat Completions adapter."""

import json
import os

from .base import BaseProvider


class OpenAIProvider(BaseProvider):
    def __init__(self, model: str, api_key=None):
        key = api_key or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("OpenAI API key not found. Set OPENAI_API_KEY before using this provider.")
        super().__init__(model, key)
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("OpenAI support is missing. Install the 'openai' package.") from exc
        self.client = OpenAI(api_key=key)

    @staticmethod
    def _messages(messages):
        converted = []
        for item in messages:
            message = dict(item)
            calls = message.get("tool_calls")
            if message.get("role") == "assistant" and calls:
                native_calls = []
                for call in calls:
                    function = call.get("function", {})
                    arguments = function.get("arguments", {})
                    native_calls.append({
                        "id": call.get("id", "jarvis_tool_call"),
                        "type": "function",
                        "function": {
                            "name": function.get("name", ""),
                            "arguments": arguments if isinstance(arguments, str) else json.dumps(arguments),
                        },
                    })
                message["tool_calls"] = native_calls
            converted.append(message)
        return converted

    def chat(self, *, model=None, messages, stream=True, tools=None, **kwargs):
        response = self.client.chat.completions.create(
            model=model or self.model,
            messages=self._messages(messages),
            stream=True,
            tools=tools or None,
            **kwargs,
        )
        pending_calls = {}
        for chunk in response:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            content = delta.content or ""
            if content:
                yield {"message": {"content": content}}
            for call in (delta.tool_calls or []):
                entry = pending_calls.setdefault(call.index, {
                    "id": call.id or f"openai_call_{call.index}",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                })
                if call.id:
                    entry["id"] = call.id
                if call.function:
                    if call.function.name:
                        entry["function"]["name"] += call.function.name
                    if call.function.arguments:
                        entry["function"]["arguments"] += call.function.arguments
        if pending_calls:
            calls = []
            for index in sorted(pending_calls):
                item = pending_calls[index]
                try:
                    item["function"]["arguments"] = json.loads(item["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    item["function"]["arguments"] = {}
                calls.append(item)
            yield {"message": {"content": "", "tool_calls": calls}}

    def test_connection(self):
        try:
            self.client.models.retrieve(self.model)
            return True, f"Connected to OpenAI; model '{self.model}' is accessible."
        except Exception as exc:
            return False, f"OpenAI connection/model check failed: {exc}"
