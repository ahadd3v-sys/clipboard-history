"""Watches the X11 CLIPBOARD selection and records new content into the store.

All clipboard reads are asynchronous on purpose. The synchronous
Gtk.Clipboard.wait_for_* calls block until the *owning application*
answers, so a single hung app (or one being killed mid-copy) would stall
the GTK main loop -- which in this process also serves the global hotkey
and the popup. Async requests keep the daemon responsive no matter how
badly behaved the other side is.
"""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

# Password managers (KeePassXC, Bitwarden, etc.) tag copied secrets with this
# mime type so well-behaved clipboard tools skip storing them.
PASSWORD_HINT_TARGET = "x-kde-passwordManagerHint"

IMAGE_TARGETS = {"image/png", "image/bmp", "image/jpeg", "image/tiff"}

# Apps often churn the selection several times while a copy settles; coalesce.
COALESCE_MS = 60


class ClipboardWatcher:
    def __init__(self, store, on_change=None):
        self.store = store
        self.on_change = on_change
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self._handler_id = self.clipboard.connect("owner-change", self._on_owner_change)
        self._pending_source = None

    def _on_owner_change(self, clipboard, event):
        if self._pending_source is not None:
            GLib.source_remove(self._pending_source)
        self._pending_source = GLib.timeout_add(COALESCE_MS, self._request_targets)

    def _request_targets(self):
        self._pending_source = None
        self.clipboard.request_targets(self._on_targets, None)
        return False

    def _on_targets(self, clipboard, atoms, _n_atoms, _data):
        if not atoms:
            return
        names = {a.name() for a in atoms}
        if PASSWORD_HINT_TARGET in names:
            return
        if IMAGE_TARGETS & names:
            clipboard.request_image(self._on_image, None)
        elif "UTF8_STRING" in names or "STRING" in names or "text/plain" in names:
            clipboard.request_text(self._on_text, None)

    def _on_image(self, clipboard, pixbuf, _data):
        if pixbuf is None:
            return
        ok, png_bytes = pixbuf.save_to_bufferv("png", [], [])
        if ok:
            self._notify(self.store.add_image(bytes(png_bytes)))

    def _on_text(self, clipboard, text, _data):
        if text:
            self._notify(self.store.add_text(text))

    def _notify(self, item_id):
        if item_id is not None and self.on_change:
            self.on_change(item_id)

    def stop(self):
        if self._pending_source is not None:
            GLib.source_remove(self._pending_source)
            self._pending_source = None
        self.clipboard.disconnect(self._handler_id)
