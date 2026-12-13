# Arch Linux and Hyprland notes

JARVIS's desktop interface is built with **PySide6 / Qt 6 Widgets**. It is not a Windows-only UI, and it can run on Linux. On Hyprland, Qt can use its native Wayland platform plugin.

## Arch packages

Install the Qt Wayland plugin and the system audio libraries:

```bash
sudo pacman -S qt6-wayland portaudio pipewire pipewire-pulse wireplumber playerctl
```

Make sure your PipeWire session is running. JARVIS uses PortAudio through `sounddevice` for microphone and audio playback.

Install the Python dependencies in the project's virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Secure API-key storage

Cloud provider keys are stored through Python's `keyring` package. On Linux, JARVIS deliberately accepts only a Secret Service or KWallet backend; it does not fall back to writing API keys into a plain-text file.

Configure a desktop Secret Service provider (for example, the keyring service supplied by your desktop environment) or KWallet before saving a cloud API key. A locked or unavailable keyring will produce an explanatory error.

## Running the desktop UI

From the repository root, with the virtual environment active:

```bash
python jarvis_gui.py
```

Qt should select Wayland automatically when the Qt Wayland plugin is installed and the session exposes Wayland. If platform selection needs to be explicit for troubleshooting:

```bash
QT_QPA_PLATFORM=wayland python jarvis_gui.py
```

If the native Wayland plugin cannot initialise, try the XWayland backend:

```bash
QT_QPA_PLATFORM=xcb python jarvis_gui.py
```

Do not hard-code either setting in the launcher; let Qt choose the best available backend by default.

## Current limitations

- Linux desktop actions are allowlisted: Firefox, Opera GX, VS Code / VSCodium, common calculator and text-editor applications, and `xdg-open` for the home folder. Install `playerctl` for MPRIS media controls.\n- Locking is requested through `loginctl lock-session`; the desktop session must provide a screen-lock handler. On Hyprland, configure a lock-screen workflow (for example, `hyprlock` launched by `hypridle`) so session lock requests are handled.\n- Actions are launched with argument arrays rather than an interactive shell; arbitrary model-generated shell commands are not accepted.
- Voice capture and speech output depend on the local PipeWire/PortAudio setup and the installed audio devices.
- This guide documents the expected setup; the GUI has not yet been smoke-tested on a real Arch/Hyprland session.
