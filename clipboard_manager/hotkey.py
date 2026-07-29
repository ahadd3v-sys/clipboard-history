"""Global hotkey registration, owned by our own process.

We deliberately do NOT rely on the desktop environment's custom-shortcut
system: it needs a manual GUI step at install time, it is picked up by a
separate daemon that only reloads at its own discretion, and on some
Cinnamon setups custom shortcuts silently never fire. Keybinder takes an
X11 passive grab directly, so the hotkey works as long as the daemon runs.
"""
import os
import sys

import gi

gi.require_version("Keybinder", "3.0")
from gi.repository import Keybinder

# Put a single accelerator in this file to override the default, e.g. "<Super>v".
CONFIG_PATH = os.path.expanduser("~/.config/clipboard-manager/hotkey")

# Ctrl+Alt+V rather than the Windows-style Super+V on purpose: Cinnamon's menu
# holds a raw X grab on the bare Super_L key, which swallows the Super press,
# so no Super+<key> combo is ever delivered to another client's grab. The grab
# still *succeeds* -- it just never fires -- so this cannot be auto-detected.
DEFAULT_CANDIDATES = ["<Ctrl><Alt>v", "<Ctrl><Alt><Shift>v", "<Super>v"]


def configured_candidates():
    try:
        with open(CONFIG_PATH) as f:
            accel = f.read().strip()
    except OSError:
        return None
    return [accel] if accel else None


def log(message):
    print("clipboard-manager: %s" % message, file=sys.stderr, flush=True)


class HotkeyManager:
    def __init__(self):
        Keybinder.init()
        self.bound = None
        # Keybinder stores the callback on the C side without taking a
        # Python reference, so an un-referenced closure can be collected and
        # the hotkey then silently does nothing. Keep our own reference.
        self._callbacks = {}

    def bind(self, callback, candidates=None):
        """Grab the first available accelerator. Returns the one bound, or None."""
        for accel in candidates or configured_candidates() or DEFAULT_CANDIDATES:
            def handler(_keystring, _user_data=None, _cb=callback, _accel=accel):
                log("hotkey %s pressed" % _accel)
                _cb()

            self._callbacks[accel] = handler
            if Keybinder.bind(accel, handler):
                self.bound = accel
                log("hotkey bound to %s" % accel)
                return accel
            del self._callbacks[accel]
            log("could not grab %s (already taken?), trying next" % accel)
        log(
            "WARNING no hotkey could be grabbed; open the popup with "
            "`python3 -m clipboard_manager.client`"
        )
        return None

    def unbind(self):
        if self.bound:
            Keybinder.unbind(self.bound)
            self._callbacks.pop(self.bound, None)
            self.bound = None
