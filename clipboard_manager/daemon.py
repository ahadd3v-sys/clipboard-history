"""Background process: watches the clipboard and serves the popup on request."""
import os
import socket
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .db import DATA_DIR, HistoryStore
from .hotkey import HotkeyManager
from .popup import PopupWindow
from .watcher import ClipboardWatcher

SOCKET_PATH = os.path.join(DATA_DIR, "control.sock")


class Daemon:
    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.store = HistoryStore()
        self.popup = PopupWindow(self.store)
        self.watcher = ClipboardWatcher(self.store)
        self.hotkey = HotkeyManager()
        self._server_sock = None

    def bind_hotkey(self):
        return self.hotkey.bind(self.popup.toggle_popup)

    def start_socket_server(self):
        self._reclaim_socket_path()
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(SOCKET_PATH)
        sock.listen(4)
        self._server_sock = sock
        threading.Thread(target=self._serve, daemon=True).start()

    def _reclaim_socket_path(self):
        if not os.path.exists(SOCKET_PATH):
            return
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.connect(SOCKET_PATH)
        except ConnectionRefusedError:
            os.remove(SOCKET_PATH)
        else:
            raise RuntimeError("clipboard-manager daemon is already running")
        finally:
            probe.close()

    def _serve(self):
        while True:
            try:
                conn, _ = self._server_sock.accept()
            except OSError:
                return
            with conn:
                command = conn.recv(64).strip()
                if command == b"show":
                    GLib.idle_add(self.popup.show_popup)
                elif command == b"quit":
                    GLib.idle_add(Gtk.main_quit)

    def run(self):
        self.start_socket_server()
        self.bind_hotkey()
        try:
            Gtk.main()
        finally:
            self.cleanup()

    def cleanup(self):
        self.hotkey.unbind()
        self.watcher.stop()
        self.store.close()
        if self._server_sock:
            self._server_sock.close()
        if os.path.exists(SOCKET_PATH):
            os.remove(SOCKET_PATH)


def main():
    daemon = Daemon()
    daemon.run()


if __name__ == "__main__":
    main()
