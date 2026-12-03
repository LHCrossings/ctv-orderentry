"""One-for-one creative swap: every unaired placement of OLD from a date on gets NEW.

    uv run python scripts/swap_creative.py --old BVFL15E241 --new BVFL15E242 --from 2026-12-03
    ... --apply            commit (a restore .sql is written first)
    ... --contract 2413    only that contract

A spot is the full seven-column assignment (`tpalinse_assign.assign_creative`), never
ID_FILMATI alone (lesson 2026-10-31). Only Idle rows change; a row from the date on that
is no longer Idle stops the run. Lines whose flight reaches the date get NEW in place of
OLD in their rotation pool (CONTRATTIFILMATI), so later placements pick the new cut.

Dry run by default: the transaction is rolled back. Safe to run again.
"""

import argparse
import collections
import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from browser_automation.etere_direct_client import connect  # noqa: E402
from business_logic.services.tpalinse_assign import ASSIGN_COLUMNS, assign_creative  # noqa: E402

SPOTS_SQL = """
SELECT tp.ID_TPALINSE, tp.DATA, tp.COD_USER, tp.STATUS, cr.ID_CONTRATTITESTATA,
       RTRIM(ct.COD_CONTRATTO), cr.ID_CONTRATTIRIGHE
FROM TPALINSE tp
LEFT JOIN trafficPalinse tr ON tr.id_tpalinse = tp.ID_TPALINSE
LEFT JOIN CONTRATTIRIGHE cr ON cr.ID_CONTRATTIRIGHE = tr.ID_ContrattiRighe
LEFT JOIN CONTRATTITESTATA ct ON ct.ID_CONTRATTITESTATA = cr.ID_CONTRATTITESTATA
WHERE tp.LIVELLO = 0 AND tp.ID_FILMATI = %s AND tp.DATA >= %s
ORDER BY tp.DATA, tp.ORA
"""

POOL_SQL = """
SELECT cf.ID_CONTRATTIRIGHE, COUNT(*)
FROM CONTRATTIFILMATI cf
JOIN CONTRATTIRIGHE cr ON cr.ID_CONTRATTIRIGHE = cf.ID_CONTRATTIRIGHE
WHERE cf.ID_FILMATI = %s AND cr.DATA_FINE >= %s {contract}
GROUP BY cf.ID_CONTRATTIRIGHE
"""


def _asset(cur, code):
    cur.execute(
        "SELECT ID_FILMATI, RTRIM(DESCRIZIO), DURATA FROM FILMATI WHERE RTRIM(COD_PROGRA) = %s",
        (code,),
    )
    rows = cur.fetchall()
    if len(rows) != 1:
        raise SystemExit(f"{code}: {len(rows)} asset(s) in Etere, expected exactly one")
    return rows[0]


def spots(cur, filmati_id, start, contract):
    cur.execute(SPOTS_SQL, (filmati_id, start))
    rows = cur.fetchall()
    return [r for r in rows if contract is None or r[4] == contract]


def pool_lines(cur, filmati_id, start, contract):
    extra = f"AND cr.ID_CONTRATTITESTATA = {int(contract)}" if contract else ""
    cur.execute(POOL_SQL.format(contract=extra), (filmati_id, start))
    return dict(cur.fetchall())


def write_restore(cur, tp_ids, pools, old_id, new_id, path):
    cols = ", ".join(ASSIGN_COLUMNS)
    out = []
    for tp_id in tp_ids:
        cur.execute(f"SELECT {cols} FROM TPALINSE WHERE ID_TPALINSE = %s", (tp_id,))
        vals = cur.fetchone()
        sets = ", ".join(
            f"{c} = "
            + (
                "NULL"
                if v is None
                else str(v)
                if isinstance(v, (int, float))
                else "'" + str(v).replace("'", "''") + "'"
            )
            for c, v in zip(ASSIGN_COLUMNS, vals)
        )
        out.append(f"UPDATE TPALINSE SET {sets} WHERE ID_TPALINSE = {tp_id};")
    for line_id in pools:
        out.append(
            f"UPDATE CONTRATTIFILMATI SET ID_FILMATI = {old_id} "
            f"WHERE ID_CONTRATTIRIGHE = {line_id} AND ID_FILMATI = {new_id};"
        )
    path.write_text("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--from", dest="start", required=True, help="first air date, YYYY-MM-DD")
    ap.add_argument("--contract", type=int)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    start = datetime.datetime.strptime(args.start, "%Y-%m-%d").date()

    conn = connect()
    cur = conn.cursor()
    old_id, old_desc, old_dur = _asset(cur, args.old)
    new_id, new_desc, new_dur = _asset(cur, args.new)
    print(f"OLD {old_id}  {old_desc}\nNEW {new_id}  {new_desc}")
    if old_dur != new_dur:
        raise SystemExit(f"lengths differ ({old_dur} vs {new_dur} frames): not a 1:1 swap")

    rows = spots(cur, old_id, start, args.contract)
    busy = [r for r in rows if (r[3] or "").strip() != "I"]
    if busy:
        raise SystemExit(
            f"{len(busy)} spot(s) from {start} are not Idle (first: row {busy[0][0]} "
            f"{busy[0][1]:%m/%d} status {busy[0][3]}); nothing written"
        )
    had_new = len(spots(cur, new_id, start, args.contract))
    pools = pool_lines(cur, old_id, start, args.contract)
    both = set(pools) & set(pool_lines(cur, new_id, start, args.contract))
    if both:
        raise SystemExit(f"lines {sorted(both)} already have both cuts in their pool: check by hand")

    tally = collections.Counter((r[4], r[5], r[2]) for r in rows)
    print(f"\n{len(rows)} spot(s) from {start} carry {args.old}:")
    for (cid, code, market), n in sorted(tally.items(), key=str):
        print(f"  contract {cid} {code}  market {market}  {n}")
    if rows:
        print(f"  dates {rows[0][1]:%m/%d/%Y} to {rows[-1][1]:%m/%d/%Y}")
    print(f"{len(pools)} line pool(s) carry {args.old} ({sum(pools.values())} row(s))")
    if not rows and not pools:
        print("Nothing to do.")
        conn.rollback()
        return

    tp_ids = [r[0] for r in rows]
    if args.apply:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        restore = ROOT / "logs" / f"swap-{args.old}-{args.new}-restore-{stamp}.sql"
        write_restore(cur, tp_ids, pools, old_id, new_id, restore)
        print(f"\nrestore file: {restore}")

    for tp_id in tp_ids:
        if not assign_creative(cur, tp_id, new_id):
            conn.rollback()
            raise SystemExit(f"{args.new}: no copy to bind, nothing written")
    for line_id in pools:
        cur.execute(
            "UPDATE CONTRATTIFILMATI SET ID_FILMATI = %s "
            "WHERE ID_CONTRATTIRIGHE = %s AND ID_FILMATI = %s",
            (new_id, line_id, old_id),
        )

    def check(c):
        left = len(spots(c, old_id, start, args.contract))
        now_new = len(spots(c, new_id, start, args.contract))
        pool_left = len(pool_lines(c, old_id, start, args.contract))
        c.execute(
            "SELECT COUNT(*) FROM TPALINSE WHERE ID_FILMATI = %s AND DATA >= %s AND LIVELLO = 0 "
            "AND (RTRIM(ISNULL(SUPPORTO, '')) = '' OR RTRIM(COD_PROGRA) <> %s)",
            (new_id, start, args.new),
        )
        half = c.fetchone()[0]
        ok = left == 0 and pool_left == 0 and half == 0 and now_new == had_new + len(rows)
        return ok, (left, now_new, pool_left, half)

    ok, state = check(cur)
    print(
        f"\nAFTER (in transaction): {state[0]} spot(s) on {args.old}, {state[1]} on {args.new}, "
        f"{state[2]} pool(s) on {args.old}, {state[3]} half-written row(s)"
    )
    if not ok:
        conn.rollback()
        raise SystemExit("verify failed, rolled back")
    cur.execute(
        "SELECT TOP 1 COD_PROGRA, TITLE, NEWTYPE, SUPPORTO, ASPECT, DURATION_P FROM TPALINSE "
        "WHERE ID_FILMATI = %s AND DATA >= %s AND LIVELLO = 0",
        (new_id, start),
    )
    print(f"  sample row: {tuple(str(v).strip() for v in cur.fetchone())}")

    if not args.apply:
        conn.rollback()
        print("\nDRY RUN: rolled back. Use --apply to write.")
        return
    conn.commit()
    conn.close()
    fresh = connect()
    ok, state = check(fresh.cursor())
    fresh.close()
    print(
        f"\nCOMMITTED. Fresh connection: {state[0]} on {args.old}, {state[1]} on {args.new}, "
        f"{state[2]} pool(s) on {args.old}: {'OK' if ok else 'MISMATCH'}"
    )
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
