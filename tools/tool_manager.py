
"""JARVIS tool manager.

Only explicitly approved functions can be loaded and executed.
"""

import json
import re
from pathlib import Path

from tools.weather import get_weather


ROOT = Path(__file__).resolve().parent
REGISTRY_PATH = ROOT / "tool_registry.json"


# Explicit allowlist: tools must be listed here before they can run.
APPROVED_FUNCTIONS = {
    ("tools.weather", "get_weather"): get_weather,
}


def _load_enabled_tools():
    """Load enabled tools that are also explicitly approved."""

    try:
        registry = json.loads(
            REGISTRY_PATH.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return []

    if not isinstance(registry, dict):
        return []

    tools = registry.get("tools", [])

    if not isinstance(tools, list):
        return []

    enabled_tools = []

    for item in tools:
        if not isinstance(item, dict):
            continue

        key = (
            item.get("module"),
            item.get("function")
        )

        if (
            item.get("enabled") is True
            and key in APPROVED_FUNCTIONS
        ):
            enabled_tools.append(item)

    return enabled_tools


def _extract_weather_request(command):
    """Extract a location and optional day from a weather request."""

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

    day_match = re.search(
        r"\b(today|tomorrow)\b",
        location,
        re.IGNORECASE
    )

    if day_match:
        day = day_match.group(1).lower()
        location = (
            location[:day_match.start()]
            + location[day_match.end():]
        ).strip()

    # Remove common trailing punctuation.
    location = location.strip(" .,!?:;")

    if not location:
        return None, None

    return location, day


def handle_tool_command(command):
    """Check whether a command matches an enabled approved tool."""

    enabled_tools = _load_enabled_tools()

    weather_enabled = any(
        item.get("module") == "tools.weather"
        and item.get("function") == "get_weather"
        for item in enabled_tools
    )

    if not weather_enabled:
        return {
            "handled": False,
            "response": None
        }

    location, day = _extract_weather_request(command)

    if location is None:
        return {
            "handled": False,
            "response": None
        }

    try:
        response = get_weather(location, day)

        return {
            "handled": True,
            "response": response
        }

    except Exception as exc:
        return {
            "handled": True,
            "response": (
                "I encountered an error while retrieving "
                f"the weather: {exc}"
            )
        }


def list_available_tools():
    """Return a readable list of enabled and approved tools."""

    enabled_tools = _load_enabled_tools()

    if not enabled_tools:
        return "I currently have no enabled tools, sir."

    descriptions = []

    for item in enabled_tools:
        name = item.get("name", "Unnamed tool")
        description = item.get(
            "description",
            "No description available."
        )

        descriptions.append(
            f"- {name}: {description}"
        )

    return (
        "My currently available tools are:\n"
        + "\n".join(descriptions)
    )
