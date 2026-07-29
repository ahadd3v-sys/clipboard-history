#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Checking dependencies"
NEED_APT=()
command -v xdotool >/dev/null 2>&1 || NEED_APT+=(xdotool)
dpkg -s gir1.2-keybinder-3.0 >/dev/null 2>&1 || NEED_APT+=(gir1.2-keybinder-3.0)
if [ ${#NEED_APT[@]} -gt 0 ]; then
    echo "Installing: ${NEED_APT[*]}"
    sudo apt-get update
    sudo apt-get install -y "${NEED_APT[@]}"
else
    echo "xdotool + keybinder already installed."
fi

python3 - <<'EOF'
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: F401
print("PyGObject/GTK3 OK")
EOF

APP_ID="io.github.ahadd3v_sys.ClipboardHistory"

echo "==> Installing launcher"
# A standalone script rather than "python3 -m clipboard_manager.client": the
# .desktop Exec= and any manual invocation must work from any directory.
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/clipboard-history" <<EOF
#!/usr/bin/env python3
import sys
sys.path.insert(0, "$PROJECT_ROOT")
from clipboard_manager.client import main
if __name__ == "__main__":
    main()
EOF
chmod +x "$HOME/.local/bin/clipboard-history"

echo "==> Installing desktop integration"
install -Dm644 "$PROJECT_ROOT/data/$APP_ID.desktop" \
    "$HOME/.local/share/applications/$APP_ID.desktop"
install -Dm644 "$PROJECT_ROOT/data/$APP_ID.metainfo.xml" \
    "$HOME/.local/share/metainfo/$APP_ID.metainfo.xml"
install -Dm644 "$PROJECT_ROOT/data/icons/hicolor/scalable/apps/$APP_ID.svg" \
    "$HOME/.local/share/icons/hicolor/scalable/apps/$APP_ID.svg"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

echo "==> Setting up autostart"
# XDG autostart, not a systemd user unit: graphical-session.target is never
# reached on Cinnamon, so a unit wanted by it would never start at login.
install -Dm644 "$PROJECT_ROOT/data/$APP_ID-autostart.desktop" \
    "$HOME/.config/autostart/$APP_ID-autostart.desktop"

echo "==> Starting the daemon"
pkill -f "clipboard_manager.(daemon|cli)" 2>/dev/null || true
sleep 1
nohup "$HOME/.local/bin/clipboard-history" --daemon >/dev/null 2>&1 &
sleep 2
if pgrep -f "clipboard-history --daemon" >/dev/null; then
    echo "Daemon running."
else
    echo "Daemon did not start; run 'clipboard-history --daemon' to see why." >&2
fi

cat <<EOF

==================================================================
Install complete.

The daemon is running and will auto-start on login. It grabs the
hotkey itself (no desktop-shortcut configuration needed) -- see
which one it got with:

    clipboard-history --hotkey

Default is Ctrl+Alt+V. Windows-style Super+V is deliberately NOT
the default on Cinnamon: the menu holds a raw X grab on the bare
Super key, which swallows every Super+<key> combo before it reaches
any other application. To use a different hotkey:

    clipboard-history --hotkey '<Ctrl><Alt>c' 

Press the hotkey to bring up your clipboard history: arrow keys or
the mouse to choose, Enter/click to paste it into whatever window
you were in, Delete to remove an entry, the pin icon to keep one
permanently, Esc to dismiss.
==================================================================
EOF
