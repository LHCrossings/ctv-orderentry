"""Admerasia McValue December 2026: apply the corrected ISCI codes (Admerasia emails, 2026-11-30).

Contracts 3265 (SEA Chinese), 3266 (SEA Vietnamese), 3267 (SFO Vietnamese).
Each spot keeps its AM / ROD role; only the creative changes:

  AM  VIE  MCIV118526VH -> MCIV133526VH
  AM  MAN  MCIM120526VH -> MCIM135526VH  (spot in a Mandarin window)
  AM  CAN  MCIM120526VH -> MCIC101526VH  (spot in a Cantonese window)
  ROD CAN  MCIM090526VH -> MCIC074526VH  (spot in a Cantonese window; only when the
                                           asset is in Etere, else reported and left)

Dry run by default (the transaction is rolled back). --apply commits, writes a restore
.sql first, and reads the result back from a fresh connection. Safe to run again.
"""
import argparse
import collections
import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from browser_automation import language_windows as lw  # noqa: E402
from browser_automation.etere_direct_client import connect  # noqa: E402
from business_logic.services.tpalinse_assign import ASSIGN_COLUMNS, assign_creative  # noqa: E402

CONTRACTS = (3265, 3266, 3267)
SEA = 5
OLD_AM_VIE, OLD_AM_MAN, ROD_MAN = "MCIV118526VH", "MCIM120526VH", "MCIM090526VH"
NEW_AM = {"Vietnamese": "MCIV133526VH", "Mandarin": "MCIM135526VH", "Cantonese": "MCIC101526VH"}
ROD_CAN = "MCIC074526VH"

SPOTS_SQL = """
SELECT tp.ID_TPALINSE, cr.ID_CONTRATTITESTATA, cr.ID_CONTRATTIRIGHE, tp.DATA, tp.ORA,
       tp.COD_USER, tp.ID_FILMATI, RTRIM(f.COD_PROGRA), tp.STATUS
FROM CONTRATTIRIGHE cr
JOIN trafficPalinse tr ON tr.ID_ContrattiRighe = cr.ID_CONTRATTIRIGHE
JOIN TPALINSE tp ON tp.ID_TPALINSE = tr.id_tpalinse AND tp.LIVELLO = 0
LEFT JOIN FILMATI f ON f.ID_FILMATI = tp.ID_FILMATI
WHERE cr.ID_CONTRATTITESTATA IN (3265, 3266, 3267)
ORDER BY cr.ID_CONTRATTITESTATA, tp.DATA, tp.ORA
"""


def _filmati_id(cur, code):
    cur.execute("SELECT ID_FILMATI FROM FILMATI WHERE RTRIM(COD_PROGRA) = %s", (code,))
    rows = cur.fetchall()
    if len(rows) > 1:
        raise SystemExit(f"{code}: {len(rows)} FILMATI rows, pick by hand")
    return rows[0][0] if rows else None


def _language(row):
    langs = lw.classify_language_frames(row[3].strftime("%A"), int(row[4]), row[5])
    if len(langs) != 1:
        raise SystemExit(f"spot {row[0]} {row[3]:%m/%d} is in {langs or 'no'} language window")
    return langs[0]


def plan(cur):
    """Return (changes, waiting, line_languages). A change is (tp_id, contract, line, old, new)."""
    ids = {code: _filmati_id(cur, code) for code in [*NEW_AM.values(), ROD_CAN]}
    for code in NEW_AM.values():
        if ids[code] is None:
            raise SystemExit(f"{code} is not in Etere")
    cur.execute(SPOTS_SQL)
    changes, waiting, line_langs = [], [], collections.defaultdict(set)
    for row in cur.fetchall():
        tp_id, contract, line, _, _, _, _, code, status = row
        if contract == 3265:
            lang = _language(row)
        else:
            lang = "Vietnamese"
        line_langs[line].add(lang)
        new = None
        if code in (OLD_AM_VIE, OLD_AM_MAN):
            new = NEW_AM[lang]
        elif code == ROD_MAN and lang == "Cantonese":
            new = ROD_CAN
        if new is None:
            continue
        if status in ("Q", "D", "A"):
            raise SystemExit(f"spot {tp_id} has status {status}: it aired, stop")
        if ids[new] is None:
            waiting.append((tp_id, contract, line, code, new))
        else:
            changes.append((tp_id, contract, line, code, new, ids[new]))
    return changes, waiting, line_langs, ids


def fix_pools(cur, line_langs, ids):
    """Each line's pool: drop the superseded AM cut, add the corrected cut(s) for its languages."""
    old_ids = [_filmati_id(cur, OLD_AM_VIE), _filmati_id(cur, OLD_AM_MAN)]
    rod_man = _filmati_id(cur, ROD_MAN)
    for line, langs in sorted(line_langs.items()):
        cur.execute(
            "DELETE FROM CONTRATTIFILMATI WHERE ID_CONTRATTIRIGHE = %s AND ID_FILMATI IN (%s, %s)",
            (line, *old_ids),
        )
        want = [ids[NEW_AM[lang]] for lang in sorted(langs)]
        if "Cantonese" in langs and ids[ROD_CAN] is not None:
            want.append(ids[ROD_CAN])
            if langs == {"Cantonese"}:
                cur.execute(
                    "DELETE FROM CONTRATTIFILMATI WHERE ID_CONTRATTIRIGHE = %s AND ID_FILMATI = %s",
                    (line, rod_man),
                )
        for fid in want:
            cur.execute(
                "SELECT 1 FROM CONTRATTIFILMATI WHERE ID_CONTRATTIRIGHE = %s AND ID_FILMATI = %s",
                (line, fid),
            )
            if not cur.fetchone():
                cur.execute(
                    "INSERT INTO CONTRATTIFILMATI (ID_CONTRATTIRIGHE, ID_FILMATI, PERCROTATION) "
                    "VALUES (%s, %s, 0)",
                    (line, fid),
                )


def summary(cur):
    cur.execute(SPOTS_SQL)
    count = collections.Counter((r[1], r[7]) for r in cur.fetchall())
    return sorted(count.items())


def write_restore(cur, changes, path):
    cols = ", ".join(ASSIGN_COLUMNS)
    lines = []
    for tp_id, *_ in changes:
        cur.execute(f"SELECT {cols} FROM TPALINSE WHERE ID_TPALINSE = %s", (tp_id,))
        vals = cur.fetchone()
        sets = ", ".join(
            f"{c} = " + ("NULL" if v is None else str(v) if isinstance(v, (int, float))
                         else "'" + str(v).replace("'", "''") + "'")
            for c, v in zip(ASSIGN_COLUMNS, vals)
        )
        lines.append(f"UPDATE TPALINSE SET {sets} WHERE ID_TPALINSE = {tp_id};")
    path.write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    conn = connect()
    cur = conn.cursor()
    changes, waiting, line_langs, ids = plan(cur)

    print("BEFORE:")
    for (contract, code), n in summary(cur):
        print(f"  {contract}  {code}  {n}")
    tally = collections.Counter((c[1], c[3], c[4]) for c in changes)
    print(f"\n{len(changes)} spot(s) to change:")
    for (contract, old, new), n in sorted(tally.items()):
        print(f"  {contract}  {old} -> {new}  {n}")
    if waiting:
        print(f"\n{len(waiting)} spot(s) wait for {ROD_CAN} (not in Etere), left as they are.")

    if args.apply and changes:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        restore = ROOT / "logs" / f"mcvalue-2612-isci-restore-{stamp}.sql"
        write_restore(cur, changes, restore)
        print(f"\nrestore file: {restore}")

    for tp_id, _, _, _, new, fid in changes:
        if not assign_creative(cur, tp_id, fid):
            conn.rollback()
            raise SystemExit(f"{new}: no copy to bind, nothing written")
    fix_pools(cur, line_langs, ids)

    left, still_waiting, _, _ = plan(cur)
    if left or len(still_waiting) != len(waiting):
        conn.rollback()
        raise SystemExit(f"verify failed: {len(left)} spot(s) still to change, rolled back")
    after = summary(cur)
    print("\nAFTER (in transaction):")
    for (contract, code), n in after:
        print(f"  {contract}  {code}  {n}")

    if not args.apply:
        conn.rollback()
        print("\nDRY RUN: rolled back. Use --apply to write.")
        return
    conn.commit()
    conn.close()
    fresh = connect()
    if summary(fresh.cursor()) != after:
        raise SystemExit("READBACK MISMATCH on a fresh connection")
    print("\nAPPLIED. Fresh-connection readback matches.")


if __name__ == "__main__":
    main()
