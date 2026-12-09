#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
cd "$APP_DIR"

PYTHON_BIN="$APP_DIR/venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN="$(command -v python3)"
fi

ENTRY="$APP_DIR/main.py"
[ -f "$APP_DIR/menu.py" ] && ENTRY="$APP_DIR/menu.py"

# If already running inside an interactive terminal, launch directly
if [ -t 0 ] && [ -t 1 ]; then
    exec "$PYTHON_BIN" "$ENTRY" "$@"
fi

# Otherwise (e.g. launched from rofi, dmenu, desktop shortcut, or file manager), pick any available terminal
for term in x-terminal-emulator xfce4-terminal gnome-terminal konsole kitty alacritty foot wezterm lxterminal mate-terminal xterm; do
    if command -v "$term" >/dev/null 2>&1; then
        case "$term" in
            gnome-terminal)
                exec "$term" -- bash -lc "'$PYTHON_BIN' '$ENTRY'; exec bash"
                ;;
            xfce4-terminal)
                exec "$term" --disable-server -e "bash -lc '"$PYTHON_BIN" "$ENTRY"'"
                ;;
            *)
                exec "$term" -e "$PYTHON_BIN" "$ENTRY"
                ;;
        esac
    fi
done

echo "No terminal emulator found. Run this script inside a terminal." >&2
exit 1

