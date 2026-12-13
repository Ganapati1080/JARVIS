"""Windows desktop-action backend for JARVIS."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
from pathlib import Path


def _find_app(app_key: str) -> str | None:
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
            Path(os.environ.get("PROGRAMFILES", r"C:\\Program Files")) / "Mozilla Firefox/firefox.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\\Program Files (x86)")) / "Mozilla Firefox/firefox.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Mozilla Firefox/firefox.exe",
        ]
        return next((str(path) for path in candidates if path.is_file()), None)
    if app_key == "opera_gx":
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            return None
        path = Path(local) / "Programs" / "Opera GX" / "opera.exe"
        return str(path) if path.is_file() else None
    if app_key == "vscode":
        found = shutil.which("code.cmd") or shutil.which("code")
        if found:
            return found
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/Code.exe",
            Path(os.environ.get("PROGRAMFILES", r"C:\\Program Files")) / "Microsoft VS Code/Code.exe",
        ]
        return next((str(path) for path in candidates if path.is_file()), None)
    return None


def open_app(app_key: str) -> str:
    executable = _find_app(app_key)
    if not executable:
        return f"I couldn't locate {_friendly_name(app_key)} on this computer, sir."
    try:
        subprocess.Popen([executable], shell=False)
        return f"Opening {_friendly_name(app_key)}, sir."
    except OSError as exc:
        return f"I couldn't open that application: {exc}"


def _friendly_name(app_key: str) -> str:
    return {
        "opera_gx": "Opera GX", "vscode": "Visual Studio Code",
        "calculator": "Calculator", "notepad": "Notepad",
        "explorer": "File Explorer", "firefox": "Firefox",
    }.get(app_key, app_key)


def toggle_media() -> str:
    try:
        user32 = ctypes.windll.user32
        key_up = 0x0002
        media_play_pause = 0xB3
        user32.keybd_event(media_play_pause, 0, 0, 0)
        user32.keybd_event(media_play_pause, 0, key_up, 0)
        return "Toggling media playback, sir."
    except Exception as exc:
        return f"I couldn't control media playback: {exc}"


def lock_computer() -> str:
    try:
        if not ctypes.windll.user32.LockWorkStation():
            return "Windows didn't accept the lock request, sir."
        return "Locking the computer, sir."
    except Exception as exc:
        return f"I couldn't lock the computer: {exc}"
