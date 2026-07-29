"""Command line entry point.

Single binary with subcommands rather than several scripts, so that the
packaged /usr/bin/clipboard-history can serve the popup, the background
daemon and configuration alike.
"""
import argparse
import os
import subprocess
import sys

from .hotkey import CONFIG_PATH, DEFAULT_CANDIDATES


def _restart_service():
    """Best-effort restart; the daemon may not be under systemd at all."""
    try:
        subprocess.run(
            ["systemctl", "--user", "restart", "clipboard-manager.service"],
            check=False, timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def cmd_hotkey(accel):
    if accel is None:
        current = "(default: %s)" % DEFAULT_CANDIDATES[0]
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH) as f:
                current = f.read().strip() or current
        print(current)
        return 0

    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        f.write(accel + "\n")
    print("Hotkey set to %s" % accel)
    _restart_service()
    print("Daemon restarted. If it could not grab that combination it will "
          "fall back; check with:\n  systemctl --user status clipboard-manager.service")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="clipboard-history",
        description="Windows-style clipboard history. With no arguments, opens the popup.",
    )
    parser.add_argument("--daemon", action="store_true",
                        help="run the background daemon (normally started by systemd)")
    parser.add_argument("--hotkey", nargs="?", const=None, default=argparse.SUPPRESS,
                        metavar="ACCEL",
                        help="set the hotkey, e.g. '<Super>v'; with no value, print the current one")
    args = parser.parse_args(argv)

    if "hotkey" in vars(args):
        return cmd_hotkey(args.hotkey)

    if args.daemon:
        from .daemon import main as daemon_main
        return daemon_main()

    from .client import main as client_main
    return client_main()


if __name__ == "__main__":
    sys.exit(main() or 0)
