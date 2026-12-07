"""A :30 order that airs as :15s (Lee, 2026-12-07).

An AE can sell a :30 schedule and then traffic :15 creatives on it. For Etere
one ordered :30 is then TWO :15 spots at HALF the rate: the contract's dollars
and airtime stay the same, the spot count doubles.

The gather asks once per order ("Is Aki assigning :15 traffic to a :30
order?"). A yes sets ``thirty_as_two_fifteens`` in the gathered inputs; the
processing service switches this module on for that order and
``EtereDirectClient.add_contract_line`` converts every :30 line it writes, so
no parser needs its own code. The backwrite's view of the order is converted
with the same arithmetic (``convert_detail``).

Not converted: lines of any other length, and position-locked or linked lines
(bookend, billboard, linked spot, hidden services line) — two :15s are not a
bookend pair.
"""

from __future__ import annotations

import re
from contextlib import contextmanager

INPUT_KEY = "thirty_as_two_fifteens"

_active = False


def is_active() -> bool:
    return _active


@contextmanager
def active(flag: bool):
    """Switch the conversion on for one order's entry, and always off after."""
    global _active
    previous = _active
    _active = bool(flag)
    try:
        yield
    finally:
        _active = previous


def wanted(order_input) -> bool:
    return isinstance(order_input, dict) and bool(order_input.get(INPUT_KEY))


def seconds_of(duration) -> int | None:
    """Spot length in seconds from any spelling a parser uses
    (30, '30', ':30', ':30s', '30 seconds', '00:00:30:00'); None when unreadable."""
    if isinstance(duration, (int, float)):
        return int(duration)
    s = str(duration or "").strip()
    if s.count(":") >= 2:
        parts = s.split(":")
        try:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except ValueError:
            return None
    m = re.search(r"\d+", s)
    return int(m.group()) if m else None


def split(total_spots, spots_per_week, max_daily_run, rate):
    """(total_spots, spots_per_week, max_daily_run, rate) of the :15 line.

    Counts double and the rate halves at FULL precision (Etere's rate column is
    money, 4 decimals), so spots x rate is the ordered amount to the cent.
    """
    return (
        int(total_spots) * 2,
        int(spots_per_week or 0) * 2,
        None if max_daily_run is None else int(max_daily_run) * 2,
        float(rate) / 2,
    )


def _convert_line(ln: dict) -> bool:
    if seconds_of(ln.get("duration")) != 30:
        return False
    ln["duration"] = "15"
    if isinstance(ln.get("weekly_spots"), list):
        ln["weekly_spots"] = [w * 2 if isinstance(w, (int, float)) else w for w in ln["weekly_spots"]]
    if isinstance(ln.get("total_spots"), (int, float)):
        ln["total_spots"] = ln["total_spots"] * 2
    if isinstance(ln.get("rate"), (int, float)):
        ln["rate"] = ln["rate"] / 2
    return True


def convert_detail(detail: dict) -> dict:
    """Convert a parser-bridge order detail in place: every :30 line becomes a
    :15 line with doubled spots at half the rate; spot totals are re-added.
    Money totals do not change."""
    if not isinstance(detail, dict) or detail.get("error"):
        return detail
    changed = 0
    for holder in [detail, *(detail.get("sub_orders") or [])]:
        lines = holder.get("lines") or []
        n = sum(1 for ln in lines if isinstance(ln, dict) and _convert_line(ln))
        if n and lines and all(isinstance(ln.get("total_spots"), (int, float)) for ln in lines):
            holder["total_spots"] = sum(ln["total_spots"] for ln in lines)
        changed += n
    if detail.get("sub_orders"):
        subs = [s.get("total_spots") for s in detail["sub_orders"]]
        if all(isinstance(t, (int, float)) for t in subs):
            detail["total_spots"] = sum(subs)
    if changed:
        detail.setdefault("warnings", []).append(
            f"{changed} :30 line(s) shown as :15s at double the spots and half the rate "
            f"(:15 traffic on a :30 order)"
        )
    return detail


def thirty_second_lines(detail: dict) -> int | None:
    """How many :30 lines the order has; None when the detail cannot say."""
    if not isinstance(detail, dict) or detail.get("error"):
        return None
    lines = list(detail.get("lines") or [])
    for so in detail.get("sub_orders") or []:
        lines.extend(so.get("lines") or [])
    if not lines:
        return None
    secs = [seconds_of(ln.get("duration")) for ln in lines if isinstance(ln, dict)]
    if any(s is None for s in secs):
        return None
    return sum(1 for s in secs if s == 30)
