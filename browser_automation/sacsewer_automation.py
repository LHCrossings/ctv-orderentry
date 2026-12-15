"""
Sacramento Area Sewer District (SacSewer) — direct-DB entry of 3Fold's media plan.

Conventions (Lee 2026-12-15):
  * agency order: ANAGRAF 489 names 3Fold Communications (203, 15%) and Calendar
    billing; AGENCY_IDS["3FOLD"] is the fallback only;
  * the plan quotes NET: every paid rate is grossed up by the agency commission at
    entry (net / (1 - fee), rounded to cents — $45 -> $52.94). The backwrite gets the
    NET rate + rates_are_net through parser_bridge;
  * ONE contract per flight table. The gather asks for each flight whether to enter
    it (a flight whose code is already in Etere defaults to no), so a flight that
    waits on the buyer or on a program-grid change is entered later from the same PDF;
  * code `3Fold SacSewer <yymm>` (flight start), description
    `<client name> <yymm>` or `<yymm>-<yymm>` for a flight over two months;
  * ONE Etere line per plan row over the row's own dates with the row's spot total:
    there is no weekly breakdown, so spots_per_week=0 lets add_contract_line pick
    Rotation; max/day = ceil(spots / active days of the pattern inside the dates);
  * a bonus row with two dayparts enters as one line over the union window; its
    description keeps both windows and the block-language step trims the blocks.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Optional

from browser_automation.customer_defaults import DEFAULT_DB_PATH as CUSTOMER_DB_PATH
from browser_automation.etere_client import EtereClient
from browser_automation.etere_direct_client import AGENCY_IDS, parse_day_bits
from browser_automation.line_planner import (
    active_days,
    confirm_start_date,
    fmt_mmddyyyy,
    parse_date,
)
from browser_automation.parsers.sacsewer_parser import (
    AGENCY_NAME,
    SacSewerFlight,
    SacSewerPlan,
    parse_sacsewer,
)

DEFAULT_CUSTOMER_ID = 489  # Sacramento Area Sewer District (ANAGRAF; agency 203, Calendar)
DEFAULT_CODE_NAME = "3Fold SacSewer"
DEFAULT_SEPARATION = (15, 0, 0)  # customer, order, event
DEFAULT_AGENCY_FEE = 15.0
MEDIA_CENTER = {"broadcast": 316, "calendar": 317}  # CONTRATTITESTATA.CENTROMEDIA
_LABEL = "[SACSEWER]"


def gross_rate(net: float, fee_pct: float) -> float:
    """Net per-spot rate -> the gross Etere stores (rounded to cents)."""
    if not net:
        return 0.0
    return round(float(net) / (1.0 - fee_pct / 100.0), 2)


def _fmt(d: date) -> str:
    return f"{d.month}/{d.day}/{d.strftime('%y')}"


# ─── Planner (single source of truth for preview AND writer) ─────────────────


def line_plan(flight: SacSewerFlight, start_from: date, fee_pct: float) -> list[dict]:
    """Plan row -> one Etere line over the row's own dates (clipped to a later start)."""
    plan: list[dict] = []
    for ln in flight.lines:
        if ln.total_spots == 0:
            continue
        days, _ = EtereClient.check_sunday_6_7a_rule(ln.days, ln.time)
        t_from, t_to = EtereClient.parse_time_range(ln.time)
        d_from = max(ln.start, start_from)
        d_to = ln.end
        if d_to < d_from:
            raise ValueError(f"{ln.description}: ends {_fmt(d_to)} before the start {_fmt(d_from)}")
        bits = parse_day_bits(days)
        n = active_days(d_from, d_to, bits) if any(bits.values()) else 0
        if n <= 0:
            raise ValueError(
                f"{ln.description}: no {days} days from {_fmt(d_from)} to {_fmt(d_to)}"
            )
        plan.append(
            {
                "line": ln,
                "market": ln.market,
                "days": days,
                "time_range": f"{t_from}-{t_to}",
                "description": ln.description,
                "date_from": d_from,
                "date_to": d_to,
                "total_spots": ln.total_spots,
                "active_days": n,
                "max_daily": max(1, math.ceil(ln.total_spots / n)),
                "is_bonus": ln.is_bonus,
                "net_rate": ln.net_rate,
                "rate": 0.0 if ln.is_bonus else gross_rate(ln.net_rate, fee_pct),
                "duration": ln.duration,
            }
        )
    return plan


def print_plan(plan: list[dict], fee_pct: float) -> None:
    print(f"    Etere lines (all Rotation; NET -> gross at {fee_pct:g}%):")
    for p in plan:
        money = f"${p['net_rate']:.2f} -> ${p['rate']:.2f}" if p["rate"] else "bonus"
        print(
            f"      {p['description']:<42} {p['days']:<5} {p['time_range']}  "
            f"{_fmt(p['date_from'])}–{_fmt(p['date_to'])}  {p['total_spots']:>3} spots "
            f"max {p['max_daily']}/day over {p['active_days']} days  {money}"
        )
    gross = sum(p["rate"] * p["total_spots"] for p in plan)
    net = sum(p["net_rate"] * p["total_spots"] for p in plan)
    print(f"      gross ${gross:,.2f}  (net ${net:,.2f})")


def default_code(code_name: str, start: date) -> str:
    return f"{code_name} {start.strftime('%y%m')}".strip()


def default_description(client_name: str, start: date, end: date) -> str:
    a, b = start.strftime("%y%m"), end.strftime("%y%m")
    return f"{client_name} {a if a == b else f'{a}-{b}'}".strip()


# ─── customer DB / ANAGRAF ────────────────────────────────────────────────────


def _lookup_customer_db(name: str):
    try:
        import os

        from src.data_access.repositories.customer_repository import CustomerRepository
        from src.domain.enums import OrderType

        if not os.path.exists(CUSTOMER_DB_PATH):
            return None
        repo = CustomerRepository(CUSTOMER_DB_PATH)
        return repo.find_by_name(name, OrderType.SACSEWER) or repo.find_by_name_any_type(name)
    except Exception:
        return None


def _upsert_customer_db(name, customer_id, code_name, separation, billing_type, market) -> None:
    try:
        from src.data_access.repositories.customer_repository import CustomerRepository
        from src.domain.entities import Customer
        from src.domain.enums import OrderType

        CustomerRepository(CUSTOMER_DB_PATH).save(
            Customer(
                customer_id=str(customer_id),
                customer_name=name,
                order_type=OrderType.SACSEWER,
                billing_type=billing_type,
                code_name=code_name,
                separation_customer=separation[0],
                separation_order=separation[1],
                separation_event=separation[2],
                default_market=market,
            )
        )
    except Exception as exc:
        print(f"[CUSTOMER] customer DB upsert failed (non-fatal): {exc}")


def _anagraf(customer_id: int) -> dict:
    """{'name', 'agency_id', 'agency_name', 'agency_pct', 'media_center'} or {}."""
    try:
        from browser_automation.etere_direct_client import connect

        conn = connect()
        cur = conn.cursor()
        cur.execute(
            """SELECT c.RAG_SOCIAL, c.AGENZIA, a.RAG_SOCIAL, ISNULL(a.Commissione, 0), c.CENTROMEDIA
               FROM ANAGRAF c LEFT JOIN ANAGRAF a ON a.ID_ANAGRAF = c.AGENZIA
               WHERE c.ID_ANAGRAF = %s""",
            (int(customer_id),),
        )
        row = cur.fetchone()
        conn.close()
        if not row:
            return {}
        return {
            "name": str(row[0] or "").strip(),
            "agency_id": int(row[1] or 0),
            "agency_name": str(row[2] or "").strip(),
            "agency_pct": float(row[3] or 0.0),
            "media_center": int(row[4] or 0),
        }
    except Exception as exc:
        print(f"[CUSTOMER] ANAGRAF lookup failed: {exc}")
        return {}


def existing_contract(code: str) -> Optional[int]:
    """ID of the contract that already carries this code, else None."""
    try:
        from browser_automation.etere_direct_client import connect

        conn = connect()
        cur = conn.cursor()
        cur.execute(
            "SELECT TOP 1 ID_CONTRATTITESTATA FROM CONTRATTITESTATA "
            "WHERE RTRIM(COD_CONTRATTO) = %s ORDER BY ID_CONTRATTITESTATA DESC",
            (code,),
        )
        row = cur.fetchone()
        conn.close()
        return int(row[0]) if row else None
    except Exception as exc:
        print(f"[CONTRACT] lookup of '{code}' failed: {exc}")
        return None


# ─── Gather ───────────────────────────────────────────────────────────────────


def gather_sacsewer_inputs(source_path: str) -> Optional[dict]:
    """Gather inputs for a SacSewer media plan. Returns dict or None to abort."""
    doc = parse_sacsewer(source_path)

    print(f"\n{'=' * 64}")
    print(f"Agency:     {AGENCY_NAME}   buyer {doc.buyer}   revision {doc.revision_date}")
    print(f"Advertiser: {doc.advertiser}   Campaign: {doc.campaign}")
    print(f"Market:     {doc.market}   Billing cycle: {doc.billing_cycle} (stated on the plan)")
    print("Money:      NET rates, grossed up by the agency commission at entry")
    for f in doc.flights:
        print(
            f"\n  {f.label}  ({_fmt(f.start)}–{_fmt(f.end)})  {len(f.lines)} rows, "
            f"{f.paid_spots} paid + {f.bonus_spots} bonus = {f.total_spots} spots, "
            f"${f.net_total:,.2f} net"
        )
        for ln in f.lines:
            rate = f"${ln.net_rate:.2f}" if not ln.is_bonus else "bonus"
            print(f"    {ln.description:<42} :{ln.duration}  {ln.total_spots:>3} spots  {rate:>7}")

    from browser_automation.customer_defaults import prompt_customer_id

    cust = _lookup_customer_db(doc.advertiser)
    default_id = str(cust.customer_id) if cust and cust.customer_id else str(DEFAULT_CUSTOMER_ID)
    print()
    raw_id = prompt_customer_id(default_id)
    if raw_id is None:
        print("  ✗ No customer ID — aborting")
        return None
    customer_id = int(raw_id)

    anag = _anagraf(customer_id)
    if not anag:
        print(f"  ✗ ANAGRAF has no customer {customer_id} — aborting")
        return None
    if not anag["agency_id"]:
        print(
            f"  ✗ ANAGRAF {customer_id} ({anag['name']}) names no agency. This plan is entered as a "
            f"3Fold agency order (NET grossed up); link the client to 3Fold "
            f"({AGENCY_IDS['3FOLD']}) in Etere first — aborting"
        )
        return None
    fee_pct = anag["agency_pct"]
    if not 0 < fee_pct < 100:
        print(f"  ✗ Agency {anag['agency_id']} has {fee_pct:g}% commission in ANAGRAF — aborting")
        return None
    print(
        f"  [CUSTOMER] ANAGRAF {customer_id} = {anag['name']}   agency {anag['agency_id']} "
        f"{anag['agency_name']} @ {fee_pct:g}%"
    )
    if anag["agency_id"] != AGENCY_IDS["3FOLD"]:
        print(
            f"  ⚠ ANAGRAF links this client to agency {anag['agency_id']}, not 3Fold — ANAGRAF wins."
        )
    media_center_id = MEDIA_CENTER[doc.billing_cycle.lower()]
    if anag["media_center"] and anag["media_center"] != media_center_id:
        print(
            f"  ⚠ The plan says {doc.billing_cycle} billing; ANAGRAF holds media center "
            f"{anag['media_center']}. The plan's cycle is entered."
        )

    separation = DEFAULT_SEPARATION
    billing_type = "agency"
    if cust:
        billing_type = cust.billing_type or billing_type
        separation = (cust.separation_customer, cust.separation_order, cust.separation_event)
    code_name = (cust.code_name if cust and cust.code_name else "") or DEFAULT_CODE_NAME

    # ── One contract per flight: which flights, and each one's start/code/description ──
    flights: list[dict] = []
    for f in doc.flights:
        print(f"\n  --- {f.label}  ({_fmt(f.start)}–{_fmt(f.end)}) ---")
        have = existing_contract(default_code(code_name, f.start))
        if have:
            print(f"    '{default_code(code_name, f.start)}' is already in Etere (ID {have}).")
        hint = "y/N" if have else "Y/n"
        raw = input(f"  Enter this flight? [{hint}]: ").strip().lower()
        wanted = (raw in ("y", "yes")) if have else (raw not in ("n", "no"))
        if not wanted:
            print("    skipped")
            continue
        start = confirm_start_date(fmt_mmddyyyy(f.start), fmt_mmddyyyy(f.end))
        if start is None:
            print("  ✗ No flight start date — aborting")
            return None
        try:
            plan = line_plan(f, start, fee_pct)
        except ValueError as exc:
            print(f"  ✗ {exc} — aborting")
            return None
        print_plan(plan, fee_pct)
        d_code = default_code(code_name, start)
        d_desc = default_description(anag["name"] or doc.advertiser, start, f.end)
        raw = input(f"  Contract code [{d_code}]: ").strip()
        code = raw or d_code
        raw = input(f"  Description [{d_desc}]: ").strip()
        flights.append(
            {
                "label": f.label,
                "contract_code": code,
                "description": raw or d_desc,
                "start_date_override": fmt_mmddyyyy(start),
            }
        )
    if not flights:
        print("  ✗ No flight selected — nothing to enter")
        return None

    _upsert_customer_db(
        doc.advertiser, customer_id, code_name, separation, billing_type, doc.market
    )

    return {
        "customer_id": customer_id,
        "agency_pct": fee_pct,
        "billing_type": billing_type,
        "media_center_id": media_center_id,
        "separation": separation,
        "flights": flights,
        "contract_code": flights[0]["contract_code"],
        "description": flights[0]["description"],
    }


# ─── Direct DB entry ──────────────────────────────────────────────────────────


def _create_contract(
    flight: SacSewerFlight, meta: dict, inputs: dict, dry_run: bool = False
) -> bool:
    from browser_automation.etere_direct_client import EtereDirectClient, connect

    customer_id = int(inputs["customer_id"])
    separation = tuple(inputs.get("separation", DEFAULT_SEPARATION))
    fee_pct = float(inputs.get("agency_pct", DEFAULT_AGENCY_FEE))
    media_center_id = int(inputs.get("media_center_id") or MEDIA_CENTER["calendar"])
    code, description = meta["contract_code"], meta["description"]
    override = meta.get("start_date_override")
    start = parse_date(override) if override else flight.start

    conn = None
    try:
        plan = line_plan(flight, start, fee_pct)
        conn = connect()
        client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
        client.set_master_market("NYC")

        contract_id = client.create_contract_header(
            code=code,
            description=description,
            customer_id=customer_id,
            agency_id=AGENCY_IDS["3FOLD"],  # fallback; ANAGRAF (lookup) decides agency + %
            lookup_customer_defaults=True,
            media_center_id=media_center_id,
            contract_date=start,
            contract_end_date=flight.end,
            contract_type=1,
            billing_type=inputs.get("billing_type", "agency"),
            allow_rename=True,
        )
        print(f"{_LABEL} ✓ {flight.label} header: ID={contract_id} code='{code}'")

        # The header's commission is what Etere nets the gross rates by; it must be the
        # percentage the rates were grossed up with. The billing cycle is the plan's.
        cur = conn.cursor()
        cur.execute(
            "SELECT P_AGENZIA, AGENZIA, CENTROMEDIA FROM CONTRATTITESTATA "
            "WHERE ID_CONTRATTITESTATA = %s",
            (contract_id,),
        )
        p_ag, ag, mc = cur.fetchone()
        if not ag or abs(float(p_ag or 0) - fee_pct) > 0.001:
            raise RuntimeError(
                f"header agency {ag} at {p_ag}% != {fee_pct}% used for the gross-up — rolling back"
            )
        if int(mc or 0) != media_center_id:
            raise RuntimeError(f"header CENTROMEDIA {mc} != {media_center_id} — rolling back")

        for i, p in enumerate(plan, 1):
            print(
                f"  [LINE {i}] {p['market']} {p['description']}: {p['days']} {p['time_range']} "
                f"{_fmt(p['date_from'])}–{_fmt(p['date_to'])} {p['total_spots']} spots "
                f":{p['duration']} rate={p['rate']} max {p['max_daily']}/day"
            )
            client.add_contract_line(
                market=p["market"],
                days=p["days"],
                time_range=p["time_range"],
                description=p["description"],
                rate=p["rate"],
                total_spots=p["total_spots"],
                spots_per_week=0,  # no week columns on the plan -> Rotation over the flight
                max_daily_run=p["max_daily"],
                date_from=p["date_from"],
                date_to=p["date_to"],
                duration=str(p["duration"]),
                is_bonus=p["is_bonus"],
                booking_code=10 if p["is_bonus"] else 2,
                separation_intervals=separation,
            )

        # Read back what was written where the user reads it.
        cur.execute(
            "SELECT ID_CONTRATTIRIGHE, IMPORTO, N_PASSAGGI, PRENOTAZIONE, ID_BOOKINGCODE, "
            "DATESTART, DATEEND, ROWSTATUS, "
            "(SELECT COUNT(*) FROM contrattifasce f WHERE f.id_contrattirighe = r.ID_CONTRATTIRIGHE) "
            "FROM CONTRATTIRIGHE r WHERE ID_CONTRATTITESTATA = %s ORDER BY ID_CONTRATTIRIGHE",
            (contract_id,),
        )
        rows = cur.fetchall()
        if len(rows) != len(plan):
            raise RuntimeError(f"{len(rows)} lines in Etere vs {len(plan)} planned — rolling back")
        for p, row in zip(plan, rows):
            problems = []
            if abs(float(row[1] or 0) - p["rate"]) > 0.005:
                problems.append(f"rate {row[1]} vs {p['rate']}")
            if int(row[2] or 0) != p["total_spots"]:
                problems.append(f"spots {row[2]} vs {p['total_spots']}")
            if int(row[3] or 0) != 1:
                problems.append(f"scheduling type {row[3]}, not Rotation")
            if int(row[4] or 0) != (10 if p["is_bonus"] else 2):
                problems.append(f"booking code {row[4]}")
            if row[5].date() != p["date_from"] or row[6].date() != p["date_to"]:
                problems.append(f"dates {row[5].date()}..{row[6].date()}")
            if int(row[7] or 0) != 0:
                problems.append(f"ROWSTATUS {row[7]}, not 0")
            if problems:
                raise RuntimeError(
                    f"line {row[0]} ({p['description']}): {'; '.join(problems)} — rolling back"
                )
            if not row[8]:
                print(f"  ⚠ line {row[0]} ({p['description']}) loaded no program blocks")
        gross = sum(p["rate"] * p["total_spots"] for p in plan)
        print(
            f"{_LABEL} readback OK: {len(rows)} lines, {sum(p['total_spots'] for p in plan)} spots, "
            f"gross ${gross:,.2f} (net ${flight.net_total:,.2f} at {p_ag}%), "
            f"agency {ag}, media center {mc}"
        )

        if dry_run:
            conn.rollback()
            conn.close()
            print(f"{_LABEL} DRY RUN: {len(rows)} lines in txn — ROLLED BACK")
            return True
        conn.commit()
        conn.close()
        print(f"{_LABEL} ✓ {flight.label}: {len(rows)} lines committed.")
        return True

    except Exception as exc:
        print(f"{_LABEL} ✗ {flight.label}: {exc}")
        import traceback

        traceback.print_exc()
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        return False


def run_sacsewer_order(
    doc: SacSewerPlan, inputs: dict, dry_run: bool = False
) -> list[tuple[str, bool]]:
    """One contract per SELECTED flight. Returns [(contract_code, success)]."""
    selected = inputs.get("flights") or []
    if not selected:
        raise ValueError("SacSewer: the gathered answers name no flight to enter")
    results: list[tuple[str, bool]] = []
    for meta in selected:
        flight = doc.flight(meta["label"])
        if flight is None:
            raise ValueError(f"SacSewer: the plan has no flight '{meta['label']}'")
        results.append((meta["contract_code"], _create_contract(flight, meta, inputs, dry_run)))
    return results


if __name__ == "__main__":  # pragma: no cover
    import argparse

    ap = argparse.ArgumentParser(description="SacSewer media plan -> Etere (dry run rolls back)")
    ap.add_argument("pdf")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--flight", action="append", help="flight label (default: every flight)")
    a = ap.parse_args()
    d = parse_sacsewer(a.pdf)
    anag = _anagraf(DEFAULT_CUSTOMER_ID)
    fee = anag.get("agency_pct") or DEFAULT_AGENCY_FEE
    chosen = [f for f in d.flights if not a.flight or f.label in a.flight]
    for f in chosen:
        print(f"\n  {f.label}")
        print_plan(line_plan(f, f.start, fee), fee)
    if a.dry_run:
        run_sacsewer_order(
            d,
            {
                "customer_id": DEFAULT_CUSTOMER_ID,
                "agency_pct": fee,
                "billing_type": "agency",
                "media_center_id": MEDIA_CENTER[d.billing_cycle.lower()],
                "separation": DEFAULT_SEPARATION,
                "flights": [
                    {
                        "label": f.label,
                        "contract_code": f"{default_code(DEFAULT_CODE_NAME, f.start)} DRYRUN",
                        "description": default_description(
                            anag.get("name") or d.advertiser, f.start, f.end
                        ),
                        "start_date_override": fmt_mmddyyyy(f.start),
                    }
                    for f in chosen
                ],
            },
            dry_run=True,
        )
