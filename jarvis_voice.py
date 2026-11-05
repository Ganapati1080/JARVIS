import time
import asyncio
import threading
import subprocess
import importlib
import queue
import re

from actions import handle_action, confirm_action
from tools.tool_manager import (
    handle_tool_command,
    list_available_tools
)

import sys
from pathlib import Path

import numpy as np
import sounddevice as sd
import ollama
import imageio_ffmpeg
from openwakeword.model import Model
from faster_whisper import WhisperModel

try:
    edge_tts = importlib.import_module("edge_tts")
except ImportError:
    edge_tts = None


# ============================================================
# CONFIGURATION
# ============================================================

JARVIS_VOICE = "en-GB-RyanNeural"
OLLAMA_MODEL = "llama3.1"

# Wake-word and transcription settings
WAKE_WORD = "hey_jarvis"
WAKE_THRESHOLD = 0.5
WHISPER_MODEL = "base"       # Try "small" later for better accuracy
WHISPER_DEVICE = "cpu"       # CPU is simplest; CUDA setup can be added later
WHISPER_COMPUTE = "int8"

SAMPLE_RATE = 16000
WAKE_CHUNK = 1280            # openWakeWord expects 80 ms at 16 kHz
COMMAND_MAX_SECONDS = 12
SILENCE_SECONDS = 1.2
SILENCE_RMS = 350             # Raise this in a noisy room; lower if mic is quiet

FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()
stop_animation = False
loop = asyncio.new_event_loop()


# ============================================================
# ASYNC EVENT LOOP
# ============================================================

def start_async_loop(async_loop):
    asyncio.set_event_loop(async_loop)
    async_loop.run_forever()


threading.Thread(
    target=start_async_loop,
    args=(loop,),
    daemon=True
).start()


# ============================================================
# TEXT TO SPEECH
# ============================================================

def speak(text):
    """Generate Edge-TTS speech and decode MP3 using FFmpeg."""
    if not text:
        return

    print(f"\nJarvis: {text}")

    async def amain():
        if edge_tts is None:
            raise RuntimeError("Install Edge-TTS using: python -m pip install edge-tts")

        communicate = edge_tts.Communicate(text, JARVIS_VOICE)
        audio_data = bytearray()

        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_data.extend(chunk["data"])

        return bytes(audio_data)

    try:
        future = asyncio.run_coroutine_threadsafe(amain(), loop)
        raw_audio = future.result(timeout=60)

        if not raw_audio:
            print("[Vocal Matrix Error]: No audio received.")
            return

        process = subprocess.run(
            [
                FFMPEG_PATH, "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0", "-f", "s16le", "-acodec", "pcm_s16le",
                "-ar", "24000", "-ac", "1", "pipe:1"
            ],
            input=raw_audio,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )

        audio_array = np.frombuffer(process.stdout, dtype=np.int16)
        if audio_array.size:
            sd.play(audio_array, samplerate=24000)
            sd.wait()
        else:
            print("[Vocal Matrix Error]: FFmpeg returned empty audio.")

    except subprocess.CalledProcessError as e:
        print("[FFmpeg Error]:", e.stderr.decode(errors="replace"))
    except Exception as e:
        print(f"\n[Vocal Matrix Error]: {e}")


# ============================================================
# ANIMATED THINKING INDICATOR
# ============================================================

def animate_dots_worker(txt):
    global stop_animation
    dot_count = 1
    clean_txt = txt.rstrip(".")

    while not stop_animation:
        print(f"{clean_txt}{'.' * dot_count}   ", end="\r", flush=True)
        dot_count = 1 if dot_count >= 3 else dot_count + 1
        time.sleep(0.5)


def print_animated_dots(txt, task_function, *args, **kwargs):
    global stop_animation
    stop_animation = False

    animation_thread = threading.Thread(
        target=animate_dots_worker, args=(txt,), daemon=True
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
# OLLAMA AI
# ============================================================

def ask_ollama(prompt):
    system_prompt = (
        "You are Jarvis, a highly sophisticated, witty, and helpful AI assistant "
        "like the one from Iron Man. Keep your answers concise, practical, and conversational."
    )

    return print_animated_dots(
        "[Thinking] Querying LLM matrix...",
        lambda: ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ]
        )["message"]["content"]
    )


# ============================================================
# MICROPHONE: WAKE WORD + COMMAND TRANSCRIPTION
# ============================================================

def listen_for_wake(wake_model):
    """Listen locally for 'Hey Jarvis'. Returns after the wake word is detected."""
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

            samples = np.asarray(audio[:, 0], dtype=np.int16)
            scores = wake_model.predict(samples)
            score = float(scores.get(WAKE_WORD, 0.0))

            if score >= WAKE_THRESHOLD:
                wake_model.reset()
                print(f"\n[Wake word detected: {score:.2f}]")
                return


def record_command():
    """Record a command until silence or the maximum recording time."""
    print("[Listening] Speak your command now...")
    chunks = []
    silence_chunks = 0
    speech_started = False
    max_chunks = int(COMMAND_MAX_SECONDS * SAMPLE_RATE / WAKE_CHUNK)
    silence_limit = int(SILENCE_SECONDS * SAMPLE_RATE / WAKE_CHUNK)

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
        blocksize=WAKE_CHUNK
    ) as stream:
        for _ in range(max_chunks):
            audio, overflowed = stream.read(WAKE_CHUNK)
            samples = np.asarray(audio[:, 0], dtype=np.int16)
            chunks.append(samples)

            rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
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


def transcribe_command(whisper, audio):
    if audio.size == 0:
        return ""

    segments, info = whisper.transcribe(
        audio,
        language="en",
        vad_filter=True,
        beam_size=5
    )
    return " ".join(segment.text.strip() for segment in segments).strip()

def launch_text_mode():
    """Launch the text interface in a new terminal."""

    python_path = Path(sys.executable)

    # AHK may launch JARVIS using pythonw.exe.
    # We need python.exe to create an interactive terminal.
    if python_path.name.lower() == "pythonw.exe":
        python_path = python_path.with_name("python.exe")

    if not python_path.is_file():
        raise FileNotFoundError("Could not locate python.exe.")

    subprocess.Popen(
        [str(python_path), str(Path(__file__).resolve().parent / "jarvis_text.py")],
        cwd=str(Path(__file__).resolve().parent),
        creationflags=subprocess.CREATE_NEW_CONSOLE
    )

# ============================================================
# MAIN PROGRAM
# ============================================================

def main():
    print_animated_dots("Calibrating vocal matrix channels...", lambda: time.sleep(1.0))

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

    speak("Jarvis systems online and fully operational, sir. Say Hey Jarvis when you need me.")

    pending_action = None
    while True:
        try:
            listen_for_wake(wake_model)
            # Stop wake listening before speaking/recording to avoid self-triggering.
            speak("Yes, sir?")
            audio = record_command()
            command = transcribe_command(whisper, audio)

            if not command:
                speak("I didn't catch that, sir.")
                continue

            print(f"\nYou: {command}")

            normalized = command.lower().strip()

            if normalized in ("exit", "go to sleep", "shut down jarvis"):
                speak("Powering down systems. Goodbye, sir.")
                break

            # Switch to text mode.
            if re.search(
                r"\b(?:switch|change|go|move)\s+(?:over\s+)?to\s+text(?:\s+mode)?\b",
                normalized
            ) or normalized in ("text", "text mode"):
            
                speak("Switching to text mode, sir. Opening your terminal.")
            
                try:
                    launch_text_mode()
                    break
                except Exception as exc:
                    print(f"\n[Mode Switch Error]: {exc}")
                    speak("I couldn't open the text interface, sir.")
                    continue

            # Handle a pending confirmation before interpreting a new command.
            if pending_action is not None:
                if normalized in ("yes", "yes jarvis", "confirm", "do it", "proceed"):
                    result = confirm_action(pending_action)
                    pending_action = None
                    speak(result)
                    continue
                elif normalized in ("no", "no jarvis", "cancel", "never mind"):
                    pending_action = None
                    speak("Cancelled, sir.")
                    continue
                else:
                    pending_action = None
                    speak("Confirmation cancelled. How else may I assist?")
                    # Continue and treat the new phrase as a fresh command.

            #action_result = handle_action(command)
            # Check desktop actions first.
            action_result = handle_action(command)
            
            if action_result["handled"]:
            
                if action_result.get("confirmation_required"):
                    pending_action = action_result["action"]
            
                speak(action_result["response"])
                time.sleep(0.1)
                continue
            
            
            
            # Check available tools.
            if re.search(
                r"\b(what|which) tools (do you have|are available)\b",
                command.lower()
            ):
                speak(list_available_tools())
                continue
            
            tool_result = handle_tool_command(command)
            
            if tool_result["handled"]:
            
                speak(tool_result["response"])
                time.sleep(0.1)
                continue
            
            
            # No tool matched. Ask Ollama.
            reply = ask_ollama(command)
            
            speak(reply)
            time.sleep(0.1)

        except KeyboardInterrupt:
            print("\nInterrupt received.")
            break
        except Exception as e:
            print(f"\n[System Error]: {e}")
            time.sleep(1)


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    try:
        main()
    finally:
        loop.call_soon_threadsafe(loop.stop)
        print("\nJarvis offline.")
