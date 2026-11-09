
""" 
    ___  ________  ________  ___      ___ ___  ________                 ___      ___ ________  ___  ________  _______                  ___  ________   _________  _______   ________  ________ ________  ________  _______      
   |\  \|\   __  \|\   __  \|\  \    /  /|\  \|\   ____\               |\  \    /  /|\   __  \|\  \|\   ____\|\  ___ \                |\  \|\   ___  \|\___   ___\\  ___ \ |\   __  \|\  _____\\   __  \|\   ____\|\  ___ \     
   \ \  \ \  \|\  \ \  \|\  \ \  \  /  / | \  \ \  \___|_  ____________\ \  \  /  / | \  \|\  \ \  \ \  \___|\ \   __/|   ____________\ \  \ \  \\ \  \|___ \  \_\ \   __/|\ \  \|\  \ \  \__/\ \  \|\  \ \  \___|\ \   __/|    
 __ \ \  \ \   __  \ \   _  _\ \  \/  / / \ \  \ \_____  \|\____________\ \  \/  / / \ \  \\\  \ \  \ \  \    \ \  \_|/__|\____________\ \  \ \  \\ \  \   \ \  \ \ \  \_|/_\ \   _  _\ \   __\\ \   __  \ \  \    \ \  \_|/__  
|\  \\_\  \ \  \ \  \ \  \\  \\ \    / /   \ \  \|____|\  \|____________|\ \    / /   \ \  \\\  \ \  \ \  \____\ \  \_|\ \|____________|\ \  \ \  \\ \  \   \ \  \ \ \  \_|\ \ \  \\  \\ \  \_| \ \  \ \  \ \  \____\ \  \_|\ \ 
\ \________\ \__\ \__\ \__\\ _\\ \__/ /     \ \__\____\_\  \              \ \__/ /     \ \_______\ \__\ \_______\ \_______\              \ \__\ \__\\ \__\   \ \__\ \ \_______\ \__\\ _\\ \__\   \ \__\ \__\ \_______\ \_______\
 \|________|\|__|\|__|\|__|\|__|\|__|/       \|__|\_________\              \|__|/       \|_______|\|__|\|_______|\|_______|               \|__|\|__| \|__|    \|__|  \|_______|\|__|\|__|\|__|    \|__|\|__|\|_______|\|_______|
                                                 \|_________|                                                                                                                                                                   
                                                                                                                                                                                                                                
                                                                                                                                                                                                                                
                                                                                       ___  ___      ___ ___                                                                                                                    
                                                                                      |\  \|\  \    /  /|\  \                                                                                                                   
                                                                 ____________         \ \  \ \  \  /  / | \  \        ____________                                                                                              
                                                                |\____________\     __ \ \  \ \  \/  / / \ \  \      |\____________\                                                                                            
                                                                \|____________|    |\  \\_\  \ \    / /   \ \  \     \|____________|                                                                                            
                                                                                   \ \________\ \__/ /     \ \__\                                                                                                               
                                                                                    \|________|\|__|/       \|__|                                                                                                               
                                                                                                                                                                                                                                
                                                                                                                                                                                                                                
                                                                                                                                                                                                                                """

import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

from openwakeword.model import Model
from faster_whisper import WhisperModel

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


# ============================================================
# CONFIGURATION
# ============================================================

OLLAMA_MODEL = "llama3.1"

WAKE_WORD = "hey_jarvis"
WAKE_THRESHOLD = 0.5

WHISPER_MODEL = "base"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE = "int8"

SAMPLE_RATE = 16000
WAKE_CHUNK = 1280

COMMAND_MAX_SECONDS = 12
SILENCE_SECONDS = 1.2
SILENCE_RMS = 350

stop_animation = False


# ============================================================
# ANIMATED INDICATOR
# ============================================================

def animate_dots_worker(txt):
    global stop_animation

    dot_count = 1
    clean_txt = txt.rstrip(".")

    while not stop_animation:
        print(
            f"{clean_txt}{'.' * dot_count}   ",
            end="\r",
            flush=True
        )

        dot_count = 1 if dot_count >= 3 else dot_count + 1
        time.sleep(0.5)


def print_animated_dots(txt, task_function, *args, **kwargs):
    global stop_animation

    stop_animation = False

    animation_thread = threading.Thread(
        target=animate_dots_worker,
        args=(txt,),
        daemon=True
    )

    animation_thread.start()

    try:
        result = task_function(*args, **kwargs)

    finally:
        stop_animation = True
        animation_thread.join(timeout=1.0)
        print()

    return result


# ============================================================
# MODE SWITCHING
# ============================================================

def launch_text_mode():
    """Launch the text interface in a new terminal."""

    python_path = Path(sys.executable)

    if python_path.name.lower() == "pythonw.exe":
        python_path = python_path.with_name("python.exe")

    if not python_path.is_file():
        raise FileNotFoundError("Could not locate python.exe.")

    subprocess.Popen(
        [
            str(python_path),
            str(Path(__file__).resolve().parent / "jarvis_txt.py")
        ],
        cwd=str(Path(__file__).resolve().parent),
        creationflags=subprocess.CREATE_NEW_CONSOLE
    )


# ============================================================
# MICROPHONE: WAKE WORD
# ============================================================

def listen_for_wake(wake_model):
    """Listen locally for 'Hey Jarvis'."""

    print("\n[Listening] Say 'Hey Jarvis' to wake me.")

    wake_model.reset()

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
        blocksize=WAKE_CHUNK
    ) as stream:

        while True:
            audio, overflowed = stream.read(WAKE_CHUNK)

            if overflowed:
                print("[Mic] Input overflow; continuing.")

            samples = np.asarray(
                audio[:, 0],
                dtype=np.int16
            )

            scores = wake_model.predict(samples)
            score = float(scores.get(WAKE_WORD, 0.0))

            if score >= WAKE_THRESHOLD:
                wake_model.reset()
                print(f"\n[Wake word detected: {score:.2f}]")
                return


# ============================================================
# MICROPHONE: COMMAND RECORDING
# ============================================================

def record_command():
    """Record a command until silence or the maximum recording time."""

    print("[Listening] Speak your command now...")

    chunks = []
    silence_chunks = 0
    speech_started = False

    max_chunks = int(
        COMMAND_MAX_SECONDS * SAMPLE_RATE / WAKE_CHUNK
    )

    silence_limit = int(
        SILENCE_SECONDS * SAMPLE_RATE / WAKE_CHUNK
    )

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
        blocksize=WAKE_CHUNK
    ) as stream:

        for _ in range(max_chunks):
            audio, overflowed = stream.read(WAKE_CHUNK)

            samples = np.asarray(
                audio[:, 0],
                dtype=np.int16
            )

            chunks.append(samples)

            rms = float(
                np.sqrt(
                    np.mean(samples.astype(np.float32) ** 2)
                )
            )

            if rms >= SILENCE_RMS:
                speech_started = True
                silence_chunks = 0

            elif speech_started:
                silence_chunks += 1

                if silence_chunks >= silence_limit:
                    break

    if not speech_started:
        return np.array([], dtype=np.float32)

    audio_int16 = np.concatenate(chunks)

    return audio_int16.astype(np.float32) / 32768.0


# ============================================================
# SPEECH TRANSCRIPTION
# ============================================================

def transcribe_command(whisper, audio):
    """Convert recorded audio into text."""

    if audio.size == 0:
        return ""

    segments, info = whisper.transcribe(
        audio,
        language="en",
        vad_filter=True,
        beam_size=5
    )

    return " ".join(
        segment.text.strip()
        for segment in segments
    ).strip()


# ============================================================
# MAIN PROGRAM
# ============================================================

def main():
    print_animated_dots(
        "Calibrating vocal matrix channels...",
        lambda: time.sleep(1.0)
    )

    print("[Startup] Loading wake-word model...")

    wake_model = Model(
        wakeword_models=[WAKE_WORD],
        inference_framework="onnx"
    )

    print(f"[Startup] Loading Whisper '{WHISPER_MODEL}' model...")

    whisper = WhisperModel(
        WHISPER_MODEL,
        device=WHISPER_DEVICE,
        compute_type=WHISPER_COMPUTE
    )

    speak(
        "Jarvis systems online and fully operational, sir. "
        "Say Hey Jarvis when you need me."
    )

    pending_action = None

    while True:
        try:
            listen_for_wake(wake_model)

            # Stop wake listening before speaking or recording.
            speak("Yes, sir?")

            audio = record_command()
            command = transcribe_command(whisper, audio)

            if not command:
                speak("I didn't catch that, sir.")
                continue

            print(f"\nYou: {command}")

            normalized = command.lower().strip()

            # ------------------------------------------------
            # EXIT
            # ------------------------------------------------

            if normalized in (
                "exit",
                "go to sleep",
                "shut down jarvis"
            ):
                speak("Powering down systems. Goodbye, sir.")
                break

            # ------------------------------------------------
            # SWITCH TO TEXT MODE
            # ------------------------------------------------

            if re.search(
                r"\b(?:switch|change|go|move)\s+"
                r"(?:over\s+)?to\s+text(?:\s+mode)?\b",
                normalized
            ) or normalized in ("text", "text mode"):

                speak(
                    "Switching to text mode, sir. "
                    "Opening your terminal."
                )

                try:
                    launch_text_mode()
                    break

                except Exception as exc:
                    print(f"\n[Mode Switch Error]: {exc}")
                    speak("I couldn't open the text interface, sir.")
                    continue

            # ------------------------------------------------
            # PENDING CONFIRMATIONS
            # ------------------------------------------------

            if pending_action is not None or has_pending_tool_call():

                if normalized in (
                    "yes",
                    "yes jarvis",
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
                    "no jarvis",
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
                        "How else may I assist?"
                    )

            if re.search(r"\b(scan|discover|inspect) tools\b", normalized):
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
            # AVAILABLE TOOLS
            # ------------------------------------------------

            if re.search(
                r"\b(what|which) tools "
                r"(do you have|are available)\b",
                command.lower()
            ):
                speak(list_available_tools())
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
            break

        except Exception as exc:
            print(f"\n[System Error]: {exc}")
            time.sleep(1)


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    try:
        main()

    finally:
        flush_speech()
        print("\nJarvis offline.")
