
"""
    ___  ________  ________  ___      ___ ___  ________                 ________  ________  ________  _______      
   |\  \|\   __  \|\   __  \|\  \    /  /|\  \|\   ____\               |\   ____\|\   __  \|\   __  \|\  ___ \     
   \ \  \ \  \|\  \ \  \|\  \ \  \  /  / | \  \ \  \___|_  ____________\ \  \___|\ \  \|\  \ \  \|\  \ \   __/|    
 __ \ \  \ \   __  \ \   _  _\ \  \/  / / \ \  \ \_____  \|\____________\ \  \    \ \  \\\  \ \   _  _\ \  \_|/__  
|\  \\_\  \ \  \ \  \ \  \\  \\ \    / /   \ \  \|____|\  \|____________|\ \  \____\ \  \\\  \ \  \\  \\ \  \_|\ \ 
\ \________\ \__\ \__\ \__\\ _\\ \__/ /     \ \__\____\_\  \              \ \_______\ \_______\ \__\\ _\\ \_______\
 \|________|\|__|\|__|\|__|\|__|\|__|/       \|__|\_________\              \|_______|\|_______|\|__|\|__|\|_______|
                                                 \|_________|                                                      

-----------
Reusable assistant engine for JARVIS.

Can be imported by:
    jarvis_txt.py
    jarvis_voice.py
    other Python scripts
"""

import re
import traceback
from typing import Any

from ai import ask_ollama
from speech import speak, flush_speech

from MEMORIES.memory_manager import (
    start_conversation,
    end_conversation,
    load_memories,
    approve_memory,
    reject_memory,
    remove_memory,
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


class JARVIS:
    """Reusable JARVIS assistant instance."""

    def __init__(self, auto_memory=True):
        self.conversation_id = start_conversation()
        self.pending_action = None
        self.auto_memory = auto_memory
        self.closed = False

    # ========================================================
    # ERROR HANDLING
    # ========================================================

    def report_error(self, context, error):
        """Print an error and return a user-friendly message."""

        print(f"\n[JARVIS ERROR] {context}")
        print(f"Error: {error}")
        traceback.print_exc()

        message = (
            f"I encountered an error while {context}. "
            "Please check the terminal."
        )

        try:
            self.say(message)
        except Exception:
            pass

        return message

    def safe_execute(self, function, *args, context="executing command", **kwargs):
        """Execute a function without allowing exceptions to escape."""

        try:
            return function(*args, **kwargs)

        except Exception as error:
            return self.report_error(context, error)

    # ========================================================
    # AI
    # ========================================================

    def ask(self, prompt, speak_response=False, on_sentence=None, show_thinking=True):
        """Ask Ollama and return its response."""

        if self.closed:
            raise RuntimeError("JARVIS has already been shut down.")

        try:
            response = ask_ollama(
                prompt,
                on_sentence=lambda sentence: (
                    on_sentence(sentence) if on_sentence else None,
                    self.say(sentence, wait=False) if speak_response else None,
                ),
                conversation_id=self.conversation_id,
                show_thinking=show_thinking,
            )

            if speak_response:
                flush_speech()
            return response

        except Exception as error:
            return self.report_error("generating an AI response", error)

    # ========================================================
    # SPEECH
    # ========================================================

    def say(self, text, wait=True):
        """Speak text using the existing speech engine."""

        if self.closed:
            return

        speak(str(text), wait=wait)

    def flush(self):
        """Wait for queued speech to finish."""

        flush_speech()

    # ========================================================
    # MEMORIES
    # ========================================================

    def get_memories(self):
        """Return the permanent memories and pending proposals."""

        data = load_memories()

        return {
            "memories": data["memories"],
            "pending": data["pending"],
        }

    def remove_memory(self, identifier):
        """Remove a permanent memory by ID, UUID prefix, or number."""

        data = load_memories()
        memories = data["memories"]

        selected = None

        if str(identifier).isdigit():
            index = int(identifier) - 1

            if 0 <= index < len(memories):
                selected = memories[index]

        else:
            matches = [
                item for item in memories
                if item["id"].lower().startswith(
                    str(identifier).lower()
                )
            ]

            if len(matches) == 1:
                selected = matches[0]

            elif len(matches) > 1:
                raise ValueError("Memory ID prefix is ambiguous.")

        if selected is None:
            return None

        return remove_memory(selected["id"])

    # ========================================================
    # MEMORY COMMANDS
    # ========================================================

    def memory_command(self, command):
        """Process memory-related commands."""

        command = command.strip().lower()

        if command == "memories":
            return (
                "Memory commands:\n"
                "LIST MEMORIES\n"
                "SHOW MEMORIES\n"
                "MEMORY APPROVE <ID>\n"
                "MEMORY REJECT <ID>\n"
                "MEMORY REMOVE <ID>"
            )

        if command in ("list memories", "show memories"):
            data = self.get_memories()

            lines = [
                "JARVIS MEMORY DATABASE",
                "=" * 35,
                f"\nSaved memories: {len(data['memories'])}",
            ]

            for index, memory in enumerate(data["memories"], 1):
                lines.append(
                    f"{index}. [{memory['category']}] "
                    f"{memory['content']}"
                )
                lines.append(f"   ID: {memory['id']}")

            lines.append(
                f"\nPending proposals: {len(data['pending'])}"
            )

            for index, memory in enumerate(data["pending"], 1):
                lines.append(
                    f"{index}. [{memory['category']}] "
                    f"{memory['content']}"
                )
                lines.append(f"   ID: {memory['id']}")

            return "\n".join(lines)

        if command.startswith("memory remove "):
            identifier = command.removeprefix(
                "memory remove "
            ).strip()

            removed = self.remove_memory(identifier)

            if removed is None:
                return "I couldn't find that permanent memory."

            return f"Memory removed: {removed['content']}"

        match = re.fullmatch(
            r"memory\s+(approve|reject)(?:\s+(.+))?",
            command,
        )

        if not match:
            return None

        operation = match.group(1)
        identifier = (match.group(2) or "").strip()

        if not identifier:
            return "Please specify a proposal number or ID."

        data = load_memories()
        pending = data["pending"]

        selected = None

        if identifier.isdigit():
            index = int(identifier) - 1

            if 0 <= index < len(pending):
                selected = pending[index]

        else:
            matches = [
                item for item in pending
                if item["id"].lower().startswith(identifier)
            ]

            if len(matches) == 1:
                selected = matches[0]

            elif len(matches) > 1:
                return "That proposal ID is ambiguous."

        if selected is None:
            return "I couldn't find that proposal."

        memory_id = selected["id"]

        if operation == "approve":
            result = approve_memory(memory_id)

            if result is None:
                return "I couldn't approve that memory."

            return f"Memory approved: {result['content']}"

        if reject_memory(memory_id):
            return f"Memory rejected: {selected['content']}"

        return "I couldn't reject that proposal."

    # ========================================================
    # COMMAND PROCESSING
    # ========================================================

    def process_command(self, command, speak_response=False, on_sentence=None, show_thinking=True):
        """Process a command and optionally speak non-AI command responses."""

        if self.closed:
            return "JARVIS has already been shut down."

        command = command.strip()

        if not command:
            return ""

        lower = command.lower().strip().rstrip(" .!?")

        def respond(response):
            if speak_response and response:
                self.say(response)
            return response

        try:
            # MEMORY COMMANDS
            memory_result = self.memory_command(command)

            if memory_result is not None:
                return respond(memory_result)

            # TOOL LIST
            if re.search(
                r"\b(?:what|which) tools (?:do you have|are available)\b"
                r"|\blist (?:your )?tools\b",
                command,
                re.IGNORECASE,
            ):
                return respond(list_available_tools())

            # TOOL DISCOVERY
            if lower in (
                "scan tools",
                "discover tools",
                "inspect tools",
            ):
                return respond(describe_tools())

            # TOOL GENERATION
            if is_tool_creation_request(command):
                return respond(generate_tool_candidate(command))

            # PENDING CONFIRMATIONS
            if self.pending_action is not None or has_pending_tool_call():

                if lower in ("yes", "confirm", "do it", "proceed"):
                    result = (
                        confirm_action(self.pending_action)
                        if self.pending_action is not None
                        else confirm_pending_tool_call()
                    )

                    self.pending_action = None
                    return respond(result)

                if lower in ("no", "cancel", "never mind"):
                    self.pending_action = None
                    cancel_pending_tool_call()
                    return respond("Cancelled.")

                self.pending_action = None
                cancel_pending_tool_call()

            # DESKTOP ACTIONS
            action_result = handle_action(command)

            if action_result["handled"]:

                if action_result.get("confirmation_required"):
                    self.pending_action = action_result["action"]

                return respond(action_result["response"])

            # REGISTERED TOOLS
            tool_result = handle_tool_command(command)

            if tool_result["handled"]:
                return respond(tool_result["response"])

            # AI FALLBACK
            return self.ask(
                command,
                speak_response=speak_response,
                on_sentence=on_sentence,
                show_thinking=show_thinking,
            )

        except Exception as error:
            return self.report_error("processing your command", error)

    # ========================================================
    # SHUTDOWN
    # ========================================================

    def shutdown(self):
        """Flush speech and close the conversation cleanly."""

        if self.closed:
            return

        try:
            flush_speech()

        except Exception as error:
            print(f"[JARVIS ERROR] Speech shutdown failed: {error}")

        if self.auto_memory:

            try:
                print("\n[MEMORY] Reviewing this conversation...")

                result = extract_conversation_memories(
                    self.conversation_id
                )

                if result.get("error"):
                    print(f"[MEMORY ERROR] {result['error']}")

                for memory in result.get("saved", []):
                    print(f"[MEMORY] Saved: {memory['content']}")

                for memory in result.get("proposed", []):
                    print(f"[MEMORY] Proposed: {memory['content']}")

                if not result.get("saved") and not result.get("proposed"):
                    print("[MEMORY] No new memories to save.")

            except Exception as error:
                print(f"[MEMORY ERROR] Extraction failed: {error}")
                traceback.print_exc()

        try:
            end_conversation(self.conversation_id)

        except Exception as error:
            print(f"[JARVIS ERROR] Conversation cleanup failed: {error}")
            traceback.print_exc()

        self.closed = True
        print("\nJARVIS instance offline.")
