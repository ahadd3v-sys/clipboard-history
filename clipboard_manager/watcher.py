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
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

# Password managers (KeePassXC, Bitwarden, etc.) tag copied secrets with this
# mime type so well-behaved clipboard tools skip storing them.
PASSWORD_HINT_TARGET = "x-kde-passwordManagerHint"

IMAGE_TARGETS = {"image/png", "image/bmp", "image/jpeg", "image/tiff"}

# Apps often churn the selection several times while a copy settles; coalesce.
COALESCE_MS = 60

# Floor between ownership takeovers, so a failed restore cannot spin.
RESTORE_THROTTLE_US = 500_000


class ClipboardWatcher:
    def __init__(self, store, on_change=None):
        self.store = store
        self.on_change = on_change
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self._handler_id = self.clipboard.connect("owner-change", self._on_owner_change)
        self._pending_source = None
        self._last_restore_us = 0
        # An empty clipboard at startup means the previous owner died while we
        # were not running (a logout, or the daemon being restarted), so the
        # same takeover applies.
        GLib.idle_add(self._request_targets)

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
            # No targets means the CLIPBOARD selection has no owner: X11
            # clipboards are served by the copying application, so the content
            # dies when that application exits. Take ownership ourselves and
            # serve the entry from history so the copy survives.
            self._reclaim_ownership()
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

    def _reclaim_ownership(self):
        """Serve the newest history entry ourselves after its owner exited.

        Deliberately only on an ownerless clipboard, never on every copy: the
        originating application usually offers richer targets than we can
        (text/html, RTF, multiple image formats), and taking ownership eagerly
        would silently downgrade every paste to plain text or PNG.
        """
        now = GLib.get_monotonic_time()
        if now - self._last_restore_us < RESTORE_THROTTLE_US:
            return
        row = self.store.latest()
        if row is None:
            return
        self._last_restore_us = now
        _item_id, kind, text, image_path = row
        if kind == "image":
            try:
                self.clipboard.set_image(GdkPixbuf.Pixbuf.new_from_file(image_path))
            except GLib.Error:
                return
        elif text is not None:
            self.clipboard.set_text(text, -1)

    def _notify(self, item_id):
        if item_id is not None and self.on_change:
            self.on_change(item_id)

    def stop(self):
        if self._pending_source is not None:
            GLib.source_remove(self._pending_source)
            self._pending_source = None
        self.clipboard.disconnect(self._handler_id)
