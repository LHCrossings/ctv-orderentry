"""
Emerald Queen Casino (EQC) / TH Media revisions.

A revised season sheet (2026-12-03: "Updated schedule REV2") carries the same week
columns as the proposal with different spot counts from some week on. The season is
one Etere contract per quarter, so a revision touches several contracts. The operator
gives the START DATE of the revision; every week column that starts on or after it is
compared with the contract lines in Etere, one line per program per week:

    UNCHANGED  the line carries the sheet's count                  -> nothing written
    CHANGE     the count differs                                   -> unschedule + re-count
    ADD        the sheet has spots and Etere has no line           -> new line on the header
    REMOVE     Etere has a line and the sheet has none             -> listed, NOT written

Decisions (Lee, 2026-12-03):
  * A CHANGE unschedules the line's spots from BOTH tables and writes the new count,
    weekly cap and max per day; the scheduler places the week again. That is what an
    edit in the Etere app does (oracle: 3135 lines 84772/84802/84814, edited by hand).
  * A revised line goes to ROWSTATUS 0 (Ready), never 2 (Change Data).
  * A line that already carries the sheet's count is left alone, whatever its status.
  * A REMOVE is not written: the operator deletes the line in the Etere app, which is
    the safe by-hand trim (lesson 2026-09-30).

The plan is pure (`plan_revision`); the gather preview and the write both call it, so
what the operator approves is what is written.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

UNCHANGED, CHANGE, ADD, REMOVE = "UNCHANGED", "CHANGE", "ADD", "REMOVE"

_DAY_COLUMNS = ("LUNEDI", "MARTEDI", "MERCOLEDI", "GIOVEDI", "VENERDI", "SABATO", "DOMENICA")


class RevisionError(ValueError):
    """The revision cannot be planned safely; nothing is written."""


@dataclass
class RevItem:
    action: str
    week: date  # Monday of the week column
    description: str
    new_spots: int = 0
    old_spots: int = 0
    spec: Optional[dict] = None  # line spec from the sheet (None for REMOVE)
    line: Optional[dict] = None  # Etere line (None for ADD)

    @property
    def line_id(self) -> Optional[int]:
        return int(self.line["id"]) if self.line else None


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _as_date(v) -> date:
    return v.date() if isinstance(v, datetime) else v


def _key(week: date, description: str, rate, booking_code) -> tuple:
    return (week, _norm(description), round(float(rate or 0), 2), int(booking_code))


def weeks_in_scope(week_dates: list[date], revision_start: date) -> list[date]:
    """Week columns the revision covers: every week that STARTS on or after the date."""
    return [d for d in week_dates if d >= revision_start]


def plan_revision(
    specs: list[dict], etere_lines: list[dict], revision_start: date
) -> list[RevItem]:
    """Compare one contract's sheet lines with its Etere lines from `revision_start` on.

    specs       : `build_quarter_lines` output for the contract's quarter
    etere_lines : dicts with id, description, date_from, spots, rate, booking_code,
                  placed, started (placements dated today or earlier), rowstatus,
                  active_days

    Raises RevisionError when a match is ambiguous or a line that must change has
    already started to air.
    """
    by_key: dict[tuple, dict] = {}
    for ln in etere_lines:
        week = _as_date(ln["date_from"])
        if week < revision_start:
            continue
        k = _key(week, ln["description"], ln["rate"], ln["booking_code"])
        if k in by_key:
            raise RevisionError(
                f"Etere lines {by_key[k]['id']} and {ln['id']} are both "
                f"'{ln['description']}' for the week of {week:%m/%d/%Y}; "
                "the revision cannot tell which one to change."
            )
        by_key[k] = ln

    items: list[RevItem] = []
    seen: set[tuple] = set()
    for spec in specs:
        week = _as_date(spec["date_from"])
        if week < revision_start:
            continue
        k = _key(week, spec["description"], spec["rate"], spec["booking_code"])
        if k in seen:
            raise RevisionError(
                f"The sheet lists '{spec['description']}' twice for the week of {week:%m/%d/%Y}."
            )
        seen.add(k)
        new_n = int(spec["total_spots"])
        ln = by_key.get(k)
        if ln is None:
            items.append(RevItem(ADD, week, spec["description"], new_spots=new_n, spec=spec))
            continue
        old_n = int(ln["spots"])
        action = UNCHANGED if old_n == new_n else CHANGE
        items.append(RevItem(action, week, spec["description"], new_n, old_n, spec, ln))

    for k, ln in by_key.items():
        if k not in seen:
            items.append(
                RevItem(
                    REMOVE,
                    k[0],
                    ln["description"],
                    new_spots=0,
                    old_spots=int(ln["spots"]),
                    line=ln,
                )
            )

    for it in items:
        if it.action in (CHANGE, REMOVE) and int(it.line.get("started") or 0) > 0:
            raise RevisionError(
                f"Line {it.line_id} '{it.description}' (week of {it.week:%m/%d/%Y}) has "
                f"{it.line['started']} spot(s) dated today or earlier; a week that has started "
                "to air is not revised here. Give a later revision start date or change it by hand."
            )

    items.sort(key=lambda it: (it.week, it.line_id or 10**9))
    return items


def summarize(items: list[RevItem]) -> dict:
    """Counts and money for a contract's plan (scope weeks only)."""
    out = {a: 0 for a in (UNCHANGED, CHANGE, ADD, REMOVE)}
    for it in items:
        out[it.action] += 1
    written = [it for it in items if it.action != REMOVE]
    out["old_spots"] = sum(it.old_spots for it in items)
    out["new_spots"] = sum(it.new_spots for it in written)
    out["to_unschedule"] = sum(
        int(it.line.get("placed") or 0) for it in items if it.action == CHANGE
    )
    out["old_gross"] = sum(it.old_spots * float(it.line["rate"] or 0) for it in items if it.line)
    out["new_gross"] = sum(it.new_spots * float(it.spec["rate"] or 0) for it in written)
    return out


def print_plan(code: str, contract_id: int, items: list[RevItem]) -> None:
    """One line per week, then the count changes grouped by program (a season revision
    repeats the same change in every week), then every ADD and REMOVE by name."""
    s = summarize(items)
    print(f"\n  ── {code} (ID {contract_id}) ──")
    by_week: dict[date, list[RevItem]] = {}
    for it in items:
        by_week.setdefault(it.week, []).append(it)
    for week, its in sorted(by_week.items()):
        label = f"wk {week.month}/{week.day}/{week:%y}"
        changed = [it for it in its if it.action != UNCHANGED]
        old = sum(it.old_spots for it in its)
        new = sum(it.new_spots for it in its if it.action != REMOVE)
        if not changed:
            waiting = sum(1 for it in its if int(it.line.get("rowstatus") or 0) == 2)
            note = f"; {waiting} line(s) wait at Change Data in Etere" if waiting else ""
            print(f"    {label}: {new} spots, matches Etere{note}")
        else:
            print(f"    {label}: {old} -> {new} spots ({len(changed)} of {len(its)} lines differ)")

    grouped: dict[tuple, list[RevItem]] = {}
    for it in items:
        if it.action == CHANGE:
            grouped.setdefault((it.description, it.old_spots, it.new_spots), []).append(it)
    for (desc, old_n, new_n), its in grouped.items():
        placed = sum(int(it.line.get("placed") or 0) for it in its)
        print(
            f"      CHANGE {desc[:40]:40} {old_n} -> {new_n} per week, "
            f"{len(its)} week(s), {placed} placed spot(s)"
        )
    for it in items:
        if it.action == ADD:
            print(
                f"      ADD    {it.description[:40]:40} wk {it.week.month}/{it.week.day}/{it.week:%y}: "
                f"new line, {it.new_spots} spots"
            )
        elif it.action == REMOVE:
            print(
                f"      REMOVE {it.description[:40]:40} wk {it.week.month}/{it.week.day}/{it.week:%y}: "
                f"line {it.line_id} ({it.old_spots} spots) is not on the sheet. "
                "NOT written: delete it in the Etere app"
            )
    print(
        f"    Total from the revision date: {s['old_spots']} -> {s['new_spots']} spots, "
        f"${s['old_gross']:,.2f} -> ${s['new_gross']:,.2f} gross; "
        f"{s[CHANGE]} change, {s[ADD]} add, {s[REMOVE]} remove, {s[UNCHANGED]} unchanged; "
        f"{s['to_unschedule']} placed spot(s) will be unscheduled"
    )


# ─── Etere reads ─────────────────────────────────────────────────────────────


def find_contract(cur, code: str) -> Optional[int]:
    cur.execute(
        "SELECT TOP 1 ID_CONTRATTITESTATA FROM CONTRATTITESTATA WHERE COD_CONTRATTO = %s", (code,)
    )
    row = cur.fetchone()
    return int(row[0]) if row else None


def load_etere_lines(cur, contract_id: int) -> list[dict]:
    """Every line of the contract with its placement state."""
    day_sum = " + ".join(f"CAST(ISNULL(cr.{c}, 0) AS int)" for c in _DAY_COLUMNS)
    cur.execute(
        f"""
        SELECT cr.ID_CONTRATTIRIGHE, RTRIM(cr.DESCRIZIONE), cr.DATA_INIZIO, cr.DATA_FINE,
               cr.N_PASSAGGI, cr.IMPORTO, cr.ID_BOOKINGCODE, cr.ROWSTATUS, {day_sum},
               (SELECT COUNT(*) FROM trafficPalinse t
                 WHERE t.ID_ContrattiRighe = cr.ID_CONTRATTIRIGHE),
               (SELECT COUNT(*) FROM trafficPalinse t
                 WHERE t.ID_ContrattiRighe = cr.ID_CONTRATTIRIGHE
                   AND t.Date <= CAST(GETDATE() AS date))
        FROM CONTRATTIRIGHE cr
        WHERE cr.ID_CONTRATTITESTATA = %s
        ORDER BY cr.DATA_INIZIO, cr.ID_CONTRATTIRIGHE
        """,
        (contract_id,),
    )
    return [
        {
            "id": int(r[0]),
            "description": r[1] or "",
            "date_from": _as_date(r[2]),
            "date_to": _as_date(r[3]),
            "spots": int(r[4] or 0),
            "rate": float(r[5] or 0),
            "booking_code": int(r[6] or 0),
            "rowstatus": int(r[7] or 0),
            "active_days": int(r[8] or 0),
            "placed": int(r[9] or 0),
            "started": int(r[10] or 0),
        }
        for r in cur.fetchall()
    ]


# ─── Etere writes ────────────────────────────────────────────────────────────


def max_per_day(spots: int, active_days: int) -> int:
    return max(1, math.ceil(spots / active_days)) if active_days > 0 else max(1, spots)


def day_revenue(spec_days: str, d0: date, d1: date, total: float) -> list[tuple[date, float]]:
    """The line's money spread evenly over its active days (the last day takes the rest)."""
    from browser_automation.etere_direct_client import parse_day_bits

    bits = parse_day_bits(spec_days)
    keys = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
    days, d = [], d0
    while d <= d1:
        if bits[keys[d.weekday()]]:
            days.append(d)
        d += timedelta(days=1)
    if total <= 0 or not days:
        return []
    per = round(total / len(days), 4)
    amounts = [per] * (len(days) - 1) + [round(total - per * (len(days) - 1), 4)]
    return list(zip(days, amounts))


def _rows_as_dicts(cur, sql: str, params: tuple) -> list[dict]:
    cur.execute(sql, params)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _in(ids: list[int]) -> str:
    return ",".join(str(int(i)) for i in ids)


def _unschedule(cur, line_ids: list[int], backup: dict) -> int:
    """Remove every placement of the lines from BOTH tables (a trafficPalinse-only delete
    leaves a ghost spot that airs unbilled, lesson 2026-07-14). The removed rows go into
    `backup`. Verifies inside the transaction that nothing is left."""
    if not line_ids:
        return 0
    tp_rows = _rows_as_dicts(
        cur, f"SELECT * FROM trafficPalinse WHERE ID_ContrattiRighe IN ({_in(line_ids)})", ()
    )
    if not tp_rows:
        return 0
    tpal_ids = [int(r["id_tpalinse"]) for r in tp_rows if r["id_tpalinse"] is not None]
    backup["trafficPalinse"].extend(tp_rows)
    if tpal_ids:
        backup["TPALINSE"].extend(
            _rows_as_dicts(
                cur, f"SELECT * FROM TPALINSE WHERE ID_TPALINSE IN ({_in(tpal_ids)})", ()
            )
        )
    cur.execute(f"DELETE FROM trafficPalinse WHERE ID_ContrattiRighe IN ({_in(line_ids)})")
    if tpal_ids:
        cur.execute(f"DELETE FROM TPALINSE WHERE ID_TPALINSE IN ({_in(tpal_ids)})")
        cur.execute(f"SELECT COUNT(*) FROM TPALINSE WHERE ID_TPALINSE IN ({_in(tpal_ids)})")
        left = cur.fetchone()[0]
        if left:
            raise RevisionError(f"{left} playlist row(s) survived the unschedule")
    cur.execute(f"SELECT COUNT(*) FROM trafficPalinse WHERE ID_ContrattiRighe IN ({_in(line_ids)})")
    left = cur.fetchone()[0]
    if left:
        raise RevisionError(f"{left} placement(s) survived the unschedule")
    return len(tp_rows)


def _apply_change(cur, it: RevItem) -> None:
    """New count, weekly cap, max per day, Ready; day revenue rewritten. One round trip."""
    n = it.new_spots
    cap = max_per_day(n, int(it.line["active_days"]))
    rev = day_revenue(
        it.spec["days"], it.line["date_from"], it.line["date_to"], n * float(it.line["rate"])
    )
    sql = (
        "UPDATE CONTRATTIRIGHE SET N_PASSAGGI = %s, PASSAGGI_SETTIMANALI = %s, "
        "PASSAGGI_GIORNALIERI = %s, ROWSTATUS = 0 WHERE ID_CONTRATTIRIGHE = %s; "
        "DELETE FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe = %s; "
    )
    params: list = [n, n, cap, it.line_id, it.line_id]
    if rev:
        sql += (
            "INSERT INTO ContrattiImportiGiornalieri (ID_ContrattiRighe, DATA, IMPORTO) VALUES "
            + ", ".join(["(%s, %s, %s)"] * len(rev))
        )
        for d, amt in rev:
            params += [it.line_id, d.strftime("%Y-%m-%d"), amt]
    cur.execute(sql, tuple(params))


def _refresh_header(cur, contract_id: int) -> float:
    cur.execute(
        "SELECT COALESCE(SUM(N_PASSAGGI * IMPORTO), 0), MIN(DATA_INIZIO), MAX(DATA_FINE) "
        "FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA = %s",
        (contract_id,),
    )
    total, d0, d1 = cur.fetchone()
    total = float(total or 0)
    cur.execute(
        "UPDATE CONTRATTITESTATA SET LISTINO = %s, SCONTATO = %s, LISTINOORIGINALE = %s, "
        "DATA_INIZIO = CASE WHEN DATA_INIZIO > %s THEN %s ELSE DATA_INIZIO END, "
        "DATA_ACQUISIZIONE = CASE WHEN DATA_ACQUISIZIONE > %s THEN %s ELSE DATA_ACQUISIZIONE END, "
        "DATA_TERMINE = CASE WHEN DATA_TERMINE < %s THEN %s ELSE DATA_TERMINE END "
        "WHERE ID_CONTRATTITESTATA = %s",
        (total, total, total, d0, d0, d0, d0, d1, d1, contract_id),
    )
    return total


def _verify(cur, contract_id: int, specs: list[dict], revision_start: date) -> list[RevItem]:
    """Re-plan against what is now in the database: nothing may be left to change or add."""
    after = plan_revision(specs, load_etere_lines(cur, contract_id), revision_start)
    left = [it for it in after if it.action in (CHANGE, ADD)]
    if left:
        raise RevisionError(
            f"contract {contract_id}: {len(left)} line(s) still differ from the sheet after the write "
            f"(first: {left[0].description}, week of {left[0].week:%m/%d/%Y})"
        )
    return after


def apply_revision(
    order,
    inputs: dict,
    quarter: dict,
    *,
    dry_run: bool = False,
    log_dir: str = "logs",
) -> bool:
    """Revise one quarter's contract to the sheet from the revision start date on.

    One transaction: plan (same planner as the gather), back up and unschedule the changed
    lines, write the counts, add new lines, refresh the header, verify, commit. A dry run
    does everything and rolls back.
    """
    from browser_automation.eqc_automation import build_quarter_lines
    from browser_automation.etere_direct_client import EtereDirectClient, connect

    contract_id = int(quarter["contract_id"])
    code = quarter["code"]
    revision_start = quarter["revision_start"]
    if not isinstance(revision_start, date):
        revision_start = datetime.strptime(str(revision_start), "%m/%d/%Y").date()
    specs = build_quarter_lines(order, {"cols": quarter["cols"]}, inputs.get("spot_duration", 30))

    conn = connect()
    try:
        client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
        cur = conn.cursor()
        items = plan_revision(specs, load_etere_lines(cur, contract_id), revision_start)
        changes = [it for it in items if it.action == CHANGE]
        adds = [it for it in items if it.action == ADD]
        removes = [it for it in items if it.action == REMOVE]
        if not changes and not adds:
            print(
                f"[EQC REV] {code}: Etere already matches the sheet from {revision_start:%m/%d/%Y}."
            )
            conn.rollback()
            return True

        backup = {
            "contract_id": contract_id,
            "code": code,
            "lines": [],
            "trafficPalinse": [],
            "TPALINSE": [],
        }
        if changes:
            ids = [it.line_id for it in changes]
            backup["lines"] = _rows_as_dicts(
                cur, f"SELECT * FROM CONTRATTIRIGHE WHERE ID_CONTRATTIRIGHE IN ({_in(ids)})", ()
            )
            backup["day_revenue"] = _rows_as_dicts(
                cur,
                f"SELECT * FROM ContrattiImportiGiornalieri WHERE ID_ContrattiRighe IN ({_in(ids)})",
                (),
            )
            removed = _unschedule(cur, ids, backup)
            print(f"[EQC REV] {code}: unscheduled {removed} spot(s) on {len(ids)} line(s)")
            for it in changes:
                _apply_change(cur, it)
            print(f"[EQC REV] {code}: {len(changes)} line(s) re-counted")

        if adds:
            client.set_master_market("NYC")
            for it in adds:
                client.add_contract_line(
                    market=order.market_code,
                    separation_intervals=inputs.get("separation", (15, 0, 0)),
                    contract_id=contract_id,
                    row_status=0,
                    **it.spec,
                )
            print(f"[EQC REV] {code}: {len(adds)} line(s) added")

        total = _refresh_header(cur, contract_id)
        _verify(cur, contract_id, specs, revision_start)
        print(f"[EQC REV] {code}: verified in the transaction; contract total ${total:,.2f}")
        for it in removes:
            print(
                f"[EQC REV] ⚠ {code}: line {it.line_id} '{it.description}' "
                f"(week of {it.week:%m/%d/%Y}) is not on the sheet. Delete it in the Etere app."
            )

        if dry_run:
            conn.rollback()
            print(f"[EQC REV] {code}: DRY RUN, rolled back.")
            return True

        Path(log_dir).mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = Path(log_dir) / f"eqc-revision-{contract_id}-backup-{stamp}.json"
        backup_path.write_text(json.dumps(backup, default=str, indent=1), encoding="utf-8")
        conn.commit()
        print(f"[EQC REV] ✓ {code} committed. Rows before the change: {backup_path}")
    except Exception as exc:  # noqa: BLE001 — any failure leaves the contract untouched
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        print(f"[EQC REV] ✗ {code}: {exc} (nothing written)")
        return False
    finally:
        conn.close()

    # A success print is not evidence: read the result back on a new connection.
    conn = connect()
    try:
        _verify(conn.cursor(), contract_id, specs, revision_start)
        print(f"[EQC REV] ✓ {code}: readback from a fresh connection matches the sheet.")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[EQC REV] ✗ {code}: readback failed: {exc}")
        return False
    finally:
        conn.close()


def main(argv: Optional[list[str]] = None) -> int:
    """Rehearsal: `python -m browser_automation.eqc_revision <xlsx> --start 12/7/2026 [--dry-run]`.
    Prints the plan for every quarter whose contract is in Etere; --dry-run also performs the
    write in a transaction and rolls it back. The live write goes through the order entry."""
    import argparse

    from browser_automation.eqc_automation import _quarter_groups, build_quarter_lines
    from browser_automation.etere_direct_client import connect
    from browser_automation.parsers.eqc_parser import parse_eqc_xlsx

    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--start", required=True, help="revision start date, m/d/yyyy")
    ap.add_argument("--dry-run", action="store_true", help="write in a transaction, then roll back")
    args = ap.parse_args(argv)
    start = datetime.strptime(args.start, "%m/%d/%Y").date()
    order = parse_eqc_xlsx(args.xlsx)
    ok = True
    for q in _quarter_groups(order.week_dates):
        if not weeks_in_scope([order.week_dates[c] for c in q["cols"]], start):
            continue
        conn = connect()
        try:
            cur = conn.cursor()
            cid = find_contract(cur, q["code"])
            if cid is None:
                print(f"\n  {q['code']}: not in Etere (a new entry, not a revision)")
                continue
            specs = build_quarter_lines(order, {"cols": q["cols"]}, 30)
            print_plan(q["code"], cid, plan_revision(specs, load_etere_lines(cur, cid), start))
        finally:
            conn.close()
        if args.dry_run:
            quarter = {
                "cols": q["cols"],
                "code": q["code"],
                "contract_id": cid,
                "revision_start": start,
            }
            ok = apply_revision(order, {"spot_duration": 30}, quarter, dry_run=True) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
