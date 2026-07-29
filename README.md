# Clipboard History

A clipboard manager for Linux that brings the Windows <kbd>Win</kbd>+<kbd>V</kbd>
experience to the desktop. A small background daemon records everything you
copy; a global hotkey opens a popup listing your history, and picking an entry
pastes it straight into whatever window you were working in.

![The history popup](docs/screenshot-popup.png)

## Features

- Global hotkey opens a history popup — navigable by keyboard or mouse
- Pin entries so they stay at the top and never age out
- Stores copied **images** as well as text, with thumbnails
- Skips content that password managers mark as a secret
- Duplicates are merged; history is capped so it cannot grow forever
- Everything is stored locally in SQLite — nothing leaves your machine

## Requirements

- **X11.** See [Limitations](#limitations) — this does not work on Wayland.
- Python 3, PyGObject/GTK 3
- `gir1.2-keybinder-3.0` (global hotkey)
- `xdotool` (auto-paste into the previously focused window)

## Install

```bash
git clone https://github.com/ahadd3v-sys/clipboard-history.git
cd clipboard-history
./install.sh
```

The installer pulls in the two system packages, installs a systemd user
service, and starts the daemon so it runs on every login.

## Usage

Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd>.

| Key | Action |
| --- | --- |
| <kbd>↑</kbd> / <kbd>↓</kbd> | Move through history |
| <kbd>Enter</kbd> | Paste the selected entry into the previous window |
| <kbd>Delete</kbd> | Remove the selected entry |
| <kbd>Esc</kbd> | Dismiss |

Click the pin to keep an entry permanently, the cross to remove it, or
**Clear** to wipe everything that is not pinned.

### Changing the hotkey

```bash
mkdir -p ~/.config/clipboard-manager
echo '<Ctrl><Alt>c' > ~/.config/clipboard-manager/hotkey
systemctl --user restart clipboard-manager.service
```

The daemon logs which accelerator it grabbed:

```bash
systemctl --user status clipboard-manager.service
```

### Why not Super+V, like Windows?

On Cinnamon the menu holds a raw X11 grab on the bare `Super_L` key. That grab
swallows the `Super` keypress, so **no** `Super`+*key* combination is ever
delivered to another application — the grab still reports success, it just
never fires. `Ctrl`+`Alt`+`V` is the default for that reason. If you would
rather have `Super`+`V`, rebind the menu to another key first, then set the
hotkey as above.

## Limitations

- **Wayland is not supported.** Global hotkeys, synthetic paste, and reading
  another application's clipboard all require X11 APIs that Wayland
  deliberately does not expose.
- **Content can vanish when its source app closes.** X11 clipboards are
  owner-based: the copying application serves the data on request, so when it
  exits the live clipboard empties. The entry stays in your history, so you can
  re-paste it from the popup, but this tool does not currently take clipboard
  ownership the way a full `CLIPBOARD_MANAGER` implementation would.
- No search box yet.

## How it works

| File | Role |
| --- | --- |
| `daemon.py` | Ties everything together; owns the GTK main loop and a control socket |
| `watcher.py` | Listens for clipboard changes and records them (asynchronously, so a hung app cannot freeze the daemon) |
| `db.py` | SQLite history store: dedupe, pinning, pruning |
| `popup.py` | The GTK popup window |
| `hotkey.py` | Global hotkey grab, owned by this process rather than the desktop environment |
| `paste.py` | Re-focuses the previous window and sends <kbd>Ctrl</kbd>+<kbd>V</kbd> |

History lives in `~/.local/share/clipboard-manager/`.

## License

[GPL-3.0-or-later](LICENSE)
