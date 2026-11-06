"""JARVIS tool manager: registry + explicit approval gate."""

import importlib
import json
import re
from pathlib import Path

from tools.weather import get_weather

ROOT = Path(__file__).resolve().parent
REGISTRY_PATH = ROOT / "tool_registry.json"

# Legacy built-in allowlist. Existing weather behavior remains unchanged.
APPROVED_FUNCTIONS = {("tools.weather", "get_weather"): get_weather}


def _read_registry():
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _load_enabled_tools():
    """Load only enabled entries that pass the approval gate."""
    entries = _read_registry().get("tools", [])
    if not isinstance(entries, list):
        return []
    result = []
    for item in entries:
        if not isinstance(item, dict) or item.get("enabled") is not True:
            continue
        key = (item.get("module"), item.get("function"))
        if key in APPROVED_FUNCTIONS:
            result.append(item)
        elif item.get("approved") is True:
            # Import only after explicit human approval in the registry.
            module_name, function_name = key
            if not isinstance(module_name, str) or not module_name.startswith("tools."):
                continue
            if not isinstance(function_name, str) or function_name.startswith("_"):
                continue
            try:
                module = importlib.import_module(module_name)
                function = getattr(module, function_name, None)
                if callable(function):
                    result.append(item)
            except Exception as exc:
                print(f"[Tool load warning] {module_name}.{function_name}: {exc}")
    return result


def _extract_weather_request(command):
    command = command.strip()
    patterns = [
        r"(?:weather|forecast)\\s+(?:for|in|at)\\s+(.+)",
        r"(?:what(?:'s| is) the weather)\\s+(?:like\\s+)?(?:for|in|at)\\s+(.+)",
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
    day_match = re.search(r"\\b(today|tomorrow)\\b", location, re.IGNORECASE)
    if day_match:
        day = day_match.group(1).lower()
        location = (location[:day_match.start()] + location[day_match.end():]).strip()
    location = location.strip(" .,!?:;")
    return (location, day) if location else (None, None)


def handle_tool_command(command):
    enabled = _load_enabled_tools()
    weather = next((item for item in enabled if item.get("module") == "tools.weather"
                    and item.get("function") == "get_weather"), None)
    if not weather:
        return {"handled": False, "response": None}
    location, day = _extract_weather_request(command)
    if location is None:
        return {"handled": False, "response": None}
    try:
        return {"handled": True, "response": get_weather(location, day)}
    except Exception as exc:
        return {"handled": True, "response": f"I encountered an error while retrieving the weather: {exc}"}


def list_available_tools():
    enabled = _load_enabled_tools()
    if not enabled:
        return "I currently have no enabled tools, sir."
    lines = ["My currently available tools:"]
    for item in enabled:
        lines.append(f"- {item.get('name', 'Unnamed tool')}: {item.get('description', 'No description available.')}")
    return "\\n".join(lines)
