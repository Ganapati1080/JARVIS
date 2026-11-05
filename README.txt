JARVIS desktop actions - setup

1. Back up your current jarvis_voice.py.
2. Copy BOTH jarvis_voice.py and actions.py into:
   C:\Users\onehu\Documents\JARVIS
3. Keep using the activated .venv.
4. Run:
   python jarvis_voice.py

Included allowlisted commands:
  - "Open Firefox"
  - "Open VS Code" / "Open Visual Studio Code"
  - "Open Calculator"
  - "Open Notepad"
  - "Open File Explorer"
  - "What time is it?"
  - "Pause music" / "Play music" (toggles playback)
  - "Lock my computer" (asks for verbal confirmation)

Unsupported app names are passed to Ollama as normal questions.
The assistant does not execute arbitrary shell commands from AI output.

To confirm locking, say "yes" after JARVIS asks. Say "no" to cancel.
