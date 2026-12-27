"""Numbers for people: sizes, counts, percentages and dates."""

from __future__ import annotations

import time

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def size(value: float, digits: int = 1) -> str:
    """1536 -> '1.5 KB' (1024-based, like Explorer)."""
    value = float(value)
    unit = 0
    while abs(value) >= 1024 and unit < len(_UNITS) - 1:
        value /= 1024
        unit += 1
    return f"{int(value)} B" if unit == 0 else f"{value:.{digits}f} {_UNITS[unit]}"


def count(value: int) -> str:
    """1234567 -> '1 234 567' (thin spaces read the same in English and Polish)."""
    return f"{value:,}".replace(",", "\u2009")


def percent(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "–"


def date(ts: float) -> str:
    if ts <= 0:
        return "–"
    try:
        return time.strftime("%Y-%m-%d", time.localtime(ts))
    except (OSError, ValueError, OverflowError):  # a broken timestamp on the disk
        return "–"
