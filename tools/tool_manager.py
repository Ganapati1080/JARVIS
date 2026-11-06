"""Registry-backed tool discovery, schema generation, and guarded execution."""

import importlib
import inspect
import json
import re
from pathlib import Path
from typing import get_args, get_origin, get_type_hints, Union
import types

from tools.weather import get_weather

ROOT = Path(__file__).resolve().parent
REGISTRY_PATH = ROOT / "tool_registry.json"
APPROVED_FUNCTIONS = {("tools.weather", "get_weather"): get_weather}
_pending_tool_call = None


def _read_registry():
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _resolve_entry(item):
    key = (item.get("module"), item.get("function"))
    if key in APPROVED_FUNCTIONS:
        return APPROVED_FUNCTIONS[key]
    module_name, function_name = key
    if (item.get("approved") is not True or not isinstance(module_name, str)
            or not module_name.startswith("tools.") or not isinstance(function_name, str)
            or function_name.startswith("_")):
        return None
    try:
        module = importlib.import_module(module_name)
        function = getattr(module, function_name, None)
        return function if callable(function) else None
    except Exception as exc:
        print(f"[Tool load warning] {module_name}.{function_name}: {exc}")
        return None


def _load_enabled_tools():
    entries = _read_registry().get("tools", [])
    if not isinstance(entries, list):
        return []
    loaded = []
    for item in entries:
        if not isinstance(item, dict) or item.get("enabled") is not True:
            continue
        function = _resolve_entry(item)
        if function is not None:
            loaded.append((item, function))
    return loaded


def _json_type(annotation):
    """Map a conservative subset of Python annotations to JSON Schema."""
    if annotation in (inspect.Parameter.empty, str):
        return {"type": "string"}
    if annotation is int:
        return {"type": "integer"}
    if annotation is float:
        return {"type": "number"}
    if annotation is bool:
        return {"type": "boolean"}
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in (Union, types.UnionType):
        non_none = [arg for arg in args if arg is not type(None)]
        if len(non_none) == 1:
            schema = _json_type(non_none[0])
            schema["type"] = [schema["type"], "null"]
            return schema
    if origin is list and args:
        return {"type": "array", "items": _json_type(args[0])}
    raise TypeError(f"Unsupported tool parameter annotation: {annotation!r}")


def get_ollama_tool_definitions():
    """Build Ollama function schemas only for approved, enabled tools."""
    definitions = []
    for item, function in _load_enabled_tools():
        try:
            if inspect.iscoroutinefunction(function):
                raise TypeError("Async tools are not supported yet.")
            signature = inspect.signature(function)
            hints = get_type_hints(function)
            properties = {}
            required = []
            for name, parameter in signature.parameters.items():
                if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
                    raise TypeError("Variadic parameters are not supported.")
                annotation = hints.get(name, parameter.annotation)
                properties[name] = _json_type(annotation)
                if parameter.default is inspect.Parameter.empty:
                    required.append(name)
            definitions.append({
                "type": "function",
                "function": {
                    "name": item.get("name") or function.__name__,
                    "description": item.get("description") or inspect.getdoc(function) or "Approved JARVIS tool.",
                    "parameters": {
                        "type": "object",
                        "properties": properties,
                        "required": required,
                    },
                },
            })
        except (TypeError, ValueError) as exc:
            print(f"[Tool schema warning] {function.__name__}: {exc}")
    return definitions


def _find_tool(name):
    for item, function in _load_enabled_tools():
        if name in (item.get("name"), function.__name__):
            return item, function
    return None, None


def _validate_value(name, value, annotation):
    if annotation is inspect.Parameter.empty:
        return
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in (Union, types.UnionType):
        if value is None and type(None) in args:
            return
        choices = [arg for arg in args if arg is not type(None)]
        if len(choices) == 1:
            _validate_value(name, value, choices[0])
            return
    if origin is list:
        if not isinstance(value, list):
            raise ValueError(f"'{name}' must be a list.")
        if args:
            for entry in value:
                _validate_value(name, entry, args[0])
        return
    if annotation in (str, int, float, bool):
        if annotation is int and isinstance(value, bool):
            raise ValueError(f"'{name}' must be an integer, not a boolean.")
        if annotation is float and isinstance(value, int) and not isinstance(value, bool):
            return
        if not isinstance(value, annotation):
            raise ValueError(f"'{name}' must be {annotation.__name__}.")


def _validate_arguments(function, arguments):
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    signature = inspect.signature(function)
    bound = signature.bind(**arguments)
    bound.apply_defaults()
    hints = get_type_hints(function)
    for name, value in bound.arguments.items():
        annotation = hints.get(name, signature.parameters[name].annotation)
        _validate_value(name, value, annotation)
    return bound.args, bound.kwargs

def dispatch_tool_call(name, arguments):
    """Validate a model-requested call; queue confirmation unless explicitly disabled."""
    global _pending_tool_call
    item, function = _find_tool(name)
    if function is None:
        return {"status": "error", "message": f"Tool '{name}' is not approved and enabled."}
    try:
        args, kwargs = _validate_arguments(function, arguments)
    except (TypeError, ValueError) as exc:
        return {"status": "error", "message": f"Invalid arguments for {name}: {exc}"}

    if item.get("requires_confirmation", True) is not False:
        _pending_tool_call = (name, args, kwargs)
        return {
            "status": "confirmation_required",
            "message": (
                f"I can run {name} with these arguments: "
                f"{json.dumps(arguments, ensure_ascii=False)}. "
                "Please say or type confirm to proceed, or cancel."
            ),
        }
    return _execute(function, args, kwargs)


def _execute(function, args, kwargs):
    try:
        result = function(*args, **kwargs)
        return {"status": "success", "message": str(result)}
    except Exception as exc:
        return {"status": "error", "message": f"Tool execution failed: {exc}"}


def has_pending_tool_call():
    return _pending_tool_call is not None


def confirm_pending_tool_call():
    global _pending_tool_call
    if _pending_tool_call is None:
        return "There is no pending tool call to confirm."
    name, args, kwargs = _pending_tool_call
    _pending_tool_call = None
    _, function = _find_tool(name)
    if function is None:
        return "That tool is no longer approved and enabled."
    result = _execute(function, args, kwargs)
    return result["message"]


def cancel_pending_tool_call():
    global _pending_tool_call
    _pending_tool_call = None


def _extract_weather_request(command):
    command = command.strip()
    patterns = [
        r"(?:weather|forecast)\s+(?:for|in|at)\s+(.+)",
        r"(?:what(?:'s| is) the weather)\s+(?:like\s+)?(?:for|in|at)\s+(.+)",
    ]
    location = None
    for pattern in patterns:
        match = re.search(pattern, command, re.IGNORECASE)
        if match:
            location = match.group(1).strip()
            break
    if not location:
        return None, None
    day = "today"
    day_match = re.search(r"\b(today|tomorrow)\b", location, re.IGNORECASE)
    if day_match:
        day = day_match.group(1).lower()
        location = (location[:day_match.start()] + location[day_match.end():]).strip()
    location = location.strip(" .,!?:;")
    return (location, day) if location else (None, None)


def handle_tool_command(command):
    """Preserve the existing fast-path weather command."""
    enabled = any(item.get("module") == "tools.weather" and
                  item.get("function") == "get_weather"
                  for item, _ in _load_enabled_tools())
    if not enabled:
        return {"handled": False, "response": None}
    location, day = _extract_weather_request(command)
    if location is None:
        return {"handled": False, "response": None}
    result = dispatch_tool_call("weather", {"location": location, "day": day})
    if result["status"] == "confirmation_required":
        return {"handled": True, "response": result["message"]}
    return {"handled": True, "response": result["message"]}


def list_available_tools():
    enabled = _load_enabled_tools()
    if not enabled:
        return "I currently have no enabled tools, sir."
    lines = ["My currently available tools:"]
    for item, _ in enabled:
        confirmation = " (confirmation required)" if item.get("requires_confirmation", True) else ""
        lines.append(f"- {item.get('name', 'Unnamed tool')}: {item.get('description', 'No description available.')}{confirmation}")
    return "\n".join(lines)
