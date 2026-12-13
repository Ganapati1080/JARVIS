#!/usr/bin/env bash
# JARVIS installer for Arch Linux and Arch-based distributions.
set -Eeuo pipefail
APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
VENV_DIR="$APP_DIR/.venv"
USER_BIN="$HOME/.local/bin"
APP_LAUNCHER="$USER_BIN/jarvis"
DESKTOP_DIR="$HOME/.local/share/applications"
DESKTOP_FILE="$DESKTOP_DIR/jarvis.desktop"
info() { printf "[JARVIS] %s\n" "$*"; }
warn() { printf "[JARVIS] WARNING: %s\n" "$*" >&2; }
die() { printf "[JARVIS] ERROR: %s\n" "$*" >&2; exit 1; }
[[ "$(uname -s)" == "Linux" ]] || die "This installer currently targets Linux."
command -v pacman >/dev/null 2>&1 || die "This first installer targets Arch Linux and Arch-based distributions."
[[ -f "$APP_DIR/requirements.txt" && -f "$APP_DIR/jarvis_gui.py" ]] || die "Run this script from the JARVIS repository."
command -v python >/dev/null 2>&1 || die "Install Python first: sudo pacman -S python"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  info "Creating the Python virtual environment..."
  python -m venv "$VENV_DIR"
fi
if [[ "${JARVIS_SKIP_SYSTEM_PACKAGES:-0}" != "1" ]]; then
  packages=(python python-pip portaudio pipewire pipewire-pulse wireplumber qt6-wayland playerctl)
  missing=()
  for package in "${packages[@]}"; do pacman -Q "$package" >/dev/null 2>&1 || missing+=("$package"); done
  if (("${#missing[@]}" > 0)); then
    printf "System packages needed: %s\n" "${missing[*]}"
    read -r -p "Install with pacman? [Y/n] " answer
    if [[ ! "$answer" =~ ^([nN]|[nN][oO])$ ]]; then
      command -v sudo >/dev/null 2>&1 || die "sudo is required to install system packages."
      sudo pacman -S --needed "${missing[@]}"
    else warn "Skipping system packages; some features may not work."; fi
  fi
fi
info "Installing Python dependencies (this can take a while)..."
"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install -r "$APP_DIR/requirements.txt"
mkdir -p "$USER_BIN" "$DESKTOP_DIR"
printf '#!/usr/bin/env bash\nset -Eeuo pipefail\ncd -- %q\nexec %q %q "$@"\n' "$APP_DIR" "$VENV_DIR/bin/python" "$APP_DIR/jarvis_gui.py" > "$APP_LAUNCHER"
chmod 755 "$APP_LAUNCHER"
printf '[Desktop Entry]\nVersion=1.0\nType=Application\nName=J.A.R.V.I.S.\nComment=Just A Rather Very Intelligent System\nExec=\"%s\"\nTerminal=false\nCategories=Utility;\nStartupNotify=true\n' "$APP_LAUNCHER" > "$DESKTOP_FILE"
info "Installation complete."
printf "\nLaunch with: %s\nDesktop entry: %s\n" "$APP_LAUNCHER" "$DESKTOP_FILE"
printf "For local AI, install/start Ollama and run: ollama pull llama3.1\n"
printf "For cloud AI, open AI SETTINGS and configure your provider key.\n"
if [[ ":$PATH:" != *":$USER_BIN:"* ]]; then warn "$USER_BIN is not in PATH; add: export PATH=\"$HOME/.local/bin:$PATH\""; fi
