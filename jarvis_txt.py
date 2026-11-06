
"""JARVIS text interface."""

import re
import subprocess
import sys
from pathlib import Path

from actions import handle_action, confirm_action

from tools.tool_manager import (
    handle_tool_command,
    list_available_tools,
    has_pending_tool_call,
    confirm_pending_tool_call,
    cancel_pending_tool_call,
)
from tools.discovery import describe_tools
from tools.tool_generator import is_tool_creation_request, generate_tool_candidate

from speech import speak, flush_speech
from ai import ask_ollama


ROOT = Path(__file__).resolve().parent


# ============================================================
# MODE SWITCHING
# ============================================================

def launch_voice_mode():
    """Launch voice mode in a new console."""

    python_path = Path(sys.executable)

    if python_path.name.lower() == "pythonw.exe":
        python_path = python_path.with_name("python.exe")

    if not python_path.is_file():
        raise FileNotFoundError("Could not locate python.exe.")

    subprocess.Popen(
        [
            str(python_path),
            str(ROOT / "jarvis_voice.py")
        ],
        cwd=str(ROOT),
        creationflags=subprocess.CREATE_NEW_CONSOLE
    )


# ============================================================
# COMMAND RECOGNITION
# ============================================================

def is_tool_list_request(command):
    """Check whether the user wants to list available tools."""

    return bool(re.search(
        r"\b(?:what|which) tools (?:do you have|are available)\b"
        r"|\blist (?:your )?tools\b",
        command,
        re.IGNORECASE
    ))


# ============================================================
# MAIN PROGRAM
# ============================================================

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

            # ------------------------------------------------
            # SWITCH TO VOICE MODE
            # ------------------------------------------------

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

            # ------------------------------------------------
            # EXIT
            # ------------------------------------------------

            if normalized in (
                "exit",
                "quit",
                "shutdown jarvis",
                "shut down jarvis"
            ):
                speak("Powering down systems. Goodbye, sir.")
                break

            # ------------------------------------------------
            # PENDING CONFIRMATIONS
            # ------------------------------------------------

            if pending_action is not None or has_pending_tool_call():

                if normalized in (
                    "yes",
                    "confirm",
                    "do it",
                    "proceed"
                ):
                    result = (confirm_action(pending_action) if pending_action is not None
                              else confirm_pending_tool_call())
                    pending_action = None
                    speak(result)
                    continue

                elif normalized in (
                    "no",
                    "cancel",
                    "never mind"
                ):
                    pending_action = None
                    cancel_pending_tool_call()
                    speak("Cancelled, sir.")
                    continue

                else:
                    pending_action = None
                    cancel_pending_tool_call()

                    speak(
                        "Confirmation cancelled. "
                        "I'll treat that as a new command."
                    )

            # ------------------------------------------------
            # AVAILABLE TOOLS
            # ------------------------------------------------

            if is_tool_list_request(command):
                speak(list_available_tools())
                continue

            if normalized in ("scan tools", "discover tools", "inspect tools"):
                speak(describe_tools())
                continue

            # ------------------------------------------------
            # CREATE A TOOL CANDIDATE
            if is_tool_creation_request(command):
                try:
                    result = generate_tool_candidate(command)
                except Exception as exc:
                    result = f"I couldn't create that candidate: {exc}"
                speak(result)
                continue

            # DESKTOP ACTIONS
            # ------------------------------------------------

            action_result = handle_action(command)

            if action_result["handled"]:

                if action_result.get("confirmation_required"):
                    pending_action = action_result["action"]

                speak(action_result["response"])
                continue

            # ------------------------------------------------
            # REGISTERED TOOLS
            # ------------------------------------------------

            tool_result = handle_tool_command(command)

            if tool_result["handled"]:
                speak(tool_result["response"])
                continue

            # ------------------------------------------------
            # OLLAMA AI
            # ------------------------------------------------

            reply = ask_ollama(
                    command,
                    on_sentence=lambda sentence: speak(sentence, wait=False)
                    )
            flush_speech()

    except KeyboardInterrupt:
        print("\nInterrupt received.")

    finally:
        flush_speech()
        print("\nJARVIS text interface offline.")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
