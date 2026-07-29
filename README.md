# Clipboard History

A clipboard manager for Linux that brings the Windows <kbd>Win</kbd>+<kbd>V</kbd>
experience to the desktop. A small background daemon records everything you
copy; a global hotkey opens a popup listing your history, and picking an entry
pastes it straight into whatever window you were working in.

![The history popup](docs/screenshot-popup.png)

## Features

- Global hotkey opens a history popup: type to search, navigable by keyboard or mouse
- Pin entries so they stay at the top and never age out
- Stores copied **images** as well as text, with thumbnails
- Skips content that password managers mark as a secret
- Duplicates are merged; history is capped so it cannot grow forever
- Everything is stored locally in SQLite, so nothing leaves your machine

## Requirements

- **X11.** See [Limitations](#limitations); this does not work on Wayland.
- Python 3, PyGObject/GTK 3
- `gir1.2-keybinder-3.0` (global hotkey)
- `xdotool` (auto-paste into the previously focused window)

## Install

### Debian / Ubuntu / Linux Mint (recommended)

Download the `.deb` from [Releases](https://github.com/ahadd3v-sys/clipboard-history/releases)
and install it. Double-click it, or:

```bash
sudo apt install ./clipboard-history_1.1.1_all.deb
```

`apt` pulls in the dependencies for you. The daemon autostarts for every user
at login, so **log out and back in**, or start it straight away with
`clipboard-history --daemon &`.

### From source

```bash
git clone https://github.com/ahadd3v-sys/clipboard-history.git
cd clipboard-history
./install.sh
```

Adds an autostart entry and starts the daemon, so it runs on every login.
To build a `.deb` yourself: `./packaging/build-deb.sh`.

## Usage

Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd>.

| Key | Action |
| --- | --- |
| *(just type)* | Filter history; the search box has focus on open |
| <kbd>↑</kbd> / <kbd>↓</kbd> | Move through the matches |
| <kbd>Enter</kbd> | Paste the selected entry into the previous window |
| <kbd>Ctrl</kbd>+<kbd>Delete</kbd> | Remove the selected entry |
| <kbd>Esc</kbd> | Dismiss |

Search matches entry text; type `image` to find copied images.

Click the pin to keep an entry permanently, the cross to remove it, or
**Clear** to wipe everything that is not pinned.

### Changing the hotkey

```bash
clipboard-history --hotkey '<Ctrl><Alt>c'   # set it (restarts the daemon)
clipboard-history --hotkey                  # show the current one
```

Accelerators use GTK syntax: `<Ctrl>`, `<Alt>`, `<Shift>`, `<Super>`.
`clipboard-history --hotkey` with no value prints the one in effect.

Unlike Windows, the hotkey is configurable on purpose. Windows can reserve
<kbd>Win</kbd>+<kbd>V</kbd> because it owns the whole OS, whereas on Linux any
given combination may already be taken by your desktop environment.

### Settings

```bash
clipboard-history --config      # show current settings and where they live
```

Settings live in `~/.config/clipboard-manager/config.ini`, which is created on
demand. Anything you leave out keeps its default:

```ini
[history]
max_entries     = 200        ; unpinned entries kept (Windows keeps 25)
max_item_bytes  = 10485760   ; 10 MB; larger copies are not recorded
max_total_bytes = 524288000  ; 500 MB; oldest unpinned dropped above this

[hotkey]
accel = <Ctrl><Alt>v
```

Pinned entries are exempt from both history limits. A malformed value falls
back to its default rather than stopping the daemon.

Restart the daemon to pick up changes made by editing the file directly:

```bash
clipboard-history --restart
```

### Why not Super+V, like Windows?

On Cinnamon, `Super` is claimed by the desktop itself: the menu applet binds
it as an overlay key (`Super_L::Super_R` by default on Mint), and Muffin
intercepts it above the level a normal X11 client can reach. The result is that
**no** `Super`+*key* combination reaches another application. Worse, the grab
still *reports success* (it simply never fires), so this cannot be detected
automatically and fallen back from.

`Ctrl`+`Alt`+`V` is the default for that reason. It is worth knowing that
Muffin's own `Super`+*key* shortcuts (`Super`+`D`, tiling, and so on) keep
working; it is only third-party applications that are shut out.

## Limitations

- **Wayland is not supported.** Global hotkeys, synthetic paste, and reading
  another application's clipboard all require X11 APIs that Wayland
  deliberately does not expose.

## Privacy

Everything stays on your machine. Nothing is sent anywhere, and there is no
telemetry or update check. If you grep the source and find `socket`, that is a
Unix domain socket used to tell the running daemon to open the popup; it is
local inter-process communication and cannot leave the machine.

Be aware of what a clipboard manager is, though: it records what you copy, and
**history is stored unencrypted**. It lives in a plain SQLite database at
`~/.local/share/clipboard-manager/history.db`, with copied images as PNG files
alongside it. Both are readable by your user account, so anything with your
user's permissions can read your clipboard history. This is how clipboard
managers generally work, but it is worth knowing before you run one.

What is done to limit the damage:

- Content that a password manager marks as a secret is never recorded.
  KeePassXC, Bitwarden and others tag such copies with the
  `x-kde-passwordManagerHint` type, and those are skipped.
- History is capped at 200 unpinned entries by default, so old material ages
  out instead of accumulating forever.
- Anything larger than 10 MB is not recorded at all, and the store is held
  under 500 MB in total by dropping the oldest unpinned entries.
- Pinned entries are exempt from both caps, so do not pin a secret, and do not
  pin anything enormous.

To clear it, use **Clear** in the popup, which removes everything that is not
pinned. Deleting a single entry with <kbd>Ctrl</kbd>+<kbd>Delete</kbd> or the
cross icon removes it from the database immediately, and deletes the PNG too if
it was an image.

To destroy the lot, pinned entries included:

```bash
rm -rf ~/.local/share/clipboard-manager
```

If you copy secrets that your password manager does not tag, assume they land
in the history and clear it afterwards.

## Clipboard persistence

X11 clipboards are owner-based: the application that copied serves the data on
request, so when it exits the clipboard would normally empty.

Full desktop environments already handle this: Cinnamon, GNOME and KDE each
ship a component that takes ownership when an owner exits, so on those desktops
copied content already survives.

On a bare window manager (i3, Openbox, awesome, dwm) there is nothing doing
that, and this is where the daemon steps in: when it sees the clipboard go
ownerless, it takes ownership and serves the newest history entry itself.

It deliberately does **not** claim ownership on every copy. The originating
application usually offers richer targets than we can reproduce (`text/html`,
RTF, several image encodings), and grabbing ownership eagerly would silently
downgrade every paste to plain text or PNG.

## How it works

| File | Role |
| --- | --- |
| `daemon.py` | Ties everything together; owns the GTK main loop and a control socket |
| `watcher.py` | Listens for clipboard changes and records them (asynchronously, so a hung app cannot freeze the daemon) |
| `db.py` | SQLite history store: dedupe, pinning, pruning |
| `popup.py` | The GTK popup window |
| `hotkey.py` | Global hotkey grab, owned by this process rather than the desktop environment |
| `paste.py` | Re-focuses the previous window and sends <kbd>Ctrl</kbd>+<kbd>V</kbd> |
| `cli.py` | Argument parsing for the `clipboard-history` command |
| `config.py` | Reads `config.ini`, with defaults for anything missing or malformed |

History lives in `~/.local/share/clipboard-manager/`.

The daemon is started by an XDG autostart entry rather than a systemd user
unit: `graphical-session.target` is never reached on Cinnamon, so a unit wanted
by it would silently never start at login.

## License

[GPL-3.0-or-later](LICENSE)
