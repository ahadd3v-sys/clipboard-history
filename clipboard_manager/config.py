"""User configuration, read from ~/.config/clipboard-manager/config.ini.

Missing file, missing keys and unparseable values all fall back to the
defaults below, so a damaged config can never stop the daemon starting.
"""
import configparser
import os

CONFIG_DIR = os.path.expanduser("~/.config/clipboard-manager")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.ini")

# Pre-config releases stored the accelerator in a bare file of its own; still
# honoured so an upgrade does not silently reset someone's hotkey.
LEGACY_HOTKEY_PATH = os.path.join(CONFIG_DIR, "hotkey")

MB = 1024 * 1024

DEFAULTS = {
    # Windows keeps 25 clipboard entries; 200 is roomier while still bounded.
    "max_entries": 200,
    # Skip anything huge rather than storing it. Windows applies a comparable
    # 4 MB rule; 10 MB is generous enough for screenshots.
    "max_item_bytes": 10 * MB,
    # Backstop for the case the count cap misses: many medium images that
    # individually pass max_item_bytes but add up.
    "max_total_bytes": 500 * MB,
}


def _read_int(parser, section, option, default):
    try:
        value = parser.getint(section, option)
    except (configparser.Error, ValueError):
        return default
    # A zero or negative cap would empty the history on every copy.
    return value if value > 0 else default


def load():
    """Return the effective settings. Never raises."""
    settings = dict(DEFAULTS)
    parser = configparser.ConfigParser()
    try:
        parser.read(CONFIG_PATH)
    except (configparser.Error, OSError):
        return settings
    for key, default in DEFAULTS.items():
        settings[key] = _read_int(parser, "history", key, default)
    return settings


def hotkey_accel():
    """Configured accelerator, or None to use the built-in candidates."""
    parser = configparser.ConfigParser()
    try:
        parser.read(CONFIG_PATH)
        accel = parser.get("hotkey", "accel", fallback="").strip()
        if accel:
            return accel
    except (configparser.Error, OSError):
        pass
    try:
        with open(LEGACY_HOTKEY_PATH) as f:
            return f.read().strip() or None
    except OSError:
        return None


def set_hotkey(accel):
    """Persist the accelerator, preserving anything else in the file."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    parser = configparser.ConfigParser()
    try:
        parser.read(CONFIG_PATH)
    except (configparser.Error, OSError):
        parser = configparser.ConfigParser()
    if not parser.has_section("hotkey"):
        parser.add_section("hotkey")
    parser.set("hotkey", "accel", accel)
    with open(CONFIG_PATH, "w") as f:
        parser.write(f)
    # config.ini already takes precedence on read; drop the superseded file so
    # there is only one place to look.
    if os.path.exists(LEGACY_HOTKEY_PATH):
        os.remove(LEGACY_HOTKEY_PATH)
