"""Google Gemini Developer API adapter."""

import os
import uuid

from .base import BaseProvider


class GoogleProvider(BaseProvider):
    def __init__(self, model: str, api_key=None):
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise RuntimeError("Google API key not found. Set GEMINI_API_KEY before using this provider.")
        super().__init__(model, key)
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError("Google Gemini support is missing. Install the 'google-genai' package.") from exc
        self.types = types
        self.client = genai.Client(api_key=key)

    def _contents(self, messages):
        contents = []
        types = self.types
        for message in messages:
            role = message.get("role")
            if role == "system":
                continue
            if role == "user":
                contents.append(types.Content(role="user", parts=[types.Part(text=message.get("content", ""))]))
            elif role == "assistant":
                parts = []
                if message.get("content"):
                    parts.append(types.Part(text=message["content"]))
                for call in message.get("tool_calls", []):
                    function = call.get("function", {})
                    parts.append(types.Part(function_call=types.FunctionCall(
                        name=function.get("name", ""), args=function.get("arguments", {})
                    )))
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            elif role == "tool":
                contents.append(types.Content(role="tool", parts=[types.Part(
                    function_response=types.FunctionResponse(
                        name=message.get("name", "tool"),
                        response={"result": message.get("content", "")},
                    )
                )]))
        return contents

    def _tool_config(self, tools):
        if not tools:
            return None
        declarations = []
        for tool in tools:
            function = tool.get("function", {})
            declarations.append(self.types.FunctionDeclaration(
                name=function.get("name", ""),
                description=function.get("description", ""),
                parameters_json_schema=function.get("parameters", {"type": "object", "properties": {}}),
            ))
        return [self.types.Tool(function_declarations=declarations)]

    def chat(self, *, model=None, messages, stream=True, tools=None, **kwargs):
        system_instruction = next(
            (item.get("content", "") for item in messages if item.get("role") == "system"),
            None,
        )
        config_args = {"system_instruction": system_instruction}
        tool_config = self._tool_config(tools)
        if tool_config:
            config_args["tools"] = tool_config
        config_args.update(kwargs)
        response_stream = self.client.models.generate_content_stream(
            model=model or self.model,
            contents=self._contents(messages),
            config=self.types.GenerateContentConfig(**config_args),
        )
        pending_calls = []
        for chunk in response_stream:
            candidates = getattr(chunk, "candidates", None) or []
            if not candidates:
                continue
            content = getattr(candidates[0], "content", None)
            for part in (getattr(content, "parts", None) or []):
                text = getattr(part, "text", None)
                if text:
                    yield {"message": {"content": text}}
                function_call = getattr(part, "function_call", None)
                if function_call:
                    pending_calls.append({
                        "id": f"google_{uuid.uuid4().hex}",
                        "type": "function",
                        "function": {
                            "name": function_call.name,
                            "arguments": dict(function_call.args or {}),
                        },
                    })
        if pending_calls:
            yield {"message": {"content": "", "tool_calls": pending_calls}}

    def test_connection(self):
        try:
            self.client.models.get(model=self.model)
            return True, f"Connected to Google; model '{self.model}' is accessible."
        except Exception as exc:
            return False, f"Google connection/model check failed: {exc}"
