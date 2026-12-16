"""Agency ISCI corrections for Admerasia IOs.

An Admerasia IO prints its creatives in the ISCI legend. When the agency later says
by email that codes on the IO are wrong, the IO is not re-issued: the email
supersedes the legend. ``data/admerasia_isci_corrections.json`` records each such
email by IO Order Number, and the traffic reader applies it to the legend it read
from the IO before any spot is matched to a creative.

A correction is a map ``ISCI as printed on the IO -> correct ISCI``. The map is
applied to all rows AT THE SAME TIME, never one pair after the other: the December
2026 EVM email moves Big Mac from ...119 to ...149 while ...149 (McNuggets on the
IO) moves to ...148, so a chained replace would put both creatives on ...148.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

CORRECTIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "admerasia_isci_corrections.json"


def load(order_number: str, path: Path | None = None) -> dict | None:
    """The correction entry for one IO Order Number, or None."""
    p = Path(path) if path else CORRECTIONS_PATH
    if not order_number or not p.exists():
        return None
    entry = json.loads(p.read_text(encoding="utf-8")).get(order_number)
    if not entry or not entry.get("replace"):
        return None
    return entry


def apply(legend_rows: list, entry: dict) -> tuple[list, list]:
    """(corrected rows, messages). Raises ValueError when the correction does not fit
    the legend: a code it names is not on the IO, or two rows end with one ISCI."""
    replace = {k.upper(): v.upper() for k, v in entry["replace"].items()}
    printed = {r.isci_code for r in legend_rows}
    absent = sorted(set(replace) - printed)
    if absent:
        raise ValueError(
            f"ISCI correction names {absent}, which the IO legend does not print "
            f"(legend: {sorted(printed)}). The correction is not applied."
        )
    out, msgs = [], []
    for r in legend_rows:
        new = replace.get(r.isci_code, r.isci_code)
        if new != r.isci_code:
            title = getattr(r, "title", "") or getattr(r, "color_name", "")
            msgs.append(f"{title or 'creative'}: IO prints {r.isci_code}, agency says {new}")
            r = copy.copy(r)
            r.isci_code = new
        out.append(r)
    seen: dict = {}
    for r in out:
        key = (getattr(r, "language", None), r.isci_code)
        if key in seen:
            raise ValueError(
                f"ISCI correction gives two creatives the code {r.isci_code}. "
                "The correction is not applied."
            )
        seen[key] = r
    source = entry.get("source", "agency email")
    return out, [f"ISCI correction applied ({source}) — " + "; ".join(msgs)] if msgs else []
