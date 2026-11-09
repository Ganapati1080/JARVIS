"""Shared JARVIS text-to-speech and audio playback module."""

import queue
import re
import threading
import logging
import warnings
import numpy as np
import sounddevice as sd
from kokoro import KPipeline

MODEL_REPO = "hexgrad/Kokoro-82M"

# Filter known third-party warnings emitted during Kokoro/PyTorch startup.
warnings.filterwarnings(
    "ignore",
    message=r"dropout option adds dropout after all but last recurrent layer.*",
    category=UserWarning,
    module=r"torch\.nn\.modules\.rnn"
)

warnings.filterwarnings(
    "ignore",
    message=r".*weight_norm.*deprecated.*",
    category=FutureWarning,
    module=r"torch\.nn\.utils\.weight_norm"
)

warnings.filterwarnings(
    "ignore",
    message=r".*script.*deprecated.*",
    category=FutureWarning,
    module=r"torch\.jit"
)

# Hide the optional Hugging Face Hub authentication notice.
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)

# Voice configuration
JARVIS_VOICE = "bm_george"
SAMPLE_RATE = 24000
LANGUAGE_CODE = "b"
MODEL_REPO = "hexgrad/Kokoro-82M"

# Speech queue
_speech_queue = queue.Queue()
_worker_started = False
_worker_lock = threading.Lock()

# Kokoro pipeline
_pipeline = None
_pipeline_lock = threading.Lock()

_speech_state_callback = None


def set_speech_state_callback(callback):
    """Register an optional callback receiving True while audio plays."""
    global _speech_state_callback
    _speech_state_callback = callback


def _notify_speech_state(speaking):
    callback = _speech_state_callback
    if callback is not None:
        try:
            callback(bool(speaking))
        except Exception:
            pass



def _get_pipeline():
    """Initialize Kokoro once and reuse it."""

    global _pipeline

    with _pipeline_lock:
        if _pipeline is None:
            print("\n[Voice Matrix]: Initializing local Kokoro engine...")
            _pipeline = KPipeline(
                lang_code=LANGUAGE_CODE,
                repo_id=MODEL_REPO
            )
            print("[Voice Matrix]: Local voice engine ready.")

    return _pipeline


def _prepare_text(text):
    """Apply pronunciation corrections before generating speech."""

    # Pronounce JARVIS as a name rather than individual letters.
    text = re.sub(
        r"\bJARVIS\b",
        "Jarvis",
        text,
        flags=re.IGNORECASE
    )

    return text


def _generate_audio(text):
    """Generate speech locally using Kokoro."""

    pipeline = _get_pipeline()

    text = _prepare_text(text)

    audio_chunks = []

    for _, _, audio in pipeline(text, voice=JARVIS_VOICE):
        audio_chunks.append(audio.cpu().numpy())

    if not audio_chunks:
        raise RuntimeError("Kokoro returned no audio.")

    return np.concatenate(audio_chunks).astype(np.float32)


def _play_audio(text):
    """Generate and play one speech item."""

    audio = _generate_audio(text)

    if audio.size == 0:
        raise RuntimeError("Generated audio was empty.")

    sd.play(audio, samplerate=SAMPLE_RATE)
    sd.wait()


def _playback_worker():
    """Process queued speech requests one at a time."""

    while True:
        item = _speech_queue.get()

        try:
            if item is None:
                return

            text, completion_event = item

            try:
                _notify_speech_state(True)
                _play_audio(text)

            except Exception as exc:
                error_msg = f"[Vocal Matrix Error]: {exc}"
                print(f"\n{error_msg}")

                try:
                    with open("jarvis_error.log", "a", encoding="utf-8") as log:
                        log.write(error_message + "\n")
                except OSError:
                    pass
            finally:
                _notify_speech_state(False)
                if completion_event is not None:
                    completion_event.set()

        finally:
            _speech_queue.task_done()


def _ensure_worker():
    """Start the playback worker once."""

    global _worker_started

    with _worker_lock:
        if not _worker_started:
            worker = threading.Thread(
                target=_playback_worker,
                name="JARVIS-Speech",
                daemon=True
            )

            worker.start()
            _worker_started = True


def speak(text, wait=True):
    """Queue speech for playback.

    wait=True:
        Wait until this utterance has finished playing.

    wait=False:
        Queue the utterance and return immediately.
    """

    if not text or not str(text).strip():
        return

    text = str(text).strip()

    print(f"\nJarvis: {text}")

    _ensure_worker()

    completion_event = (
        threading.Event()
        if wait
        else None
    )

    _speech_queue.put((text, completion_event))

    if completion_event is not None:
        completion_event.wait()


def flush_speech():
    """Wait until all queued speech has finished playing."""

    if _worker_started:
        _speech_queue.join()
