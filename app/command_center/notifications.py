"""Optional macOS completion notifications.

``osascript`` is only invoked on macOS, outside tests, and when notifications
are not explicitly disabled. Every other environment returns without doing
anything.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def notifications_enabled() -> bool:
    if os.getenv("AI_SIGNAL_DISABLE_NOTIFICATIONS") == "1":
        return False
    if sys.platform != "darwin":
        return False
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    for arg in sys.argv:
        name = Path(arg).name
        if name.startswith("test_") or name in {"pytest", "py.test"} or "unittest" in arg:
            return False
    return True


def _apple_string(value: str) -> str:
    cleaned = " ".join(str(value).split())
    escaped = cleaned.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def notify(title: str, message: str) -> bool:
    """Show a macOS notification. Returns True only when osascript is launched."""
    if not notifications_enabled():
        return False
    script = f"display notification {_apple_string(message)} with title {_apple_string(title)}"
    try:
        subprocess.run(
            ["osascript", "-e", script],
            check=False,
            timeout=5,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True
