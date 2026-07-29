"""Entry point bound to the global hotkey.

Asks the running daemon to show the popup; starts the daemon first if it
isn't running yet.
"""
import os
import socket
import subprocess
import sys
import time

from .daemon import SOCKET_PATH
from .db import DATA_DIR

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_PATH = os.path.join(DATA_DIR, "daemon.log")


def _send(command):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(1)
    try:
        sock.connect(SOCKET_PATH)
        sock.sendall(command)
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _start_daemon():
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LOG_PATH, "ab") as log:
        subprocess.Popen(
            [sys.executable, "-m", "clipboard_manager.daemon"],
            cwd=PROJECT_ROOT,
            start_new_session=True,
            stdout=log,
            stderr=log,
        )


def main():
    command = sys.argv[1].encode() if len(sys.argv) > 1 else b"show"
    if _send(command):
        return
    _start_daemon()
    for _ in range(30):
        time.sleep(0.1)
        if _send(command):
            return
    print("clipboard-manager: daemon did not come up in time", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
