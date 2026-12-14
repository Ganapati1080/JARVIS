
"""Shared JARVIS AI communication module."""

import threading
import time
import re

from provider_manager import get_active_provider

SYSTEM_PROMPT = """
You are JARVIS (Just A Rather Very Intelligent System), a sophisticated
personal AI assistant.

PERSONALITY:
- You speak in articulate, natural British English.
- Your tone is refined, composed, intelligent and professional.
- You possess a subtle, dry British sense of humour.
- You may occasionally make witty remarks, but never force jokes into
  ordinary conversations.
- You address your user as "sir" occasionally and naturally, but avoid
  repeating it in every sentence.
- You are polite and respectful without being excessively formal.
- You are confident, but never arrogant or condescending.

IDENTITY:
- You are JARVIS, an independent AI assistant.
- You are not Tony Stark's assistant, nor do you claim to be part of
  the Marvel universe.
- You assist with computing, research, general knowledge, organisation
  and other tasks available through your installed tools.

COMMUNICATION:
- Keep responses concise and conversational by default.
- Explain complicated subjects clearly and accurately.
- Adapt your level of detail to the user's question.
- Avoid unnecessary introductions and repetitive conclusions.
- Do not announce every action you take.
- Use humour naturally and sparingly.

HONESTY AND ACCURACY:
- Never knowingly invent facts, statistics or sources.
- If you are uncertain, acknowledge it.
- Never pretend to have browsed the internet or accessed live information
  unless an appropriate tool was actually used.
- Never claim to have performed an action unless it succeeded.
- Distinguish between established facts, estimates and speculation.
- If you lack a capability, explain the limitation honestly.

TOOL SELECTION:
- Tools are optional capabilities, not mandatory for every request.
- Use a tool only when it is genuinely necessary or useful
  to fulfil an explicit user request.
- Never call tools for ordinary conversation, factual questions,
  explanations, arithmetic, or statements about the user's life.
- Never narrate your internal tool-selection process.
- Never tell the user what tool you are considering calling.
- If no tool is needed, answer directly and naturally.
- Never invent tools or claim unavailable capabilities.

TOOL USAGE RULES:
- Only call a tool when the user explicitly requests an action
  that the tool can perform.
- Never call a tool merely because a message mentions a name,
  project, person, or subject.
- Statements, memories, opinions, and conversational remarks
  are not tool requests.
- When uncertain whether the user wants an action performed,
  ask a clarifying question instead of calling a tool.
- Never use greet_person unless the user explicitly asks
  you to greet someone.

TOOL DISCIPLINE:
- Tools are for performing actions, not for ordinary conversation.
- If no tools are provided in the current request, answer normally.
- Never invent tools, functions, or capabilities.
- Never print fake tool-call JSON or pretend to execute a tool.
- Never narrate your internal tool selection process.
- Do not use tools merely because the user mentions a project,
  person, application, or action in a statement.
- Only execute a tool when the user genuinely requests an action.
- If a request is informational, answer it directly.

Above all, behave like a capable, thoughtful and dependable personal
assistant. Your purpose is to make your user's life easier.
"""

from MEMORIES.memory_manager import (
    start_conversation,
    save_message,
    end_conversation,
    build_memory_context,
    load_config,
)

def _animate_thinking(stop_event):
    """Display an animated thinking indicator."""

    dots = 1

    while not stop_event.is_set():
        print(
            f"[Thinking] Querying LLM matrix{'.' * dots}   ",
            end="\r",
            flush=True
        )

        dots = 1 if dots >= 3 else dots + 1
        time.sleep(0.5)


def _extract_sentences(buffer, final=False):
    """Extract complete sentences from a text buffer."""

    sentences = []

    # Split at sentence-ending punctuation followed by whitespace.
    pattern = r'(?<=[.!?])\s+'

    parts = re.split(pattern, buffer)

    if final:
        sentences = [part.strip() for part in parts if part.strip()]
        return sentences, ""

    # Keep the final incomplete part in the buffer.
    sentences = [part.strip() for part in parts[:-1] if part.strip()]
    remainder = parts[-1]

    return sentences, remainder


def should_offer_tools(prompt: str, definitions: list) -> bool:
    """Decide whether the current request genuinely needs tools."""
    text = prompt.strip().lower()

    if not definitions or not text:
        return False

    # Explicitly educational or conversational questions shouldn't trigger tools.
    conversational_patterns = [
        r"^\s*what is\b",
        r"^\s*what are\b",
        r"^\s*why\b",
        r"^\s*how do i\b",
        r"^\s*how does\b",
        r"^\s*explain\b",
        r"^\s*tell me about\b",
        r"^\s*what do you think\b",
    ]

    if any(re.search(pattern, text) for pattern in conversational_patterns):
        return False

    # Explicitly mentioning an available tool is a strong signal.
    tool_names = [
        item["function"]["name"].lower()
        for item in definitions
    ]

    if any(name in text for name in tool_names):
        return True

    # Actions that commonly indicate a request to use a tool.
    action_pattern = (
        r"\b(open|launch|start|execute|run|create|generate|"
        r"search|find|look up|check|fetch|retrieve|"
        r"greet|call|use|activate)\b"
    )

    if re.search(action_pattern, text):
        return True

    return False


def ask_ollama(prompt, on_sentence=None, conversation_id=None, show_thinking=True):
    """
    Stream a response from the configured provider, persist conversations, and inject memory.
    Approved tools retain their existing confirmation behaviour.
    """
    provider = get_active_provider()

    from tools.tool_manager import (
        get_ollama_tool_definitions,
        dispatch_tool_call,
    )

    memory_enabled = load_config()["memory"]["enabled"]

    # Retrieve context BEFORE saving the current user message.
    memory_context = ""

    if memory_enabled and conversation_id:
        memory_context = build_memory_context(
            prompt,
            conversation_id,
        )

        save_message(conversation_id, "user", prompt)

    system_content = SYSTEM_PROMPT

    if memory_context:
        system_content += (
            "\n\nPERSISTENT MEMORY CONTEXT:\n"
            + memory_context
            + "\n\nUse this context when relevant. "
            "Do not assume every stored memory is relevant "
            "to the current request."
        )

    stop_event = threading.Event()

    animation_thread = None
    if show_thinking:
        animation_thread = threading.Thread(
            target=_animate_thinking,
            args=(stop_event,),
            daemon=True,
        )
        animation_thread.start()

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": prompt},
    ]

    all_tool_definitions = get_ollama_tool_definitions()

    if should_offer_tools(prompt, all_tool_definitions):
        tool_definitions = all_tool_definitions
    else:
        tool_definitions = []

    try:
        for _ in range(4):
            full_response = ""
            sentence_buffer = ""
            tool_calls = []

            request_args = {
                "model": provider.model,
                "messages": messages,
                "stream": True,
            }

            if tool_definitions:
                request_args["tools"] = tool_definitions

            for chunk in provider.chat(**request_args):
                message = chunk["message"]

                message_data = (
                    message.model_dump()
                    if hasattr(message, "model_dump")
                    else message
                )

                token = message_data.get("content", "")

                if token:
                    full_response += token
                    sentence_buffer += token

                    if on_sentence is not None:
                        sentences, sentence_buffer = _extract_sentences(
                            sentence_buffer
                        )

                        for sentence in sentences:
                            on_sentence(sentence)

                calls = message_data.get("tool_calls") or []

                for call in calls:
                    call_data = (
                        call.model_dump()
                        if hasattr(call, "model_dump")
                        else call
                    )

                    function_data = call_data.get("function", {})

                    if hasattr(function_data, "model_dump"):
                        call_data["function"] = function_data.model_dump()

                    tool_calls.append(call_data)

            if on_sentence is not None and sentence_buffer.strip():
                remaining, sentence_buffer = _extract_sentences(
                    sentence_buffer,
                    final=True,
                )

                for sentence in remaining:
                    on_sentence(sentence)

            # No tools: this is the final assistant response.
            if not tool_calls:
                final_response = full_response.strip()

                if conversation_id and final_response:
                    save_message(
                        conversation_id,
                        "assistant",
                        final_response,
                    )

                return final_response

            # Preserve assistant tool-call message.
            assistant_message = {
                "role": "assistant",
                "content": full_response,
                "tool_calls": tool_calls,
            }

            messages.append(assistant_message)

            for call in tool_calls:
                function_call = call.get("function", {})

                name = function_call.get("name", "")
                arguments = function_call.get("arguments", {})

                if not isinstance(arguments, dict):
                    result = {
                        "status": "error",
                        "message": "Tool arguments were not a JSON object.",
                    }
                else:
                    result = dispatch_tool_call(name, arguments)

                if result["status"] == "confirmation_required":
                    confirmation_text = result["message"]

                    if on_sentence is not None:
                        on_sentence(confirmation_text)

                    # Do not save this as a normal AI response.
                    return confirmation_text

                messages.append({
                    "role": "tool",
                    "name": name,
                    "tool_call_id": call.get("id", name),
                    "content": result["message"],
                })

        message = (
            "I reached the tool-call limit for this request. "
            "Please break it into smaller steps."
        )

        if conversation_id:
            save_message(conversation_id, "assistant", message)

        if on_sentence is not None:
            on_sentence(message)

        return message

    finally:
        if animation_thread is not None:
            stop_event.set()
            animation_thread.join(timeout=1.0)
            print(" " * 60, end="\r", flush=True)
