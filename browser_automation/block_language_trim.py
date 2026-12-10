"""Keep on each contract line only the program blocks of the language the line was bought in.

Etere loads every block in a line's days and time window. A Chinese evening line also gets
the Hmong weekend show, and a language ROS line gets every language; Lee removed those by
hand on every order (12/10/2026). The language is the line's cataloged code
(CTV_LineLanguage.LANG); a block's language is the prefix of its name ("M - ", "Hm - ",
"K- ").

Rules (Lee 12/10/2026):
  * a line with no language, or with a code that names no single language (E = runs
    anywhere, L = a multi-language buy, H), keeps ALL its blocks;
  * Chinese (M/C) keeps Mandarin and Cantonese; South Asian (SA) keeps SA and P, because
    the catalog does not record the Hindi / Punjabi / Both answer;
  * a line is never left without blocks;
  * only the LANGUAGE is decided here. An order for "Vietnamese News" still carries the
    Vietnamese variety and drama blocks; those are removed by hand.

A later change of a line's dates, days or times makes Etere reload every block.
"""

from __future__ import annotations

import re
from collections import Counter

_PREFIX = re.compile(r"\s*([A-Za-z]+)\s*-")

# Codes that do not name one language: the line keeps every block.
_KEEP_ALL = {"", "?", "E", "L", "H"}
_EXTRA = {"SA": {"SA", "P"}}


def block_prefix(name: str) -> str:
    m = _PREFIX.match(name or "")
    return m.group(1).upper() if m else ""


def prefixes_for_code(lang: str | None) -> set[str]:
    """Block prefixes a line of this catalog code keeps; empty = keep every block."""
    parts = [x.strip() for x in (lang or "").split("/")]
    if not parts or any(x.upper() in _KEEP_ALL for x in parts):
        return set()
    out: set[str] = set()
    for x in parts:
        out |= {y.upper() for y in _EXTRA.get(x.upper(), {x})}
    return out


def plan_contract(cursor, contract_id: int) -> list[dict]:
    """One entry per line that has blocks of another language:
    {line_id, description, lang, keep, drop_ids, dropped (Counter by prefix)}."""
    ph = "%s" if type(cursor).__module__.startswith("pymssql") else "?"
    cursor.execute(
        f"""SELECT cr.ID_CONTRATTIRIGHE, cr.DESCRIZIONE, ll.LANG, cf.ID_CONTRATTIFASCE, tb.Name
            FROM CONTRATTIRIGHE cr
            JOIN CTV_LineLanguage ll ON ll.ID_CONTRATTIRIGHE = cr.ID_CONTRATTIRIGHE
            JOIN contrattifasce cf ON cf.ID_CONTRATTIRIGHE = cr.ID_CONTRATTIRIGHE
            LEFT JOIN traffic_block tb ON tb.ID_TrafficBlock = cf.ID_FASCE
            WHERE cr.ID_CONTRATTITESTATA = {ph}
            ORDER BY cr.ID_CONTRATTIRIGHE, cf.ID_CONTRATTIFASCE""",
        (int(contract_id),),
    )
    lines: dict[int, dict] = {}
    for lid, desc, lang, cf_id, name in cursor.fetchall():
        ln = lines.setdefault(
            int(lid),
            {
                "line_id": int(lid),
                "description": (desc or "").strip(),
                "lang": (lang or "").strip(),
                "keep": 0,
                "drop_ids": [],
                "dropped": Counter(),
            },
        )
        wanted = prefixes_for_code(ln["lang"])
        if not wanted or block_prefix(name) in wanted:
            ln["keep"] += 1
        else:
            ln["drop_ids"].append(int(cf_id))
            shown = _PREFIX.match(name or "")
            ln["dropped"][shown.group(1) if shown else "?"] += 1
    return [ln for ln in lines.values() if ln["drop_ids"] and ln["keep"]]


def apply_plan(cursor, plan: list[dict]) -> int:
    """Delete the planned block rows (caller commits). Returns the number removed."""
    ph = "%s" if type(cursor).__module__.startswith("pymssql") else "?"
    ids = [i for ln in plan for i in ln["drop_ids"]]
    for i in range(0, len(ids), 500):
        chunk = ids[i : i + 500]
        cursor.execute(
            f"DELETE FROM contrattifasce WHERE ID_CONTRATTIFASCE IN ({','.join([ph] * len(chunk))})",
            tuple(chunk),
        )
    return len(ids)


def describe(plan: list[dict]) -> list[str]:
    return [
        f"line {ln['line_id']} {ln['description']!r} [{ln['lang']}]: keep {ln['keep']}, "
        f"remove {', '.join(f'{n} {p}' for p, n in sorted(ln['dropped'].items()))}"
        for ln in plan
    ]
