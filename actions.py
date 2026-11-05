"""Safe, allowlisted Windows desktop actions for JARVIS.

Only explicitly listed applications and actions can be launched. No arbitrary
shell commands are accepted from the language model.
"""
from __future__ import annotations

import re
import ctypes
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path


APP_ALIASES = {
    "opera gx": "opera_gx",
    "opera": "opera_gx",
    "vs code": "vscode",
    "visual studio code": "vscode",
    "code": "vscode",
    "calculator": "calculator",
    "calc": "calculator",
    "notepad": "notepad",
    "file explorer": "explorer",
    "explorer": "explorer",
}


def _find_app(app_key: str) -> str | None:
    """Resolve a known application without invoking a command shell."""
    if app_key == "calculator":
        return shutil.which("calc.exe") or "calc.exe"
    if app_key == "notepad":
        return shutil.which("notepad.exe") or "notepad.exe"
    if app_key == "explorer":
        return shutil.which("explorer.exe") or "explorer.exe"

    if app_key == "firefox":
        found = shutil.which("firefox.exe") or shutil.which("firefox")
        if found:
            return found
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Mozilla Firefox/firefox.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Mozilla Firefox/firefox.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Mozilla Firefox/firefox.exe",
        ]
        return next((str(p) for p in candidates if p.is_file()), None)

    if app_key == "opera_gx":
        opera_path = (
            Path(os.environ["LOCALAPPDATA"])
            / "Programs"
            / "Opera GX"
            / "opera.exe"
        )

        if opera_path.is_file():
            return str(opera_path)

        return None

    if app_key == "vscode":
        found = shutil.which("code.cmd") or shutil.which("code")
        if found:
            return found
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/Code.exe",
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft VS Code/Code.exe",
        ]
        return next((str(p) for p in candidates if p.is_file()), None)

    return None


def _open_app(app_key: str) -> str:
    executable = _find_app(app_key)
    if not executable:
        friendly = {
            "opera_gx": "Opera GX",
            "vscode": "Visual Studio Code",
            "calculator": "Calculator",
            "notepad": "Notepad",
            "explorer": "File Explorer",
        }.get(app_key, app_key)
        return f"I couldn't locate {friendly} on this computer, sir."

    try:
        subprocess.Popen([executable], shell=False)
        friendly = {
            "opera_gx": "Opera GX",
            "vscode": "Visual Studio Code",
            "calculator": "Calculator",
            "notepad": "Notepad",
            "explorer": "File Explorer",
        }.get(app_key, app_key)
        return f"Opening {friendly}, sir."
    except OSError as exc:
        return f"I couldn't open that application: {exc}"


def _send_media_key(virtual_key: int) -> None:
    """Send a standard Windows media key (no third-party keyboard hook)."""
    user32 = ctypes.windll.user32
    KEYEVENTF_KEYUP = 0x0002
    user32.keybd_event(virtual_key, 0, 0, 0)
    user32.keybd_event(virtual_key, 0, KEYEVENTF_KEYUP, 0)


def _lock_windows() -> str:
    try:
        if not ctypes.windll.user32.LockWorkStation():
            return "Windows didn't accept the lock request, sir."
        return "Locking the computer, sir."
    except Exception as exc:
        return f"I couldn't lock the computer: {exc}"


def handle_action(command: str) -> dict:
    """Return a handled response or pass the phrase to the conversational AI."""
    text = command.lower().strip()
    text = text.rstrip(" .!?")

    if re.search(r"\b(what time is it|tell me the time|current time)\b", text):
        now = datetime.now().astimezone()
        return {
            "handled": True,
            "response": f"It's {now.strftime('%I:%M %p').lstrip('0')}, sir."
        }

    if re.search(r"\b(lock (my )?(computer|pc|workstation)|lock the computer)\b", text):
        return {
            "handled": True,
            "confirmation_required": True,
            "action": "lock_computer",
            "response": "Locking your computer will end this interaction until you sign in again. Should I proceed?"
        }

    if re.search(r"\b(pause|play|resume|toggle) (the )?(music|media|song|audio)\b", text):
        try:
            VK_MEDIA_PLAY_PAUSE = 0xB3
            _send_media_key(VK_MEDIA_PLAY_PAUSE)
            return {"handled": True, "response": "Toggling media playback, sir."}
        except Exception as exc:
            return {"handled": True, "response": f"I couldn't control media playback: {exc}"}

    match = re.search(r"\b(?:open|launch|start)\s+(.+)$", text)
    if match:
        requested = match.group(1).strip()
        app_key = APP_ALIASES.get(requested)
        if app_key:
            return {"handled": True, "response": _open_app(app_key)}

    return {"handled": False}


def confirm_action(action: str) -> str:
    if action == "lock_computer":
        return _lock_windows()
    return "I don't recognize that pending action, sir."
