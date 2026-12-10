"""Re-line Saeshe / Cache Creek 3326 (Chinese) and 3327 (Viet) by week and by creative.

The first entry wrote one paid line per daypart over the whole flight (3326: M-F, 98 spots,
max 4/day). Etere's scheduler places the daily maximum every day until a line is full, so
the line runs dry before the end of the order (Lee 12/10/2026). The lines are replaced by
`saeshe_automation.line_plan`: one paid line per creative per week, bonus per creative,
creative tag (C1..C4) on every description. Nothing was placed when this ran.

    uv run python3 scripts/reline_saeshe_2701_by_week.py            # dry run (rolled back)
    uv run python3 scripts/reline_saeshe_2701_by_week.py --apply
"""

import sys
from datetime import datetime
from pathlib import Path

sys.path[:0] = [".", "src", "browser_automation"]

JOBS = [
    (3326, "tests/fixtures/saeshe/cache_creek_ck1020_chinese_2701.pdf", "M/C"),
    (3327, "tests/fixtures/saeshe/cache_creek_ck1020_viet_2701.pdf", "V"),
]
MARKET, SEPARATION, FEE = "CVC", (15, 0, 0), 15.0
_TABLES = [  # (table, line-id column), children first
    ("CONTRATTIFASCE", "ID_CONTRATTIRIGHE"),
    ("ContrattiImportiGiornalieri", "ID_ContrattiRighe"),
    ("CTV_LineLanguage", "ID_CONTRATTIRIGHE"),
    ("CONTRATTIRIGHE", "ID_CONTRATTIRIGHE"),
]


def _lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)) or type(v).__name__ == "Decimal":
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if hasattr(v, "strftime"):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    return "N'" + str(v).replace("'", "''") + "'"


def main(argv):
    from browser_automation import block_language_trim as blt
    from browser_automation import saeshe_automation as sa
    from browser_automation.etere_direct_client import (
        EtereDirectClient,
        connect,
        parse_day_bits,
        upsert_line_languages,
    )
    from browser_automation.parsers.saeshe_parser import parse_saeshe

    apply = "--apply" in argv
    conn = connect()
    cur = conn.cursor()
    client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
    backup: list[str] = []
    expected = {}

    for cid, pdf, lang in JOBS:
        order = parse_saeshe(pdf)
        plan = sa.line_plan(order, order.flight_start, FEE)
        assert sa.plan_spots(plan, "paid") == order.paid_spots
        assert sa.plan_spots(plan, "bonus") == order.bonus_spots

        cur.execute(
            "SELECT ID_CONTRATTIRIGHE, N_PASSAGGI, IMPORTO, ID_BOOKINGCODE FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s",
            (cid,),
        )
        old = cur.fetchall()
        old_ids = [int(r[0]) for r in old]
        marks = ",".join(["%s"] * len(old_ids))
        old_paid = sum(int(r[1]) for r in old if int(r[3]) == 2)
        old_money = sum(float(r[2]) * int(r[1]) for r in old)
        assert old_paid == order.paid_spots, (cid, old_paid, order.paid_spots)
        assert sum(int(r[1]) for r in old) == order.total_spots
        cur.execute(
            f"SELECT COUNT(*) FROM trafficPalinse WHERE ID_ContrattiRighe IN ({marks})",
            tuple(old_ids),
        )
        assert cur.fetchone()[0] == 0, f"{cid}: spots are placed; stop"

        for table, col in reversed(_TABLES):
            cur.execute(f"SELECT * FROM {table} WHERE {col} IN ({marks})", tuple(old_ids))
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
            ident = table in ("CONTRATTIRIGHE", "CONTRATTIFASCE")
            if ident:
                backup.append(f"SET IDENTITY_INSERT {table} ON;")
            backup += [
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(_lit(v) for v in r)});"
                for r in rows
            ]
            if ident:
                backup.append(f"SET IDENTITY_INSERT {table} OFF;")
        for table, col in _TABLES:
            cur.execute(f"DELETE FROM {table} WHERE {col} IN ({marks})", tuple(old_ids))

        print(f"\n{cid} {order.language_name}: {len(old_ids)} lines out, {len(plan)} in")
        new_ids = []
        for p in plan:
            new_ids.append(
                client.add_contract_line(
                    market=MARKET,
                    days=p["days"],
                    time_range=p["time_range"],
                    description=p["description"],
                    rate=p["rate"],
                    total_spots=p["total_spots"],
                    spots_per_week=p["spots_per_week"],
                    max_daily_run=p["max_daily"],
                    date_from=p["date_from"],
                    date_to=p["date_to"],
                    duration=str(p["length_sec"]),
                    is_bonus=p["is_bonus"],
                    is_bookend=p["is_bookend"],
                    booking_code=10 if p["is_bonus"] else 2,
                    scheduling_type=None if p["is_bookend"] else 1,
                    separation_intervals=SEPARATION,
                    contract_id=cid,
                )
            )
        upsert_line_languages(cur, dict.fromkeys(new_ids, lang), source="entry")
        trim = blt.plan_contract(cur, cid)
        removed = blt.apply_plan(cur, trim)

        cur.execute(
            """SELECT cr.ID_CONTRATTIRIGHE, cr.DESCRIZIONE, cr.N_PASSAGGI, cr.PASSAGGI_GIORNALIERI, cr.IMPORTO, cr.PRENOTAZIONE,
                      cr.ROWSTATUS, cr.DATESTART, cr.DATEEND, cr.DATA_INIZIO, cr.DATA_FINE, cr.Interv_Committente,
                      CONCAT(cr.LUNEDI,cr.MARTEDI,cr.MERCOLEDI,cr.GIOVEDI,cr.VENERDI,cr.SABATO,cr.DOMENICA),
                      (SELECT COUNT(*) FROM contrattifasce f WHERE f.ID_CONTRATTIRIGHE=cr.ID_CONTRATTIRIGHE),
                      (SELECT ISNULL(SUM(g.Importo),0) FROM ContrattiImportiGiornalieri g WHERE g.ID_ContrattiRighe=cr.ID_CONTRATTIRIGHE)
               FROM CONTRATTIRIGHE cr WHERE cr.ID_CONTRATTITESTATA=%s ORDER BY cr.ID_CONTRATTIRIGHE""",
            (cid,),
        )
        rows = cur.fetchall()
        assert len(rows) == len(plan)
        money = 0.0
        for p, r in zip(plan, rows):
            bits = "".join("1" if v else "0" for v in parse_day_bits(p["days"]).values())
            assert (r[1], int(r[2]), int(r[3])) == (
                p["description"],
                p["total_spots"],
                p["max_daily"],
            ), r
            assert abs(float(r[4]) - p["rate"]) < 0.005 and int(r[5]) == 1 and int(r[6]) == 0, r
            assert (
                r[7].date() == r[9].date() == p["date_from"]
                and r[8].date() == r[10].date() == p["date_to"]
            ), r
            assert int(r[11]) == 26973 and r[12] == bits and int(r[13]) > 0, r
            assert abs(float(r[14]) - p["rate"] * p["total_spots"]) < 0.02, (
                r[0],
                r[14],
                p["rate"] * p["total_spots"],
            )
            money += p["rate"] * p["total_spots"]
            print(
                f"  {r[0]} {r[1]:28} {p['date_from']:%m/%d}-{p['date_to']:%m/%d} {p['total_spots']:>3} spots max {p['max_daily']}/day  {r[13]} blocks"
            )
        assert abs(money - old_money) < 0.005, (money, old_money)
        assert not blt.plan_contract(cur, cid)
        print(
            f"  paid {order.paid_spots} + bonus {order.bonus_spots}; ${money:,.2f} gross (was ${old_money:,.2f}); {removed} other-language block(s) removed"
        )
        expected[cid] = (len(plan), order.total_spots)

    if not apply:
        conn.rollback()
        print("\n[DRY RUN] rolled back; nothing written")
        return 0
    path = Path("logs") / f"saeshe-3326-3327-reline-restore-{datetime.now():%Y%m%d-%H%M%S}.sql"
    path.write_text(
        "-- restore: delete the new lines of 3326/3327 first, then run\nBEGIN TRAN;\n"
        + "\n".join(backup)
        + "\nCOMMIT;\n"
    )
    print("[BACKUP]", path)
    conn.commit()
    conn.close()
    k = connect().cursor()
    for cid, (n, spots) in expected.items():
        k.execute(
            "SELECT COUNT(*), SUM(N_PASSAGGI), MAX(PASSAGGI_GIORNALIERI) FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA=%s",
            (cid,),
        )
        got = k.fetchone()
        assert (got[0], got[1]) == (n, spots), got
        print(
            f"[VERIFY fresh connection] {cid}: {got[0]} lines, {got[1]} spots, highest max/day {got[2]}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
