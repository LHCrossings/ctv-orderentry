"""Repair the line dates of Daviselen Toyota 1776-1779 (contracts 3296-3299), January 2027.

Lee, 2026-12-10: "it entered 2026 end dates so nothing is really placing right". The IOs run
DEC28/26 - JAN31/27. The parser gave every week column the year of the period's START, so the
January weeks were written as January 2026: lines ended before they began (12/28/2026 ->
1/31/2026) or sat wholly in January 2026. Estimates 1788/1789 (1/11 - 1/31/2027) are right.

The parser is fixed (the year rolls forward when a column reads earlier than the one before
it). This script re-parses each IO and uses the automation's own plan as the oracle: the
contract's lines, in entry order, must match the plan's ranges one for one on description
line number and spot count; then, in one transaction:
  * DATA_INIZIO / DATESTART / DATA_FINE / DATEEND -> the plan's dates, ROWSTATUS 0;
  * program blocks reloaded for the new window (the old window loaded none, or January 2026's);
  * ContrattiImportiGiornalieri rebuilt: each paid line's total spread evenly over its
    active days in the window (Etere's shape; it wrote none for a reversed window and
    wrote no rows for $0 lines).
Nothing is placed on these lines (asserted), so no spot moves.

Dry run by default (ROLLBACK); --apply commits and re-verifies from a fresh connection.
A restore .sql is written to logs/ before any write.
"""

import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from browser_automation.etere_direct_client import EtereDirectClient, connect  # noqa: E402
from browser_automation.parsers.daviselen_parser import (  # noqa: E402
    analyze_weekly_distribution,
    parse_daviselen_pdf,
)

ORDERS = Path("/mnt/c/Work Temp/!New/!Orders")
# contract id -> (estimate, IO file)
CONTRACTS = {
    3296: ("1776", "Order# 00034417-000 For  CLAN,DSCT,NCA,1776,CASH.pdf"),
    3297: ("1777", "Order# 00034420-000 For  CLAN,DSCT,NCA,1777,CASH.pdf"),
    3298: ("1778", "Order# 00034422-000 For  CLAN,DSCT,NCA,1778,CASH.pdf"),
    3299: ("1779", "Order# 00034425-000 For  CLAN,DSCT,NCA,1779,CASH.pdf"),
}
FLIGHT = (date(2026, 12, 28), date(2027, 1, 31))
DAY_COLS = ["LUNEDI", "MARTEDI", "MERCOLEDI", "GIOVEDI", "VENERDI", "SABATO", "DOMENICA"]
CT_IDS = ",".join(map(str, CONTRACTS))


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)) or type(v).__name__ == "Decimal":
        return str(v)
    if hasattr(v, "strftime"):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    return "N'" + str(v).replace("'", "''") + "'"


def mdy(s: str) -> date:
    return datetime.strptime(s, "%m/%d/%Y").date()


def active_dates(d0: date, d1: date, bits) -> list[date]:
    out, d = [], d0
    while d <= d1:
        if bits[d.weekday()]:
            out.append(d)
        d += timedelta(days=1)
    return out


def plan_for(pdf: Path, estimate: str) -> list[dict]:
    order = parse_daviselen_pdf(str(pdf))
    assert order.estimate_number == estimate, (order.estimate_number, estimate)
    assert (mdy(order.flight_start), mdy(order.flight_end)) == FLIGHT
    out = []
    for line in order.lines:
        for g in analyze_weekly_distribution(
            line.weekly_spots, order.week_start_dates, order.flight_end
        ):
            out.append(
                {
                    "line": int(line.line_number),
                    "start": mdy(g["start_date"]),
                    "end": mdy(g["end_date"]),
                    "spots": g["spots"],
                }
            )
    return out


def main(apply: bool):
    conn = connect()
    cur = conn.cursor()

    # ── match every contract line to the plan ──────────────────────────────────
    work = []  # dicts: id, ct, start, end, total, bits + old values
    for ct, (est, fname) in CONTRACTS.items():
        plan = plan_for(ORDERS / fname, est)
        cur.execute(
            f"SELECT ID_CONTRATTIRIGHE, DESCRIZIONE, N_PASSAGGI, IMPORTO, DATA_INIZIO, DATA_FINE, DATESTART, DATEEND, "
            f"ROWSTATUS, {','.join(DAY_COLS)} FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s ORDER BY ID_CONTRATTIRIGHE",
            (ct,),
        )
        rows = cur.fetchall()
        assert len(rows) == len(plan), f"contract {ct}: {len(rows)} lines, plan has {len(plan)}"
        for r, p in zip(rows, plan):
            num = int(re.match(r"\(Line (\d+)\)", r[1]).group(1))
            assert num == p["line"] and int(r[2]) == p["spots"], (
                f"line {r[0]}: {r[1]!r} x{r[2]} vs plan {p}"
            )
            bits = [bool(b) for b in r[9:16]]
            assert active_dates(p["start"], p["end"], bits), f"line {r[0]}: no active day in {p}"
            work.append(
                {
                    "id": r[0],
                    "ct": ct,
                    "desc": r[1],
                    "start": p["start"],
                    "end": p["end"],
                    "total": float(r[2]) * float(r[3]),
                    "bits": bits,
                    "old": r[4:9],
                }
            )
    ids = ",".join(str(w["id"]) for w in work)
    cur.execute(f"SELECT COUNT(*) FROM trafficPalinse WHERE ID_ContrattiRighe IN ({ids})")
    assert cur.fetchone()[0] == 0, "spots are placed on these lines; this script moves none"
    changed = [
        w for w in work if (w["old"][0].date(), w["old"][1].date()) != (w["start"], w["end"])
    ]
    print(
        f"[PLAN] {len(work)} lines on {len(CONTRACTS)} contracts match the IOs; {len(changed)} have wrong dates"
    )
    for w in changed:
        print(
            f"   {w['ct']} {w['id']} {w['desc'][:44]:44} {w['old'][0]:%m/%d/%y}-{w['old'][1]:%m/%d/%y}"
            f" -> {w['start']:%m/%d/%y}-{w['end']:%m/%d/%y}"
        )

    # ── restore file ───────────────────────────────────────────────────────────
    restore = [
        f"-- restore for Daviselen Toyota 2701 date repair, generated {date.today()} — run as one batch",
        "BEGIN TRAN;",
    ]
    for w in work:
        o = w["old"]
        restore.append(
            f"UPDATE CONTRATTIRIGHE SET DATA_INIZIO={lit(o[0])}, DATA_FINE={lit(o[1])}, DATESTART={lit(o[2])}, "
            f"DATEEND={lit(o[3])}, ROWSTATUS={lit(o[4])} WHERE ID_CONTRATTIRIGHE={w['id']};"
        )
    for table, key in (
        ("CONTRATTIFASCE", "ID_CONTRATTIRIGHE"),
        ("ContrattiImportiGiornalieri", "ID_ContrattiRighe"),
    ):
        cur.execute(f"SELECT * FROM {table} WHERE {key} IN ({ids})")
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        ident = (
            cols[0]
            if cols[0].upper().startswith("ID_") and cols[0].upper() != key.upper()
            else None
        )
        restore.append(f"DELETE FROM {table} WHERE {key} IN ({ids});")
        keep = [i for i, c in enumerate(cols) if c != ident]
        for r in rows:
            restore.append(
                f"INSERT INTO {table} ({','.join(cols[i] for i in keep)}) VALUES ({','.join(lit(r[i]) for i in keep)});"
            )
        print(f"[BACKUP] {table}: {len(rows)} rows")
    restore.append("COMMIT;")
    rpath = Path("logs") / f"daviselen-toyota-2701-dates-restore-{date.today():%Y%m%d}.sql"
    rpath.parent.mkdir(exist_ok=True)
    rpath.write_text("\n".join(restore) + "\n")
    print(f"[BACKUP] {rpath}")

    # ── writes (one transaction) ───────────────────────────────────────────────
    for w in work:
        cur.execute(
            "UPDATE CONTRATTIRIGHE SET DATA_INIZIO=%s, DATESTART=%s, DATA_FINE=%s, DATEEND=%s, ROWSTATUS=0 "
            "WHERE ID_CONTRATTIRIGHE=%s",
            (w["start"], w["start"], w["end"], w["end"], w["id"]),
        )
        assert cur.rowcount == 1

    client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
    for w in work:
        w["blocks"] = client.assign_blocks_for_existing_line(w["id"])

    cur.execute(f"DELETE FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe IN ({ids})")
    for w in work:
        if w["total"] == 0:
            continue
        days = active_dates(w["start"], w["end"], w["bits"])
        per = round(w["total"] / len(days), 4)
        amts = [per] * (len(days) - 1) + [round(w["total"] - per * (len(days) - 1), 4)]
        for d, a in zip(days, amts):
            cur.execute(
                "INSERT INTO ContrattiImportiGiornalieri (ID_ContrattiRighe, DATA, IMPORTO) VALUES (%s,%s,%s)",
                (w["id"], d, a),
            )

    verify(cur, work, "in-txn")
    if apply:
        conn.commit()
        print("[COMMIT] committed")
    else:
        conn.rollback()
        print("[DRY RUN] rolled back — rerun with --apply")
    conn.close()
    if apply:
        c2 = connect()
        verify(c2.cursor(), work, "fresh connection")
        c2.close()


def verify(cur, work, label):
    bad = []
    for w in work:
        cur.execute(
            "SELECT DATA_INIZIO, DATA_FINE, DATESTART, DATEEND, ROWSTATUS, "
            "(SELECT COUNT(*) FROM CONTRATTIFASCE f WHERE f.ID_CONTRATTIRIGHE=cr.ID_CONTRATTIRIGHE), "
            "(SELECT ISNULL(SUM(IMPORTO),0) FROM ContrattiImportiGiornalieri c WHERE c.ID_ContrattiRighe=cr.ID_CONTRATTIRIGHE), "
            "(SELECT COUNT(*) FROM ContrattiImportiGiornalieri c WHERE c.ID_ContrattiRighe=cr.ID_CONTRATTIRIGHE "
            "   AND (c.DATA < cr.DATESTART OR c.DATA > cr.DATEEND)) "
            "FROM CONTRATTIRIGHE cr WHERE ID_CONTRATTIRIGHE=%s",
            (w["id"],),
        )
        s, e, fs, fe, status, blocks, cig, cig_out = cur.fetchone()
        ok = (
            s.date() == fs.date() == w["start"]
            and e.date() == fe.date() == w["end"]
            and FLIGHT[0] <= w["start"] <= w["end"] <= FLIGHT[1]
            and status == 0
            and blocks > 0
            and abs(float(cig) - w["total"]) < 0.005
            and cig_out == 0
        )
        if not ok:
            bad.append((w["id"], s, e, fs, fe, status, blocks, cig, cig_out))
    for ct in CONTRACTS:
        ws = [w for w in work if w["ct"] == ct]
        cur.execute(
            "SELECT COUNT(*) FROM CONTRATTIFASCE WHERE ID_CONTRATTIRIGHE IN (%s)"
            % ",".join(str(w["id"]) for w in ws)
        )
        print(
            f"[VERIFY {label}] {ct}: {len(ws)} lines {min(w['start'] for w in ws):%m/%d/%y}-"
            f"{max(w['end'] for w in ws):%m/%d/%y}, ${sum(w['total'] for w in ws):,.2f}, {cur.fetchone()[0]} blocks"
        )
    if bad:
        for b in bad:
            print("   BAD", b)
        raise SystemExit(f"[VERIFY {label}] FAILED")
    print(f"[VERIFY {label}] OK")


if __name__ == "__main__":
    main("--apply" in sys.argv)
