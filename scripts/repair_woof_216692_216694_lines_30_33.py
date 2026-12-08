"""Put WL Tatari Woof 216692 (contract 3112, :15) and 216694 (contract 3113, :30) lines 30-33
back to the order as WorldLink sent it (Lee 12/9: the client asked to revert the hand changes).

For every market line of IO lines 30-33 (week of 12/9-12/13):
  N_PASSAGGI           = the IO's units for that line (the hand edit had trimmed it)
  PASSAGGI_GIORNALIERI = 0 (no cap per day)
  PASSAGGI_SETTIMANALI = unchanged (asserted equal to the IO's units)
  Interv_Committente   = 5 min, INTERVALLO (order) = 15 min, INTERV_CONTRATTO (event) = 0
  ROWSTATUS            = 0 (Ready)
Day revenue (ContrattiImportiGiornalieri) is rebuilt for the paid market line of each IO line,
and the header totals are refreshed from the lines.

Dry run by default (everything is written, verified, and rolled back); --apply commits.
A restore .sql of the old values is written to logs/ before the commit.
"""

import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from browser_automation.etere_direct_client import connect  # noqa: E402

FPS = 29.97
CUST_MIN, ORDER_MIN, EVENT_MIN = 5, 15, 0
CUST_FR = round(CUST_MIN * 60 * FPS)  # 8991
ORDER_FR = round(ORDER_MIN * 60 * FPS)  # 26973
EVENT_FR = 0

# IO units per line, read from the two "revised 10.0" order PDFs (prepared 12/8/2026).
ORDERS = {
    3112: {"code": "WL Tatari 216692", "units": {30: 60, 31: 162, 32: 40, 33: 81}},
    3113: {"code": "WL Tatari 216694", "units": {30: 2, 31: 4, 32: 1, 33: 2}},
}
DAY_COLS = ["LUNEDI", "MARTEDI", "MERCOLEDI", "GIOVEDI", "VENERDI", "SABATO", "DOMENICA"]
COLS = (
    "ID_CONTRATTIRIGHE, DESCRIZIONE, COD_USER, N_PASSAGGI, PASSAGGI_GIORNALIERI, PASSAGGI_SETTIMANALI, "
    "Interv_Committente, INTERVALLO, INTERV_CONTRATTO, ROWSTATUS, IMPORTO, DATA_INIZIO, DATA_FINE, "
    + ", ".join(DAY_COLS)
)


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, datetime):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def load_lines(cur, contract_id):
    cur.execute(
        f"SELECT {COLS} FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA = %s "
        "AND DESCRIZIONE LIKE '(Line 3[0-3])%%' ORDER BY ID_CONTRATTIRIGHE",
        (contract_id,),
    )
    names = [c[0] for c in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def io_line_no(desc):
    return int(re.match(r"\(Line (\d+)\)", desc).group(1))


def rewrite_cig(cur, ln, units):
    lid = ln["ID_CONTRATTIRIGHE"]
    total = units * float(ln["IMPORTO"] or 0)
    cur.execute("DELETE FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe = %s", (lid,))
    if total <= 0:
        return 0.0
    d, d1, days = ln["DATA_INIZIO"].date(), ln["DATA_FINE"].date(), []
    while d <= d1:
        if ln[DAY_COLS[d.weekday()]]:
            days.append(d)
        d += timedelta(days=1)
    per = round(total / len(days), 4)
    amounts = [per] * (len(days) - 1) + [round(total - per * (len(days) - 1), 4)]
    for day, amt in zip(days, amounts):
        cur.execute(
            "INSERT INTO ContrattiImportiGiornalieri (ID_ContrattiRighe, DATA, IMPORTO) VALUES (%s, %s, %s)",
            (lid, day.strftime("%Y-%m-%d"), amt),
        )
    return total


def check(cur, contract_id, units):
    """Every line 30-33 market line must carry the target state. Returns the failures."""
    bad = []
    lines = load_lines(cur, contract_id)
    if len(lines) != 36:
        bad.append(f"{contract_id}: {len(lines)} lines, expected 36")
    for ln in lines:
        n = units[io_line_no(ln["DESCRIZIONE"])]
        want = dict(
            N_PASSAGGI=n, PASSAGGI_GIORNALIERI=0, PASSAGGI_SETTIMANALI=n, Interv_Committente=CUST_FR,
            INTERVALLO=ORDER_FR, INTERV_CONTRATTO=EVENT_FR, ROWSTATUS=0,
        )
        for k, v in want.items():
            if int(ln[k] or 0) != v:
                bad.append(f"line {ln['ID_CONTRATTIRIGHE']} {k} = {ln[k]}, expected {v}")
        cur.execute(
            "SELECT ISNULL(SUM(IMPORTO), 0) FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe = %s",
            (ln["ID_CONTRATTIRIGHE"],),
        )
        cig = float(cur.fetchone()[0])
        if abs(cig - n * float(ln["IMPORTO"] or 0)) > 0.005:
            bad.append(f"line {ln['ID_CONTRATTIRIGHE']} day revenue {cig}, expected {n * float(ln['IMPORTO'])}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    conn = connect()
    cur = conn.cursor()
    restore = []
    try:
        for cid, spec in ORDERS.items():
            cur.execute(
                "SELECT COD_CONTRATTO, LISTINO, SCONTATO, LISTINOORIGINALE FROM CONTRATTITESTATA "
                "WHERE ID_CONTRATTITESTATA = %s",
                (cid,),
            )
            code, listino, scontato, orig = cur.fetchone()
            assert code.strip() == spec["code"], f"{cid} is {code!r}, expected {spec['code']!r}"
            lines = load_lines(cur, cid)
            assert len(lines) == 36, f"{cid}: {len(lines)} lines 30-33, expected 36"
            ids = ",".join(str(ln["ID_CONTRATTIRIGHE"]) for ln in lines)
            cur.execute(f"SELECT COUNT(*) FROM trafficPalinse WHERE ID_ContrattiRighe IN ({ids})")
            placed = cur.fetchone()[0]
            assert placed == 0, f"{cid}: {placed} spots are already placed on lines 30-33; stop"

            restore.append(
                f"UPDATE CONTRATTITESTATA SET LISTINO={lit(float(listino))}, SCONTATO={lit(float(scontato))}, "
                f"LISTINOORIGINALE={lit(float(orig))} WHERE ID_CONTRATTITESTATA={cid};"
            )
            cur.execute(f"SELECT ID_ContrattiRighe, DATA, IMPORTO FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe IN ({ids})")
            old_cig = cur.fetchall()
            restore.append(f"DELETE FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe IN ({ids});")
            for lid, day, amt in old_cig:
                restore.append(
                    "INSERT INTO ContrattiImportiGiornalieri (ID_ContrattiRighe, DATA, IMPORTO) "
                    f"VALUES ({lid}, {lit(day)}, {float(amt)});"
                )

            print(f"\n{spec['code']} (contract {cid})")
            changed = 0
            for ln in lines:
                lid, no = ln["ID_CONTRATTIRIGHE"], io_line_no(ln["DESCRIZIONE"])
                n = spec["units"][no]
                assert int(ln["PASSAGGI_SETTIMANALI"] or 0) == n, (
                    f"line {lid}: weekly max {ln['PASSAGGI_SETTIMANALI']} is not the IO's {n} units; stop"
                )
                restore.append(
                    f"UPDATE CONTRATTIRIGHE SET N_PASSAGGI={ln['N_PASSAGGI']}, "
                    f"PASSAGGI_GIORNALIERI={lit(ln['PASSAGGI_GIORNALIERI'])}, Interv_Committente={ln['Interv_Committente']}, "
                    f"INTERVALLO={ln['INTERVALLO']}, INTERV_CONTRATTO={ln['INTERV_CONTRATTO']}, ROWSTATUS={ln['ROWSTATUS']} "
                    f"WHERE ID_CONTRATTIRIGHE={lid};"
                )
                cur.execute(
                    "UPDATE CONTRATTIRIGHE SET N_PASSAGGI=%s, PASSAGGI_GIORNALIERI=0, Interv_Committente=%s, "
                    "INTERVALLO=%s, INTERV_CONTRATTO=%s, ROWSTATUS=0 WHERE ID_CONTRATTIRIGHE=%s",
                    (n, CUST_FR, ORDER_FR, EVENT_FR, lid),
                )
                rewrite_cig(cur, ln, n)
                if int(ln["N_PASSAGGI"]) != n:
                    changed += 1
                    print(f"  line {lid} (Line {no}, market {ln['COD_USER']}): spots {ln['N_PASSAGGI']} -> {n}")
            print(f"  {len(lines)} market lines: {changed} spot counts restored; all set to max/day 0, "
                  f"separation {CUST_MIN}/{ORDER_MIN}/{EVENT_MIN} min")

            cur.execute(
                "SELECT COALESCE(SUM(N_PASSAGGI * IMPORTO), 0) FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA = %s",
                (cid,),
            )
            total = float(cur.fetchone()[0])
            cur.execute(
                "UPDATE CONTRATTITESTATA SET LISTINO=%s, SCONTATO=%s, LISTINOORIGINALE=%s WHERE ID_CONTRATTITESTATA=%s",
                (total, total, total, cid),
            )
            print(f"  header total ${float(listino):,.2f} -> ${total:,.2f}")

            bad = check(cur, cid, spec["units"])
            assert not bad, "in-transaction verify failed:\n  " + "\n  ".join(bad)
            print("  in-transaction verify: ok")

        if not args.apply:
            conn.rollback()
            print("\nDRY RUN: rolled back, nothing written. Run with --apply to commit.")
            return
        out = ROOT / "logs" / f"woof-216692-216694-lines30-33-restore-{datetime.now():%Y%m%d-%H%M%S}.sql"
        out.parent.mkdir(exist_ok=True)
        out.write_text("\n".join(restore) + "\n")
        conn.commit()
        print(f"\nCOMMITTED. Restore file: {out}")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    fresh = connect()
    try:
        fcur = fresh.cursor()
        for cid, spec in ORDERS.items():
            bad = check(fcur, cid, spec["units"])
            print(f"fresh-connection readback {spec['code']}: " + ("ok" if not bad else "FAILED\n  " + "\n  ".join(bad)))
    finally:
        fresh.close()


if __name__ == "__main__":
    main()
