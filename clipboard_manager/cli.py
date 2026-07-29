"""Command line entry point.

Single binary with subcommands rather than several scripts, so that the
packaged /usr/bin/clipboard-history can serve the popup, the background
daemon and configuration alike.
"""
import argparse
import os
import sys
import time

from . import config
from .hotkey import DEFAULT_CANDIDATES


def _restart_daemon():
    """Stop the running daemon and start a fresh one so new settings apply.

    Done over the control socket rather than systemd: the daemon is launched
    by an XDG autostart entry, so there is no unit to restart.
    """
    from .client import _send, _start_daemon
    if not _send(b"quit"):
        _start_daemon()          # nothing was running
        return
    for _ in range(30):          # wait for the socket to disappear
        time.sleep(0.1)
        if not _send(b"ping"):
            break
    _start_daemon()


def cmd_config():
    settings = config.load()
    print("config file: %s" % config.CONFIG_PATH)
    if not os.path.exists(config.CONFIG_PATH):
        print("  (does not exist yet; the values below are the defaults)")
    accel = config.hotkey_accel()
    print("\n[hotkey]")
    print("  accel          = %s" % (accel or "%s (default)" % DEFAULT_CANDIDATES[0]))
    print("\n[history]")
    print("  max_entries    = %d entries" % settings["max_entries"])
    print("  max_item_bytes = %s (anything larger is not recorded)"
          % _human(settings["max_item_bytes"]))
    print("  max_total_bytes= %s (oldest unpinned dropped above this)"
          % _human(settings["max_total_bytes"]))
    print("\nPinned entries are exempt from both history limits.")
    return 0


def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%g %s" % (round(n, 1), unit)
        n /= 1024.0


def cmd_hotkey(accel):
    if accel is None:
        print(config.hotkey_accel() or "(default: %s)" % DEFAULT_CANDIDATES[0])
        return 0

    config.set_hotkey(accel)
    print("Hotkey set to %s" % accel)
    _restart_daemon()
    print("Daemon restarted. If that combination could not be grabbed it falls "
          "back to another; confirm with:\n  clipboard-history --config")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="clipboard-history",
        description="Windows-style clipboard history. With no arguments, opens the popup.",
    )
    parser.add_argument("--daemon", action="store_true",
                        help="run the background daemon (normally started at login)")
    parser.add_argument("--config", action="store_true",
                        help="show the current settings and where to change them")
    parser.add_argument("--restart", action="store_true",
                        help="restart the daemon, e.g. after editing config.ini by hand")
    parser.add_argument("--hotkey", nargs="?", const=None, default=argparse.SUPPRESS,
                        metavar="ACCEL",
                        help="set the hotkey, e.g. '<Super>v'; with no value, print the current one")
    args = parser.parse_args(argv)

    if "hotkey" in vars(args):
        return cmd_hotkey(args.hotkey)

    if args.config:
        return cmd_config()

    if args.restart:
        _restart_daemon()
        print("Daemon restarted.")
        return 0

    if args.daemon:
        from .daemon import main as daemon_main
        return daemon_main()

    from .client import main as client_main
    return client_main()


if __name__ == "__main__":
    sys.exit(main() or 0)
