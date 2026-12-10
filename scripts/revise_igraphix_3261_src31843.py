"""Revise iGraphix / Sky River Casino 31843 (contract 3261, `IG SRC 31843 V SF`) to the REV IO.

Lee, 2026-12-10. The revised IO (signed 11/24) doubles the December Vietnamese order:
26 paid + 14 bonus = 40 spots, $2,080.00 net (was 13 + 7 = 20, $1,040.00). Rate unchanged
($80 net, $94.12 gross). Creative totals 28 / 8 / 4 (NP1126 / SRC0925 / JF0127); the
paid/bonus split per creative keeps the shape of the first entry (Lee: "go with your
recommendations").

What changes, all in one transaction (the 20 placed spots are not touched):
  * N_PASSAGGI on the four lines: 13/1/4/2 -> 26/2/8/4;
  * paid line 88649 PASSAGGI_GIORNALIERI 1 -> 2 (20 spots left to air in 12/11-12/23);
  * ROWSTATUS -> 0 (Ready) on all four, so the scheduler places the new spots;
  * ContrattiImportiGiornalieri for the paid line: 26 x $94.12 spread evenly over the same
    days Etere wrote (12/1-12/23);
  * header LISTINO / LISTINOORIGINALE / SCONTATO 1,223.56 -> 2,447.12.

Dry run by default (ROLLBACK); --apply commits and re-verifies from a fresh connection.
A restore .sql is written to logs/ before any write.
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from browser_automation.etere_direct_client import connect  # noqa: E402

CT = 3261
PAID = 88649
# line id -> (old spots, new spots, new max per day)
PLAN = {88649: (13, 26, 2), 88650: (1, 2, 1), 88651: (4, 8, 1), 88652: (2, 4, 1)}
RATE = 94.12
OLD_TOTAL = 1223.56
NEW_TOTAL = round(26 * RATE, 2)  # 2,447.12 gross = $2,080.00 net at 15%
PLACED_BEFORE = 20
IDS = ",".join(map(str, PLAN))


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)) or type(v).__name__ == "Decimal":
        return str(v)
    if hasattr(v, "strftime"):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    return "N'" + str(v).replace("'", "''") + "'"


def main(apply: bool):
    conn = connect()
    cur = conn.cursor()

    # ── preconditions: the contract is still what the plan was made from ───────
    cur.execute(
        f"SELECT ID_CONTRATTIRIGHE, N_PASSAGGI, PASSAGGI_GIORNALIERI, ROWSTATUS, IMPORTO "
        f"FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA={CT} ORDER BY ID_CONTRATTIRIGHE"
    )
    lines = cur.fetchall()
    assert [r[0] for r in lines] == list(PLAN), f"unexpected lines {[r[0] for r in lines]}"
    for r in lines:
        assert int(r[1]) == PLAN[r[0]][0], f"line {r[0]} has {r[1]} spots, expected {PLAN[r[0]][0]}"
    cur.execute(
        f"SELECT LISTINO, LISTINOORIGINALE, SCONTATO FROM CONTRATTITESTATA WHERE ID_CONTRATTITESTATA={CT}"
    )
    h = cur.fetchone()
    assert all(abs(float(v) - OLD_TOTAL) < 0.005 for v in h), f"header totals {h}"
    cur.execute(f"SELECT COUNT(*) FROM trafficPalinse WHERE ID_ContrattiRighe IN ({IDS})")
    assert cur.fetchone()[0] == PLACED_BEFORE

    # ── restore file ───────────────────────────────────────────────────────────
    restore = [f"-- restore for contract {CT} revision, generated {date.today()} — run as one batch", "BEGIN TRAN;"]
    for r in lines:
        restore.append(
            f"UPDATE CONTRATTIRIGHE SET N_PASSAGGI={lit(r[1])}, PASSAGGI_GIORNALIERI={lit(r[2])}, "
            f"ROWSTATUS={lit(r[3])} WHERE ID_CONTRATTIRIGHE={r[0]};"
        )
    restore.append(
        f"UPDATE CONTRATTITESTATA SET LISTINO={lit(h[0])}, LISTINOORIGINALE={lit(h[1])}, SCONTATO={lit(h[2])} "
        f"WHERE ID_CONTRATTITESTATA={CT};"
    )
    cur.execute(
        f"SELECT ID_ContrattiImportiGiornalieri, IMPORTO FROM ContrattiImportiGiornalieri "
        f"WHERE ID_ContrattiRighe={PAID} ORDER BY DATA"
    )
    cig = cur.fetchall()
    for r in cig:
        restore.append(
            f"UPDATE ContrattiImportiGiornalieri SET IMPORTO={lit(r[1])} WHERE ID_ContrattiImportiGiornalieri={r[0]};"
        )
    restore.append("COMMIT;")
    rpath = Path("logs") / f"igraphix-{CT}-revision-restore-{date.today():%Y%m%d}.sql"
    rpath.parent.mkdir(exist_ok=True)
    rpath.write_text("\n".join(restore) + "\n")
    print(f"[BACKUP] {rpath} ({len(cig)} day-revenue rows)")

    # ── writes (one transaction) ───────────────────────────────────────────────
    for lid, (_old, new, cap) in PLAN.items():
        cur.execute(
            "UPDATE CONTRATTIRIGHE SET N_PASSAGGI=%s, PASSAGGI_GIORNALIERI=%s, ROWSTATUS=0 WHERE ID_CONTRATTIRIGHE=%s",
            (new, cap, lid),
        )
        assert cur.rowcount == 1
        print(f"[LINE] {lid}: {_old} -> {new} spots, max {cap}/day, Ready")

    per = round(NEW_TOTAL / len(cig), 4)
    amts = [per] * (len(cig) - 1) + [round(NEW_TOTAL - per * (len(cig) - 1), 4)]
    for (cid, _), a in zip(cig, amts):
        cur.execute(
            "UPDATE ContrattiImportiGiornalieri SET IMPORTO=%s WHERE ID_ContrattiImportiGiornalieri=%s", (a, cid)
        )
        assert cur.rowcount == 1
    print(f"[IMPORTI] line {PAID}: ${NEW_TOTAL:,.2f} over {len(cig)} days")

    cur.execute(
        f"UPDATE CONTRATTITESTATA SET LISTINO=%s, LISTINOORIGINALE=%s, SCONTATO=%s WHERE ID_CONTRATTITESTATA={CT}",
        (NEW_TOTAL, NEW_TOTAL, NEW_TOTAL),
    )
    assert cur.rowcount == 1
    print(f"[HEADER] total ${OLD_TOTAL:,.2f} -> ${NEW_TOTAL:,.2f}")

    verify(cur, "in-txn")
    if apply:
        conn.commit()
        print("[COMMIT] committed")
    else:
        conn.rollback()
        print("[DRY RUN] rolled back — rerun with --apply")
    conn.close()
    if apply:
        c2 = connect()
        verify(c2.cursor(), "fresh connection")
        c2.close()


def verify(cur, label):
    cur.execute(
        f"SELECT ID_CONTRATTIRIGHE, N_PASSAGGI, PASSAGGI_GIORNALIERI, ROWSTATUS, IMPORTO, ID_BOOKINGCODE "
        f"FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA={CT} ORDER BY ID_CONTRATTIRIGHE"
    )
    rows = cur.fetchall()
    lines_ok = len(rows) == len(PLAN) and all(
        int(r[1]) == PLAN[r[0]][1] and int(r[2]) == PLAN[r[0]][2] and int(r[3]) == 0 for r in rows
    )
    paid = sum(int(r[1]) for r in rows if r[5] == 2)
    bonus = sum(int(r[1]) for r in rows if r[5] == 10)
    money = sum(int(r[1]) * float(r[4]) for r in rows)
    cur.execute(f"SELECT SUM(IMPORTO), COUNT(*) FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe IN ({IDS})")
    cig, cign = cur.fetchone()
    cur.execute(
        f"SELECT LISTINO, LISTINOORIGINALE, SCONTATO FROM CONTRATTITESTATA WHERE ID_CONTRATTITESTATA={CT}"
    )
    h = cur.fetchone()
    cur.execute(f"SELECT COUNT(*) FROM trafficPalinse WHERE ID_ContrattiRighe IN ({IDS})")
    placed = cur.fetchone()[0]
    print(
        f"[VERIFY {label}] paid {paid} bonus {bonus} lines ${money:,.2f} | importi ${float(cig):,.2f} in {cign} rows | "
        f"header {[float(v) for v in h]} | placed {placed}"
    )
    ok = (
        lines_ok
        and paid == 26
        and bonus == 14
        and abs(money - NEW_TOTAL) < 0.005
        and abs(float(cig) - NEW_TOTAL) < 0.005
        and all(abs(float(v) - NEW_TOTAL) < 0.005 for v in h)
        and placed == PLACED_BEFORE
    )
    if not ok:
        raise SystemExit(f"[VERIFY {label}] FAILED")
    print(f"[VERIFY {label}] OK")


if __name__ == "__main__":
    main("--apply" in sys.argv)
