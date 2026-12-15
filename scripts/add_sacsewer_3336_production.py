"""Add the $950 NET January production charge to Sacramento Area Sewer District (contract 3336).

Lee, 2026-12-15: "I don't want to unschedule the line, so can you help me add production costs
of 950 net to the contract 3336. Would hit in January".

Contract 3336 (3Fold SacSewer 2701, agency 203 @ 15%, Calendar 317) holds 8 placed lines,
1/4-1/31/2027. Its money is GROSS (the plan's NET grossed up at entry), so the charge is stored
on the same basis: 950.00 / 0.85 = 1,117.65 gross.

  * CONTRATTISPESE: one 'Production' row, $1,117.65, on the FIRST PAID line (90046, Mandarin
    M-F 8p-11:30p), DATA = that line's flight start 1/4/2027, PRINTDETAIL=1;
  * header LISTINO / LISTINOORIGINALE / SCONTATO = lines + charge.

Same shape as scripts/add_harrahs_3231_production.py. No line, placement or
ContrattiImportiGiornalieri row moves, so nothing is unscheduled.

Dry run by default (ROLLBACK); --apply commits and re-verifies from a fresh connection.
A restore .sql is written to logs/ before any write.
"""

import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from browser_automation.etere_direct_client import connect  # noqa: E402

CT = 3336
CARRIER_LINE = 90046  # first paid line: Mandarin M-F 8p-11:30p, 1/4-1/31
CHARGE_DATE = date(2027, 1, 4)  # the carrier line's flight start
PRODUCTION_NET = 950.0
PRODUCTION = round(PRODUCTION_NET / 0.85, 2)  # 1117.65 gross at 15%
AIRTIME_TOTAL = 2000.02
NEW_HEADER_TOTAL = round(AIRTIME_TOTAL + PRODUCTION, 2)
LOGS = Path(__file__).resolve().parents[1] / "logs"


def main(apply: bool):
    conn = connect()
    cur = conn.cursor()

    # ── preconditions: the carrier line is what the docstring says, and no charge exists yet ──
    cur.execute(
        "SELECT ID_CONTRATTITESTATA, DESCRIZIONE, ID_BOOKINGCODE, IMPORTO, N_PASSAGGI, DATA_INIZIO, DATA_FINE, COD_USER "
        "FROM CONTRATTIRIGHE WHERE ID_CONTRATTIRIGHE=%s",
        (CARRIER_LINE,),
    )
    line = cur.fetchone()
    assert line is not None, f"line {CARRIER_LINE} not found"
    ct, desc, booking, importo, n, d0, d1, cod_user = line
    assert ct == CT, f"line {CARRIER_LINE} belongs to contract {ct}, not {CT}"
    assert booking == 2 and float(importo) > 0, f"line {CARRIER_LINE} is not a paid line: {line}"
    assert d0 == datetime(2027, 1, 4) and d1 == datetime(2027, 1, 31), (
        f"unexpected dates on {CARRIER_LINE}: {d0}..{d1}"
    )
    assert cod_user == 7, f"carrier line station {cod_user} is not CVC (7)"
    cur.execute(
        "SELECT MIN(ID_CONTRATTIRIGHE) FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s AND ID_BOOKINGCODE=2 AND DATA_INIZIO=%s",
        (CT, CHARGE_DATE),
    )
    assert cur.fetchone()[0] == CARRIER_LINE, "carrier is not the first paid line"

    cur.execute(
        "SELECT COUNT(*) FROM CONTRATTISPESE WHERE ID_CONTRATTIRIGHE IN "
        "(SELECT ID_CONTRATTIRIGHE FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s)",
        (CT,),
    )
    assert cur.fetchone()[0] == 0, (
        "contract 3336 already carries a charge; refusing to add a second"
    )

    cur.execute(
        "SELECT LISTINO, LISTINOORIGINALE, SCONTATO, CENTROMEDIA FROM CONTRATTITESTATA WHERE ID_CONTRATTITESTATA=%s",
        (CT,),
    )
    listino, listino_orig, scontato, centromedia = cur.fetchone()
    assert (
        round(float(listino), 2)
        == round(float(listino_orig), 2)
        == round(float(scontato), 2)
        == AIRTIME_TOTAL
    ), f"header totals are not the airtime total: {listino} / {listino_orig} / {scontato}"
    assert centromedia == 317, f"header is not Calendar (317): {centromedia}"
    cur.execute(
        "SELECT SUM(N_PASSAGGI*IMPORTO) FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s", (CT,)
    )
    assert round(float(cur.fetchone()[0]), 2) == AIRTIME_TOTAL
    print(
        f"[PRE] carrier line {CARRIER_LINE} '{desc}' {n} x ${float(importo):,.2f}, {d0:%m/%d/%Y}-{d1:%m/%d/%Y}, CVC; no charges; header ${float(listino):,.2f}"
    )

    # ── restore file ──
    LOGS.mkdir(exist_ok=True)
    restore = LOGS / f"sacsewer-3336-production-restore-{date.today():%Y%m%d}.sql"
    restore.write_text(
        "-- Restore: undo the January production charge on SacSewer 3336 (2026-12-15)\n"
        f"DELETE FROM CONTRATTISPESE WHERE ID_CONTRATTIRIGHE={CARRIER_LINE} AND DESCRIZIONE='Production' AND IMPORTO={PRODUCTION:.2f};\n"
        f"UPDATE CONTRATTITESTATA SET LISTINO={float(listino):.4f}, LISTINOORIGINALE={float(listino_orig):.4f}, "
        f"SCONTATO={float(scontato):.4f} WHERE ID_CONTRATTITESTATA={CT};\n"
    )
    print(f"[RESTORE] {restore}")

    # ── writes ──
    cur.execute(
        "INSERT INTO CONTRATTISPESE (ID_CONTRATTIRIGHE, DESCRIZIONE, DATA, IMPORTO, VALUTA, "
        "ID_FATTURAEMITTENTE, ID_FATTURAAGENZIA, PRINTDETAIL, ID_CPEMITTENTE, ID_CPAGENZIA) "
        "VALUES (%s, 'Production', %s, %s, '', 0, 0, 1, 0, 0)",
        (CARRIER_LINE, CHARGE_DATE, PRODUCTION),
    )
    assert cur.rowcount == 1
    print(
        f"[CHARGE] Production ${PRODUCTION:,.2f} on line {CARRIER_LINE} dated {CHARGE_DATE:%m/%d/%Y}"
    )

    cur.execute(
        "UPDATE CONTRATTITESTATA SET LISTINO=%s, LISTINOORIGINALE=%s, SCONTATO=%s WHERE ID_CONTRATTITESTATA=%s",
        (NEW_HEADER_TOTAL, NEW_HEADER_TOTAL, NEW_HEADER_TOTAL, CT),
    )
    assert cur.rowcount == 1
    print(f"[HEADER] total ${AIRTIME_TOTAL:,.2f} -> ${NEW_HEADER_TOTAL:,.2f}")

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
        "SELECT ID_CONTRATTIRIGHE, DESCRIZIONE, DATA, IMPORTO, CAST(PRINTDETAIL AS int), VALUTA, "
        "ID_FATTURAEMITTENTE, ID_FATTURAAGENZIA, ID_CPEMITTENTE, ID_CPAGENZIA FROM CONTRATTISPESE "
        "WHERE ID_CONTRATTIRIGHE IN (SELECT ID_CONTRATTIRIGHE FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s)",
        (CT,),
    )
    charges = cur.fetchall()
    assert len(charges) == 1, charges
    c = charges[0]
    assert (
        c[0] == CARRIER_LINE
        and c[1] == "Production"
        and c[2] == datetime(2027, 1, 4)
        and float(c[3]) == PRODUCTION
    )
    assert c[4] == 1 and c[5] == "" and c[6:] == (0, 0, 0, 0), c

    cur.execute(
        "SELECT LISTINO, LISTINOORIGINALE, SCONTATO, DATA_INIZIO, DATA_TERMINE FROM CONTRATTITESTATA WHERE ID_CONTRATTITESTATA=%s",
        (CT,),
    )
    h = cur.fetchone()
    assert (
        round(float(h[0]), 2) == round(float(h[1]), 2) == round(float(h[2]), 2) == NEW_HEADER_TOTAL
    ), h
    assert h[3] == datetime(2027, 1, 4) and h[4] == datetime(2027, 1, 31), h

    cur.execute(
        "SELECT COUNT(*), SUM(N_PASSAGGI), SUM(N_PASSAGGI*IMPORTO) FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s",
        (CT,),
    )
    n_lines, spots, money = cur.fetchone()
    assert (n_lines, int(spots), round(float(money), 2)) == (8, 58, AIRTIME_TOTAL), (
        n_lines,
        spots,
        money,
    )
    cur.execute(
        "SELECT COUNT(*), ISNULL(SUM(IMPORTO),0) FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe IN "
        "(SELECT ID_CONTRATTIRIGHE FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s)",
        (CT,),
    )
    cig_n, cig_sum = cur.fetchone()
    assert round(float(cig_sum), 2) == AIRTIME_TOTAL, cig_sum
    print(
        f"[VERIFY {label}] charge {c[1]} ${float(c[3]):,.2f} on {c[0]} dated {c[2]:%m/%d/%Y} print={c[4]}; "
        f"header ${float(h[0]):,.2f}; lines {n_lines} / {int(spots)} spots / ${float(money):,.2f}; "
        f"CIG {cig_n} rows ${float(cig_sum):,.2f} (unchanged)"
    )


if __name__ == "__main__":
    main(apply="--apply" in sys.argv)
