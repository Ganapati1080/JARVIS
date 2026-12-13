"""Cross-platform, allowlisted desktop actions for JARVIS.

The public API is intentionally stable so the assistant core does not need
platform-specific logic. No arbitrary shell commands are accepted.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime

from platform_actions import linux, windows


APP_ALIASES = {
    "opera gx": "opera_gx", "opera": "opera_gx",
    "vs code": "vscode", "visual studio code": "vscode", "code": "vscode",
    "calculator": "calculator", "calc": "calculator",
    "notepad": "notepad", "text editor": "notepad",
    "file explorer": "explorer", "file manager": "explorer", "explorer": "explorer",
    "firefox": "firefox",
}


def _backend():
    return windows if sys.platform == "win32" else linux


def handle_action(command: str) -> dict:
    """Return a handled response or pass the phrase to the conversational AI."""
    text = command.lower().strip().rstrip(" .!?")

    if re.search(r"\\b(what time is it|tell me the time|current time)\\b", text):
        now = datetime.now().astimezone()
        return {"handled": True, "response": f"It's {now.strftime('%I:%M %p').lstrip('0')}, sir."}

    if re.search(r"\\b(lock (my )?(computer|pc|workstation)|lock the computer)\\b", text):
        return {
            "handled": True,
            "confirmation_required": True,
            "action": "lock_computer",
            "response": "Locking your computer will end this interaction until you sign in again. Should I proceed?",
        }

    if re.search(r"\\b(pause|play|resume|toggle) (the )?(music|media|song|audio)\\b", text):
        return {"handled": True, "response": _backend().toggle_media()}

    match = re.search(r"\\b(?:open|launch|start)\\s+(.+)$", text)
    if match:
        app_key = APP_ALIASES.get(match.group(1).strip())
        if app_key:
            return {"handled": True, "response": _backend().open_app(app_key)}

    return {"handled": False}


def confirm_action(action: str) -> str:
    if action == "lock_computer":
        return _backend().lock_computer()
    return "I don't recognize that pending action, sir."
