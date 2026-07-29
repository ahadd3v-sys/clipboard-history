"""Helpers for simulating a paste keystroke into whatever window had focus."""
import subprocess


def get_active_window():
    try:
        out = subprocess.run(
            ["xdotool", "getactivewindow"], capture_output=True, text=True, timeout=1
        )
        if out.returncode == 0:
            return out.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return None


def focus_and_paste(window_id):
    if window_id is None:
        return
    try:
        subprocess.run(["xdotool", "windowactivate", "--sync", window_id], timeout=2)
        subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+v"], timeout=2)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
