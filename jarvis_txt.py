
"""JARVIS text interface."""

import re
import subprocess
import sys
from pathlib import Path

from actions import handle_action, confirm_action
from tools.tool_manager import (
    handle_tool_command,
    list_available_tools
)

# Reuse the existing voice and AI functions.
from jarvis_voice import speak, ask_ollama, loop


ROOT = Path(__file__).resolve().parent


def launch_voice_mode():
    """Launch a fresh voice-mode process in a new console."""

    python_path = Path(sys.executable)

    if python_path.name.lower() == "pythonw.exe":
        python_path = python_path.with_name("python.exe")

    if not python_path.is_file():
        raise FileNotFoundError("Could not locate python.exe.")

    subprocess.Popen(
        [str(python_path), str(ROOT / "jarvis_voice.py")],
        cwd=str(ROOT),
        creationflags=subprocess.CREATE_NEW_CONSOLE
    )


def is_tool_list_request(command):
    return bool(re.search(
        r"\b(?:what|which) tools (?:do you have|are available)\b"
        r"|\blist (?:your )?tools\b",
        command,
        re.IGNORECASE
    ))


def main():
    pending_action = None

    print("=" * 45)
    print("          JARVIS TEXT INTERFACE")
    print("=" * 45)
    print("Type commands below.")
    print("Type VOICE to return to voice mode.")
    print("Type EXIT to shut down JARVIS.")
    print("=" * 45)

    speak(
        "Text interface online, sir. "
        "You can type your commands whenever you're ready."
    )

    try:
        while True:
            try:
                command = input("\nYou: ").strip()
            except EOFError:
                break

            if not command:
                continue

            normalized = command.lower().strip().rstrip(" .!?")

            # Switch back to voice mode.
            if normalized in (
                "voice",
                "voice mode",
                "switch to voice",
                "switch to voice mode",
                "go to voice mode"
            ):
                pending_action = None

                speak("Returning to voice mode, sir.")

                try:
                    launch_voice_mode()
                    break
                except Exception as exc:
                    print(f"[Mode Switch Error]: {exc}")
                    speak("I couldn't start voice mode, sir.")
                    continue

            # Exit JARVIS entirely.
            if normalized in (
                "exit",
                "quit",
                "shutdown jarvis",
                "shut down jarvis"
            ):
                speak("Powering down systems. Goodbye, sir.")
                break

            # Handle pending confirmations.
            if pending_action is not None:

                if normalized in (
                    "yes",
                    "confirm",
                    "do it",
                    "proceed"
                ):
                    result = confirm_action(pending_action)
                    pending_action = None
                    speak(result)
                    continue

                elif normalized in (
                    "no",
                    "cancel",
                    "never mind"
                ):
                    pending_action = None
                    speak("Cancelled, sir.")
                    continue

                else:
                    pending_action = None
                    speak(
                        "Confirmation cancelled. "
                        "I'll treat that as a new command."
                    )

            # List available tools.
            if is_tool_list_request(command):
                speak(list_available_tools())
                continue

            # Check desktop actions.
            action_result = handle_action(command)

            if action_result["handled"]:

                if action_result.get("confirmation_required"):
                    pending_action = action_result["action"]

                speak(action_result["response"])
                continue

            # Check registered tools.
            tool_result = handle_tool_command(command)

            if tool_result["handled"]:
                speak(tool_result["response"])
                continue

            # No tool matched. Ask Ollama.
            reply = ask_ollama(command)
            speak(reply)

    except KeyboardInterrupt:
        print("\nInterrupt received.")

    finally:
        print("\nJarvis text interface offline.")

        try:
            loop.call_soon_threadsafe(loop.stop)
        except RuntimeError:
            pass


if __name__ == "__main__":
    main()
