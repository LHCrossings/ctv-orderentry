"""Repair the dates of RPM Thunder Valley Est 11146 (contracts 3359 CVC and 3360 SFO), Q1 2027.

Lee, 2026-12-23: "contracts 3359 and 3360 entered wrong - with 2026 finish dates". The orders run
12/28/26 - 3/28/27 with year-less week columns 12/28, 1/4 ... 3/22. The parser gave every column
the year of the flight START, so the January to March weeks were written as 2026: every line sits
in 1/18/2026 - 3/28/2026 and the header shows the same span.

The parser is fixed (a column whose month falls back by half a year or more is the New Year).
This script re-parses each order and uses the automation's own plan as the oracle: the contract's
lines, in entry order, must match the plan one for one on line number, spot count and rate; then,
in one transaction:
  * line DATA_INIZIO / DATESTART / DATA_FINE / DATEEND -> the plan's dates, ROWSTATUS 0;
  * header DATA_INIZIO / DATA_TERMINE -> the first and last line date (what Etere showed, in 2027);
  * program blocks reloaded for the new window (the entry loaded 2026's);
  * ContrattiImportiGiornalieri rebuilt: each line's total spread evenly over its active days.
Nothing is placed on these lines (asserted), so no spot moves.

Dry run by default (ROLLBACK); --apply commits and re-verifies from a fresh connection.
A restore .sql is written to logs/ before any write.
"""

import contextlib
import io
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "browser_automation"))
from browser_automation.etere_direct_client import EtereDirectClient, connect  # noqa: E402
from browser_automation.parsers.rpm_parser import parse_rpm_pdf  # noqa: E402
from browser_automation.rpm_automation import _consolidate_weeks  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "rpm"
# contract id -> (market, order file)
CONTRACTS = {
    3359: ("CVC", "rpm_tvc_11146_cvc_2701.pdf"),
    3360: ("SFO", "rpm_tvc_11146_sfo_2701.pdf"),
}
FLIGHT = (date(2026, 12, 28), date(2027, 3, 28))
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


def active_dates(d0: date, d1: date, bits) -> list[date]:
    out, d = [], d0
    while d <= d1:
        if bits[d.weekday()]:
            out.append(d)
        d += timedelta(days=1)
    return out


def plan_for(pdf: Path, market: str) -> list[dict]:
    with contextlib.redirect_stdout(io.StringIO()):
        order, lines = parse_rpm_pdf(str(pdf))
    assert order is not None and order.market == market, (pdf.name, order and order.market)
    assert (order.flight_start, order.flight_end) == FLIGHT
    assert order.estimate_number == "11146", order.estimate_number
    out = []
    for line in lines:
        for start, end, _spw, total in _consolidate_weeks(
            line.weekly_spots, order.week_dates, order.flight_end
        ):
            out.append(
                {
                    "line": int(line.line_number),
                    "start": start,
                    "end": end,
                    "spots": total,
                    "rate": float(line.rate),
                }
            )
    return out


def main(apply: bool):
    conn = connect()
    cur = conn.cursor()

    # ── match every contract line to the plan ──────────────────────────────────
    work = []
    for ct, (market, fname) in CONTRACTS.items():
        plan = plan_for(FIXTURES / fname, market)
        cur.execute(
            f"SELECT ID_CONTRATTIRIGHE, DESCRIZIONE, N_PASSAGGI, IMPORTO, DATA_INIZIO, DATA_FINE, DATESTART, DATEEND, "
            f"ROWSTATUS, {','.join(DAY_COLS)} FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s ORDER BY ID_CONTRATTIRIGHE",
            (ct,),
        )
        rows = cur.fetchall()
        assert len(rows) == len(plan), f"contract {ct}: {len(rows)} lines, plan has {len(plan)}"
        for r, p in zip(rows, plan):
            num = int(re.match(r"\(Line (\d+)\)", r[1]).group(1))
            assert num == p["line"] and int(r[2]) == p["spots"] and float(r[3]) == p["rate"], (
                f"line {r[0]}: {r[1]!r} x{r[2]} @ {r[3]} vs plan {p}"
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
        f"[PLAN] {len(work)} lines on {len(CONTRACTS)} contracts match the orders; {len(changed)} have wrong dates"
    )
    for w in changed:
        print(
            f"   {w['ct']} {w['id']} {w['desc'][:40]:40} {w['old'][0]:%m/%d/%Y}-{w['old'][1]:%m/%d/%Y}"
            f" -> {w['start']:%m/%d/%Y}-{w['end']:%m/%d/%Y}"
        )

    headers = {}
    for ct in CONTRACTS:
        cur.execute(
            "SELECT DATA_INIZIO, DATA_TERMINE, DATA_ACQUISIZIONE FROM CONTRATTITESTATA WHERE ID_CONTRATTITESTATA=%s",
            (ct,),
        )
        old = cur.fetchone()
        ws = [w for w in work if w["ct"] == ct]
        headers[ct] = {
            "old": old,
            "start": min(w["start"] for w in ws),
            "end": max(w["end"] for w in ws),
        }
        print(
            f"   header {ct}: {old[0]:%m/%d/%Y}-{old[1]:%m/%d/%Y} -> "
            f"{headers[ct]['start']:%m/%d/%Y}-{headers[ct]['end']:%m/%d/%Y} (acquired {old[2]:%m/%d/%Y} kept)"
        )

    # ── restore file ────────────────────────────────────────────────
    restore = [
        f"-- restore for RPM Thunder Valley 11146 date repair, generated {date.today()} - run as one batch",
        "BEGIN TRAN;",
    ]
    for ct, h in headers.items():
        restore.append(
            f"UPDATE CONTRATTITESTATA SET DATA_INIZIO={lit(h['old'][0])}, DATA_TERMINE={lit(h['old'][1])} "
            f"WHERE ID_CONTRATTITESTATA={ct};"
        )
    for w in work:
        o = w["old"]
        restore.append(
            f"UPDATE CONTRATTIRIGHE SET DATA_INIZIO={lit(o[0])}, DATA_FINE={lit(o[1])}, DATESTART={lit(o[2])}, "
            f"DATEEND={lit(o[3])}, ROWSTATUS={lit(o[4])} WHERE ID_CONTRATTIRIGHE={w['id']};"
        )
    before_blocks = {}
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
    rpath = ROOT / "logs" / f"rpm-tvc-11146-dates-restore-{date.today():%Y%m%d}.sql"
    rpath.parent.mkdir(exist_ok=True)
    rpath.write_text("\n".join(restore) + "\n")
    print(f"[BACKUP] {rpath}")

    cur.execute(
        f"SELECT f.ID_CONTRATTIRIGHE, f.ID_FASCE, b.Name FROM CONTRATTIFASCE f "
        f"LEFT JOIN traffic_block b ON b.id_trafficblock=f.ID_FASCE WHERE f.ID_CONTRATTIRIGHE IN ({ids})"
    )
    for lid, fid, name in cur.fetchall():
        before_blocks.setdefault(lid, {})[fid] = name

    # ── writes (one transaction) ────────────────────────────────────────────
    for ct, h in headers.items():
        cur.execute(
            "UPDATE CONTRATTITESTATA SET DATA_INIZIO=%s, DATA_TERMINE=%s WHERE ID_CONTRATTITESTATA=%s",
            (h["start"], h["end"], ct),
        )
        assert cur.rowcount == 1
    for w in work:
        cur.execute(
            "UPDATE CONTRATTIRIGHE SET DATA_INIZIO=%s, DATESTART=%s, DATA_FINE=%s, DATEEND=%s, ROWSTATUS=0 "
            "WHERE ID_CONTRATTIRIGHE=%s",
            (w["start"], w["start"], w["end"], w["end"], w["id"]),
        )
        assert cur.rowcount == 1

    client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
    for w in work:
        with contextlib.redirect_stdout(io.StringIO()):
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

    # ── block diff: the 2026 window's blocks against the 2027 window's ──────────
    cur.execute(
        f"SELECT f.ID_CONTRATTIRIGHE, f.ID_FASCE, b.Name FROM CONTRATTIFASCE f "
        f"LEFT JOIN traffic_block b ON b.id_trafficblock=f.ID_FASCE WHERE f.ID_CONTRATTIRIGHE IN ({ids})"
    )
    after_blocks = {}
    for lid, fid, name in cur.fetchall():
        after_blocks.setdefault(lid, {})[fid] = name
    print("[BLOCKS] per line, 2026 window -> 2027 window")
    for w in work:
        b0 = before_blocks.get(w["id"], {})
        b1 = after_blocks.get(w["id"], {})
        gone = sorted(str(b0[k]) for k in b0.keys() - b1.keys())
        new = sorted(str(b1[k]) for k in b1.keys() - b0.keys())
        note = "same" if not gone and not new else f"-{gone} +{new}"
        print(f"   {w['ct']} {w['id']} {w['desc'][:38]:38} {len(b0)} -> {len(b1)}  {note}")

    verify(cur, work, headers, "in-txn")
    if apply:
        conn.commit()
        print("[COMMIT] committed")
    else:
        conn.rollback()
        print("[DRY RUN] rolled back - rerun with --apply")
    conn.close()
    if apply:
        c2 = connect()
        verify(c2.cursor(), work, headers, "fresh connection")
        c2.close()


def verify(cur, work, headers, label):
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
    for ct, h in headers.items():
        ws = [w for w in work if w["ct"] == ct]
        cur.execute(
            "SELECT DATA_INIZIO, DATA_TERMINE FROM CONTRATTITESTATA WHERE ID_CONTRATTITESTATA=%s",
            (ct,),
        )
        hs, he = cur.fetchone()
        if (hs.date(), he.date()) != (h["start"], h["end"]):
            bad.append((ct, "header", hs, he))
        cur.execute(
            "SELECT COUNT(*) FROM CONTRATTIFASCE WHERE ID_CONTRATTIRIGHE IN (%s)"
            % ",".join(str(w["id"]) for w in ws)
        )
        print(
            f"[VERIFY {label}] {ct}: header {hs:%m/%d/%Y}-{he:%m/%d/%Y}, {len(ws)} lines, "
            f"{sum(int(round(w['total'])) for w in ws):,} dollars, {cur.fetchone()[0]} blocks"
        )
    if bad:
        for b in bad:
            print("   BAD", b)
        raise SystemExit(f"[VERIFY {label}] FAILED")
    print(f"[VERIFY {label}] OK")


if __name__ == "__main__":
    main("--apply" in sys.argv)
