"""Keep only the program blocks that match each contract line's language.

Etere loads every block in a line's days and time window. A Chinese 7p-12a line also gets
the Hmong weekend show, and a Chinese ROS line gets every language. Lee removed those by
hand (12/10/2026). The rule: a block stays when the prefix of its name ("M - ", "Hm - ",
"K- ") is one of the line's cataloged languages (CTV_LineLanguage.LANG, "M/C" = M or C).

A line with no cataloged language is skipped and listed. A line that would keep no block
is not touched. A later change of the line's dates, days or times makes Etere reload all
blocks, so run this again after such a change.

    uv run python3 scripts/trim_blocks_to_line_language.py 3314-3325            # dry run
    uv run python3 scripts/trim_blocks_to_line_language.py 3314-3325 --apply
"""

import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path[:0] = [".", "src"]

_PREFIX = re.compile(r"\s*([A-Za-z]+)\s*-")


def block_prefix(name: str) -> str:
    m = _PREFIX.match(name or "")
    return m.group(1) if m else ""


def keeps(lang: str, block_name: str) -> bool:
    return block_prefix(block_name) in {x.strip() for x in (lang or "").split("/") if x.strip()}


def _contract_ids(arg: str) -> list[int]:
    out = []
    for part in arg.split(","):
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def _lit(v):
    return (
        "NULL"
        if v is None
        else (str(v) if isinstance(v, int) else "N'" + str(v).replace("'", "''") + "'")
    )


def main(argv):
    from browser_automation.etere_direct_client import connect

    ids = _contract_ids(argv[0])
    apply = "--apply" in argv
    marks = ",".join(["%s"] * len(ids))
    conn = connect()
    cur = conn.cursor()
    cur.execute(
        f"""SELECT cr.ID_CONTRATTITESTATA, cr.ID_CONTRATTIRIGHE, cr.DESCRIZIONE, ll.LANG,
                   cf.ID_CONTRATTIFASCE, cf.ID_FASCE, cf.PRICELIST, cf.SELECTEDSEGMENTS, tb.Name
            FROM CONTRATTIRIGHE cr
            LEFT JOIN CTV_LineLanguage ll ON ll.ID_CONTRATTIRIGHE = cr.ID_CONTRATTIRIGHE
            JOIN contrattifasce cf ON cf.ID_CONTRATTIRIGHE = cr.ID_CONTRATTIRIGHE
            LEFT JOIN traffic_block tb ON tb.ID_TrafficBlock = cf.ID_FASCE
            WHERE cr.ID_CONTRATTITESTATA IN ({marks})
            ORDER BY 1, 2, 5""",
        tuple(ids),
    )
    lines: dict = {}
    for cid, lid, desc, lang, cf_id, fascia, pricelist, segs, name in cur.fetchall():
        ln = lines.setdefault(
            lid, {"cid": cid, "desc": desc, "lang": (lang or "").strip(), "keep": [], "drop": []}
        )
        ln["keep" if keeps(ln["lang"], name) else "drop"].append(
            (cf_id, fascia, pricelist, segs, name)
        )

    doomed, skipped = [], []
    for lid, ln in lines.items():
        if not ln["drop"]:
            continue
        if not ln["lang"] or "?" in ln["lang"]:
            skipped.append((ln["cid"], lid, ln["desc"], "no cataloged language"))
            continue
        if not ln["keep"]:
            skipped.append(
                (ln["cid"], lid, ln["desc"], f"language {ln['lang']} matches none of its blocks")
            )
            continue
        gone = Counter(block_prefix(r[4]) or "?" for r in ln["drop"])
        print(
            f"  {ln['cid']} line {lid} {ln['desc']!r} [{ln['lang']}]: keep {len(ln['keep'])}, remove {dict(gone)}"
        )
        doomed.extend((lid, r) for r in ln["drop"])
    for s in skipped:
        print(f"  SKIPPED {s[0]} line {s[1]} {s[2]!r}: {s[3]}")
    print(
        f"{len(doomed)} block row(s) to remove on {len({d[0] for d in doomed})} line(s); {len(skipped)} line(s) skipped"
    )
    if not doomed or not apply:
        conn.rollback()
        print("[DRY RUN] nothing written" if doomed else "nothing to do")
        return 0

    backup = Path("logs") / f"blocks-language-trim-restore-{datetime.now():%Y%m%d-%H%M%S}.sql"
    backup.write_text(
        f"-- restore for the block rows removed from contracts {argv[0]}\nBEGIN TRAN;\n"
        + "".join(
            "INSERT INTO contrattifasce (ID_CONTRATTIRIGHE, ID_FASCE, PRICELIST, SELECTEDSEGMENTS) "
            f"VALUES ({lid}, {_lit(r[1])}, {_lit(r[2])}, {_lit(r[3])});  -- {r[4]}\n"
            for lid, r in doomed
        )
        + "COMMIT;\n"
    )
    print("[BACKUP]", backup)
    cf_ids = [r[0] for _, r in doomed]
    removed = 0
    for i in range(0, len(cf_ids), 500):
        chunk = cf_ids[i : i + 500]
        cur.execute(
            f"DELETE FROM contrattifasce WHERE ID_CONTRATTIFASCE IN ({','.join(['%s'] * len(chunk))})",
            tuple(chunk),
        )
        removed += cur.rowcount
    if removed != len(cf_ids):
        conn.rollback()
        print(f"[ROLLED BACK] removed {removed}, expected {len(cf_ids)}")
        return 1
    conn.commit()
    conn.close()

    check = connect().cursor()
    check.execute(
        f"""SELECT cr.ID_CONTRATTIRIGHE, ll.LANG, tb.Name FROM CONTRATTIRIGHE cr
            JOIN CTV_LineLanguage ll ON ll.ID_CONTRATTIRIGHE = cr.ID_CONTRATTIRIGHE
            JOIN contrattifasce cf ON cf.ID_CONTRATTIRIGHE = cr.ID_CONTRATTIRIGHE
            LEFT JOIN traffic_block tb ON tb.ID_TrafficBlock = cf.ID_FASCE
            WHERE cr.ID_CONTRATTITESTATA IN ({marks})""",
        tuple(ids),
    )
    rows = check.fetchall()
    wrong = [r for r in rows if not keeps(r[1], r[2])]
    per_line = Counter(r[0] for r in rows)
    empty = [lid for lid in lines if not per_line.get(lid)]
    print(
        f"[VERIFY fresh connection] {len(rows)} block rows left, {len(wrong)} not matching their line, {len(empty)} line(s) with no block"
    )
    return 1 if wrong or empty else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
