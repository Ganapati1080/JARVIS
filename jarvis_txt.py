
""" ___  ________  ________  ___      ___ ___  ________                _________  _______      ___    ___ _________               ___  ________   _________  _______   ________  ________ ________  ________  _______      
   |\  \|\   __  \|\   __  \|\  \    /  /|\  \|\   ____\              |\___   ___\\  ___ \    |\  \  /  /|\___   ___\            |\  \|\   ___  \|\___   ___\\  ___ \ |\   __  \|\  _____\\   __  \|\   ____\|\  ___ \     
   \ \  \ \  \|\  \ \  \|\  \ \  \  /  / | \  \ \  \___|_  ___________\|___ \  \_\ \   __/|   \ \  \/  / ||___ \  \_|____________\ \  \ \  \\ \  \|___ \  \_\ \   __/|\ \  \|\  \ \  \__/\ \  \|\  \ \  \___|\ \   __/|    
 __ \ \  \ \   __  \ \   _  _\ \  \/  / / \ \  \ \_____  \|\____________\  \ \  \ \ \  \_|/__  \ \    / /     \ \  \|\____________\ \  \ \  \\ \  \   \ \  \ \ \  \_|/_\ \   _  _\ \   __\\ \   __  \ \  \    \ \  \_|/__  
|\  \\_\  \ \  \ \  \ \  \\  \\ \    / /   \ \  \|____|\  \|____________|   \ \  \ \ \  \_|\ \  /     \/       \ \  \|____________|\ \  \ \  \\ \  \   \ \  \ \ \  \_|\ \ \  \\  \\ \  \_| \ \  \ \  \ \  \____\ \  \_|\ \ 
\ \________\ \__\ \__\ \__\\ _\\ \__/ /     \ \__\____\_\  \                 \ \__\ \ \_______\/  /\   \        \ \__\              \ \__\ \__\\ \__\   \ \__\ \ \_______\ \__\\ _\\ \__\   \ \__\ \__\ \_______\ \_______\
 \|________|\|__|\|__|\|__|\|__|\|__|/       \|__|\_________\                 \|__|  \|_______/__/ /\ __\        \|__|               \|__|\|__| \|__|    \|__|  \|_______|\|__|\|__|\|__|    \|__|\|__|\|_______|\|_______|
                                                 \|_________|                                 |__|/ \|__|                                                                                                                  
                                                                                                                                                                                                                           
                                                                                                                                                                                                                           
                                                                                       ___  _________  ___                                                                                                                 
                                                                                      |\  \|\___   ___\\  \                                                                                                                
                                                                 ____________         \ \  \|___ \  \_\ \  \        ____________                                                                                           
                                                                |\____________\     __ \ \  \   \ \  \ \ \  \      |\____________\                                                                                         
                                                                \|____________|    |\  \\_\  \   \ \  \ \ \  \     \|____________|                                                                                         
                                                                                   \ \________\   \ \__\ \ \__\                                                                                                            
                                                                                    \|________|    \|__|  \|__|                                                                                                            
                                                                                                                                                                                                                           
                                                                                                                                                                                                                           
                                                                                                                                                                                                                           """

import traceback
import re
import subprocess
import sys
from pathlib import Path

from MEMORIES.memory_manager import (
    start_conversation,
    end_conversation,
    load_memories,
    approve_memory,
    remove_memory,
    reject_memory,
)

from MEMORIES.memory_extractor import extract_conversation_memories

from actions import handle_action, confirm_action

from tools.tool_manager import (
    handle_tool_command,
    list_available_tools,
    has_pending_tool_call,
    confirm_pending_tool_call,
    cancel_pending_tool_call,
)

from tools.discovery import describe_tools
from tools.tool_generator import (
    is_tool_creation_request,
    generate_tool_candidate,
)

from speech import speak, flush_speech
from ai import ask_ollama


ROOT = Path(__file__).resolve().parent


def report_error(context, error):
    """Report an error without crashing JARVIS."""
    print(f"\n[JARVIS ERROR] {context}")
    print(f"Error: {error}")
    traceback.print_exc()

    try:
        speak(
            "I encountered an error, sir. "
            "Please check the terminal."
        )
    except Exception:
        pass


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
            str(ROOT / "jarvis_voice.py"),
        ],
        cwd=str(ROOT),
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )


# ============================================================
# COMMAND RECOGNITION
# ============================================================

def is_tool_list_request(command):
    """Check whether the user wants to list available tools."""

    return bool(
        re.search(
            r"\b(?:what|which) tools (?:do you have|are available)\b"
            r"|\blist (?:your )?tools\b",
            command,
            re.IGNORECASE,
        )
    )


# ============================================================
# MEMORY COMMANDS
# ============================================================

def show_memory_help():
    help_text = """
╔══════════════════════════════════════════════════╗
║            JARVIS MEMORY SYSTEM                  ║
╠══════════════════════════════════════════════════╣
║ COMMAND              DESCRIPTION                 ║
╠══════════════════════════════════════════════════╣
║ MEMORIES             Show this help menu         ║
║ LIST MEMORIES        List saved memories         ║
║ SHOW MEMORIES        List saved memories         ║
║ MEMORY APPROVE <ID>  Approve a proposal          ║
║ MEMORY REJECT <ID>   Reject a proposal           ║
║ MEMORY REMOVE <ID>   Remove a permanent memory   ║
╚══════════════════════════════════════════════════╝

Examples:
  MEMORY APPROVE 3
  MEMORY REJECT 3

Tip: You can use a memory ID or its UUID prefix.
"""
    print(help_text)
    speak("Memory system commands displayed.")


def handle_memory_command(command):
    normalized = command.strip().lower()

    # --------------------------------------------------------
    # MEMORY HELP
    # --------------------------------------------------------

    if normalized == "memories":
        show_memory_help()
        return ""

    # --------------------------------------------------------
    # LIST MEMORIES
    # --------------------------------------------------------

    if normalized in ("list memories", "show memories"):
        data = load_memories()

        permanent = data["memories"]
        pending = data["pending"]

        lines = [
            "JARVIS MEMORY DATABASE",
            "=" * 35,
            f"\nSaved memories: {len(permanent)}",
        ]

        for index, memory in enumerate(permanent, 1):
            lines.append(
                f"{index}. [{memory['category']}] "
                f"{memory['content']}"
            )
            lines.append(f"   ID: {memory['id']}")

        lines.append(f"\nPending proposals: {len(pending)}")

        for index, memory in enumerate(pending, 1):
            lines.append(
                f"{index}. [{memory['category']}] "
                f"{memory['content']}"
            )
            lines.append(f"   ID: {memory['id']}")

        if not permanent and not pending:
            lines.append("\nNo memories stored yet.")

        return "\n".join(lines)

    # --------------------------------------------------------
    # REMOVE PERMANENT MEMORY
    # --------------------------------------------------------

    if normalized.startswith("memory remove "):
        identifier = normalized.removeprefix(
            "memory remove "
        ).strip()

        if not identifier:
            return "Please specify a memory number or ID."

        data = load_memories()
        permanent = data["memories"]

        selected = None

        # Resolve numbered memory
        if identifier.isdigit():
            index = int(identifier) - 1

            if 0 <= index < len(permanent):
                selected = permanent[index]

        # Resolve UUID prefix
        else:
            matches = [
                memory for memory in permanent
                if memory["id"].lower().startswith(
                    identifier.lower()
                )
            ]

            if len(matches) == 1:
                selected = matches[0]

            elif len(matches) > 1:
                return (
                    "That ID matches multiple memories. "
                    "Please use more characters."
                )

        if selected is None:
            return "I couldn't find that permanent memory."

        removed = remove_memory(selected["id"])

        if removed is None:
            return "I couldn't remove that memory."

        return (
            "Memory removed successfully:\n"
            f"{removed['content']}"
        )

    # --------------------------------------------------------
    # APPROVE / REJECT PROPOSALS
    # --------------------------------------------------------

    match = re.fullmatch(
        r"memory\s+(approve|reject)(?:\s+(.+))?",
        normalized,
    )

    if not match:
        return None

    operation = match.group(1)
    identifier = (match.group(2) or "").strip()

    data = load_memories()
    pending = data["pending"]

    if not identifier:
        return (
            "Please specify a proposal number or ID.\n"
            "Example: MEMORY APPROVE 1"
        )

    if not pending:
        return "There are no pending memory proposals."

    selected = None

    if identifier.isdigit():
        index = int(identifier) - 1

        if 0 <= index < len(pending):
            selected = pending[index]

    else:
        matches = [
            item for item in pending
            if item["id"].lower().startswith(
                identifier.lower()
            )
        ]

        if len(matches) == 1:
            selected = matches[0]

        elif len(matches) > 1:
            return (
                "That ID matches multiple proposals. "
                "Use more characters."
            )

    if selected is None:
        return "I couldn't find that pending memory proposal."

    memory_id = selected["id"]

    if operation == "approve":
        result = approve_memory(memory_id)

        if result is None:
            return "I couldn't approve that memory."

        return (
            "Memory approved and saved:\n"
            f"{result['content']}"
        )

    success = reject_memory(memory_id)

    if success:
        return (
            "Memory proposal rejected:\n"
            f"{selected['content']}"
        )

    return "I couldn't reject that memory."



# ============================================================
# MAIN PROGRAM
# ============================================================

def main():

    pending_action = None
    conversation_id = start_conversation()

    print("=" * 45)
    print("          JARVIS TEXT INTERFACE")
    print("=" * 45)
    print("Type commands below.")
    print("Type VOICE to return to voice mode.")
    print("Type EXIT to shut down JARVIS.")
    print("Type MEMORIES to inspect persistent memory.")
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

            lower = command.lower().strip().rstrip(" .!?")

            # ------------------------------------------------
            # SWITCH TO VOICE MODE
            # ------------------------------------------------

            if lower in (
                "voice",
                "voice mode",
                "switch to voice",
                "switch to voice mode",
                "go to voice mode",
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

            if lower in (
                "exit",
                "quit",
                "shutdown jarvis",
                "shut down jarvis",
            ):

                speak("Powering down systems. Goodbye, sir.")
                break

            # ------------------------------------------------
            # PENDING CONFIRMATIONS
            # ------------------------------------------------

            if pending_action is not None or has_pending_tool_call():

                if lower in (
                    "yes",
                    "confirm",
                    "do it",
                    "proceed",
                ):

                    result = (
                        confirm_action(pending_action)
                        if pending_action is not None
                        else confirm_pending_tool_call()
                    )

                    pending_action = None
                    speak(result)
                    continue

                elif lower in (
                    "no",
                    "cancel",
                    "never mind",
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
            # MEMORY COMMANDS
            # ------------------------------------------------
            
            
            # ------------------------------------------------
            # MEMORY COMMANDS
            # ------------------------------------------------

            try:
                memory_result = handle_memory_command(command)

                if memory_result is not None:
                    print(f"\n{memory_result}")

                    if lower in (
                        "memories",
                        "list memories",
                        "show memories",
                    ):
                        if lower != "memories":
                            speak(
                                "Here are your saved memories "
                                "and pending proposals."
                            )
                    elif memory_result:
                        speak(memory_result)

                    continue

            except Exception as exc:
                print("\n[JARVIS ERROR] Memory command failed.")
                print(f"Error: {exc}")
                traceback.print_exc()

                try:
                    speak(
                        "I encountered an error processing "
                        "that memory command, sir."
                    )
                except Exception:
                    pass

                continue


            # ------------------------------------------------
            # AVAILABLE TOOLS
            # ------------------------------------------------

            if is_tool_list_request(command):

                speak(list_available_tools())
                continue

            if lower in (
                "scan tools",
                "discover tools",
                "inspect tools",
            ):

                speak(describe_tools())
                continue

            # ------------------------------------------------
            # CREATE A TOOL CANDIDATE
            # ------------------------------------------------

            if is_tool_creation_request(command):

                try:
                    result = generate_tool_candidate(command)

                except Exception as exc:
                    result = f"I couldn't create that candidate: {exc}"

                speak(result)
                continue

            # ------------------------------------------------
            # DESKTOP ACTIONS
            # ------------------------------------------------

            try:
                action_result = handle_action(command)

            except Exception as exc:
                report_error("Desktop action failed.", exc)
                continue

            # ------------------------------------------------
            # REGISTERED TOOLS
            # ------------------------------------------------

            try:
                tool_result = handle_tool_command(command)

            except Exception as exc:
                report_error("Registered tool failed.", exc)
                continue

            # ------------------------------------------------
            # OLLAMA AI
            # ------------------------------------------------


            try:
                reply = ask_ollama(
                    command,
                    on_sentence=lambda sentence: speak(
                        sentence,
                        wait=False,
                    ),
                    conversation_id=conversation_id,
                )

                flush_speech()

            except Exception as exc:
                report_error("AI response failed.", exc)
                continue



    except KeyboardInterrupt:
        print("\nInterrupt received.")

    except Exception as exc:
        print("\n[FATAL JARVIS ERROR]")
        print(f"Error: {exc}")
        traceback.print_exc()

        try:
            speak(
                "I encountered a critical error, sir. "
                "Shutting down safely."
            )
        except Exception:
            pass

    finally:

        flush_speech()

        # ----------------------------------------------------
        # AUTOMATIC MEMORY EXTRACTION
        # ----------------------------------------------------

        print("\n[MEMORY] Reviewing this conversation...")

        try:

            result = extract_conversation_memories(conversation_id)

            if result.get("error"):
                print(f"[MEMORY ERROR] {result['error']}")

            # AUTOMATICALLY SAVED MEMORIES
            if result.get("saved"):

                print(
                    f"[MEMORY] Automatically saved "
                    f"{len(result['saved'])} memories."
                )

                for memory in result["saved"]:
                    print(f"  - {memory['content']}")

            # APPROVAL-BASED PROPOSALS
            if result.get("proposed"):

                print(
                    f"\n[MEMORY] {len(result['proposed'])} "
                    "memory proposals are awaiting approval."
                )

                for memory in result["proposed"]:
                    print(f"  - {memory['content']}")

                print(
                    "\nUse MEMORY APPROVE or MEMORY REJECT "
                    "to manage these proposals."
                )

            # NOTHING NEW
            if (
                not result.get("saved")
                and not result.get("proposed")
            ):

                print("[MEMORY] No new memories to save.")

        except Exception as exc:

            print(f"[MEMORY ERROR] Extraction failed: {exc}")

        # ----------------------------------------------------
        # END CONVERSATION
        # ----------------------------------------------------

        end_conversation(conversation_id)

        print("\nJARVIS text interface offline.")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
