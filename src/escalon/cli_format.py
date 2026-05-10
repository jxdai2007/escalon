"""Stage-line formatting for the escalon CLI.

Format: `[STAGE] message`. Color via colorama; ANSI auto-stripped when stdout
is not a TTY (so piped output is grep-friendly).
"""

from __future__ import annotations

import sys
from typing import TextIO

from colorama import Fore, Style
from colorama import init as _colorama_init

_colorama_init(autoreset=True)

# Stage → color (cyan = info, yellow = decision, green = success, red = fail).
_STAGE_COLORS = {
    "INTROSPECT": Fore.CYAN,
    "BASELINE": Fore.CYAN,
    "DIAGNOSE": Fore.YELLOW,
    "SELECT": Fore.YELLOW,
    "EXECUTE": Fore.GREEN,
    "WINNER": Fore.GREEN + Style.BRIGHT,
    "ERROR": Fore.RED,
}


def format_stage(stage: str, message: str, *, tty: bool) -> str:
    """Return a single formatted line. If tty=False, no ANSI codes."""
    prefix = f"[{stage}]"
    if tty:
        color = _STAGE_COLORS.get(stage, "")
        return f"{color}{prefix}{Style.RESET_ALL} {message}"
    return f"{prefix} {message}"


def emit(stage: str, message: str, *, stream: TextIO | None = None) -> None:
    """Print a formatted stage line to the given stream (default stdout)."""
    out = stream if stream is not None else sys.stdout
    is_tty = bool(getattr(out, "isatty", lambda: False)())
    print(format_stage(stage, message, tty=is_tty), file=out, flush=True)
