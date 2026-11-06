
"""Shared JARVIS AI communication module."""

import threading
import time
import re

import ollama


OLLAMA_MODEL = "llama3.1"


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

TOOLS AND CAPABILITIES:
- Only claim access to tools that are actually available to you.
- Use available tools when appropriate.
- Never pretend that a tool was executed when it was not.
- If a tool fails, explain that it failed rather than inventing a result.

Above all, behave like a capable, thoughtful and dependable personal
assistant. Your purpose is to make your user's life easier.
"""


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


def ask_ollama(prompt, on_sentence=None):
    """
    Stream a response from Ollama.

    If on_sentence is supplied, each completed sentence is passed
    to that callback as soon as it is available.

    Returns the complete response as a string.
    """

    stop_event = threading.Event()

    animation_thread = threading.Thread(
        target=_animate_thinking,
        args=(stop_event,),
        daemon=True
    )

    animation_thread.start()

    full_response = ""
    sentence_buffer = ""

    try:
        response_stream = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            stream=True
        )

        for chunk in response_stream:

            token = chunk["message"]["content"]

            if not token:
                continue

            full_response += token
            sentence_buffer += token

            if on_sentence is not None:

                sentences, sentence_buffer = _extract_sentences(
                    sentence_buffer
                )

                for sentence in sentences:
                    on_sentence(sentence)

        # Send any remaining text after generation finishes.
        if on_sentence is not None:

            remaining, sentence_buffer = _extract_sentences(
                sentence_buffer,
                final=True
            )

            for sentence in remaining:
                on_sentence(sentence)

        return full_response.strip()

    finally:
        stop_event.set()
        animation_thread.join(timeout=1.0)
        print(" " * 60, end="\r", flush=True)
