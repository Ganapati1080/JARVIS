"""Linux desktop-action backend for JARVIS.

Uses desktop-entry executables, playerctl, xdg-open and systemd-logind.
All subprocess calls use argument lists with shell=False.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


APP_CANDIDATES = {
    "opera_gx": ("opera", "opera-gx"),
    "firefox": ("firefox",),
    "vscode": ("code", "codium"),
    "calculator": ("gnome-calculator", "kcalc", "galculator", "mate-calc"),
    "notepad": ("mousepad", "gedit", "kate", "xed", "leafpad"),
}


def _find_app(app_key: str) -> str | None:
    if app_key == "explorer":
        return shutil.which("xdg-open")
    for candidate in APP_CANDIDATES.get(app_key, ()):
        executable = shutil.which(candidate)
        if executable:
            return executable
    return None


def open_app(app_key: str) -> str:
    executable = _find_app(app_key)
    if not executable:
        return f"I couldn't locate {_friendly_name(app_key)}. Is it installed?"
    args = [executable, str(Path.home())] if app_key == "explorer" else [executable]
    try:
        subprocess.Popen(args, shell=False, start_new_session=True)
        return f"Opening {_friendly_name(app_key)}, sir."
    except OSError as exc:
        return f"I couldn't open that application: {exc}"


def _friendly_name(app_key: str) -> str:
    return {
        "opera_gx": "Opera GX", "firefox": "Firefox",
        "vscode": "Visual Studio Code", "calculator": "Calculator",
        "notepad": "a text editor", "explorer": "File Manager",
    }.get(app_key, app_key)


def toggle_media() -> str:
    playerctl = shutil.which("playerctl")
    if not playerctl:
        return "Media controls need playerctl. Install it with: sudo pacman -S playerctl"
    try:
        result = subprocess.run(
            [playerctl, "play-pause"], check=False, capture_output=True,
            text=True, timeout=5, shell=False,
        )
        if result.returncode == 0:
            return "Toggling media playback, sir."
        detail = result.stderr.strip() or "No compatible media player is available."
        return f"I couldn't control media playback: {detail}"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"I couldn't control media playback: {exc}"


def lock_computer() -> str:
    loginctl = shutil.which("loginctl")
    if not loginctl:
        return "I couldn't find loginctl, so I can't request a session lock."
    try:
        result = subprocess.run(
            [loginctl, "lock-session"], check=False, capture_output=True,
            text=True, timeout=5, shell=False,
        )
        if result.returncode == 0:
            return "Lock request sent to the desktop session, sir."
        detail = result.stderr.strip() or "The session did not accept the lock request."
        return f"I couldn't lock the computer: {detail}"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"I couldn't lock the computer: {exc}"
