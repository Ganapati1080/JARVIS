"""JARVIS tool manager."""

from __future__ import annotations

import json
import re

from pathlib import Path

from tools.weather import get_weather


ROOT = Path(__file__).resolve().parent.parent

REGISTRY_PATH = ROOT / "tools" / "tool_registry.json"


# Explicit allowlist of executable functions.
# A registry entry alone cannot execute arbitrary Python code.

APPROVED_FUNCTIONS = {
    ("tools.weather", "get_weather"): get_weather
}


def _load_enabled_tools() -> set[str]:
    """Load the enabled tools from the registry."""

    try:
        registry = json.loads(
            REGISTRY_PATH.read_text(encoding="utf-8")
        )

        enabled = set()

        for item in registry.get("tools", []):

            key = (
                item.get("module"),
                item.get("function")
            )

            if (
                item.get("enabled") is True
                and key in APPROVED_FUNCTIONS
            ):
                enabled.add(item.get("name", ""))

        return enabled

    except (OSError, json.JSONDecodeError, TypeError):
        return set()


def _extract_weather_request(command: str):
    """Extract a location and requested day from a weather question."""

    match = re.search(
        r"\b(?:weather|forecast)\b.*?\b(?:in|for|at)\s+(.+)$",
        command.strip(),
        flags=re.IGNORECASE
    )

    if not match:
        return None

    location_and_day = match.group(1).strip(" .!?")

    day = (
        "tomorrow"
        if re.search(r"\btomorrow\b", location_and_day, re.I)
        else "today"
    )

    location = re.sub(
        r"\b(?:today|tomorrow)\b",
        "",
        location_and_day,
        flags=re.IGNORECASE
    )

    location = re.sub(
        r"\bplease\b",
        "",
        location,
        flags=re.IGNORECASE
    ).strip(" ,.!?")

    if not location:
        return None

    return location, day


def handle_tool_command(command: str) -> dict:
    """
    Check whether a tool can handle the command.

    Returns:
        {"handled": False} if no tool matches.

        Otherwise returns a dictionary containing
        the tool name and its response.
    """

    enabled_tools = _load_enabled_tools()

    # WEATHER TOOL
    weather_request = _extract_weather_request(command)

    if weather_request and "weather" in enabled_tools:

        location, day = weather_request

        try:
            return {
                "handled": True,
                "tool": "weather",
                "response": get_weather(location, day)
            }

        except Exception as exc:

            return {
                "handled": True,
                "tool": "weather",
                "response": (
                    f"I couldn't retrieve the forecast, sir. {exc}"
                )
            }

    # No matching tool.
    return {
        "handled": False
    }
