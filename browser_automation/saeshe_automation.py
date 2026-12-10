"""
Saeshe / Cache Creek Casino Resort — direct-DB entry for the agency's "INSERTION ORDER (TV)"
PDF (one NET package amount per order).

Conventions (Lee 2026-12-09; oracles 2338 `Saeshe CC 2601 C`, 2339 `Saeshe CC 2601 V`,
1659-1661 for the single-spot shape):
  * client Cache Creek Casino = ANAGRAF 209, linked to agency Saeshe 208 at 15%, Calendar
    billing: agency, commission and billing calendar all come from ANAGRAF at entry
    (AGENCY_IDS["SAESHE"] is only the fallback);
  * the IO prints ONE net amount for the whole order. Gross = net / (1 - commission);
    the spot rate = gross / PAID spots, rounded to cents. Lee books the order as a
    package after the backwrite, so the lines only have to carry a normal spot rate;
  * spot counts are the IO's day CELLS (its printed totals are often wrong);
  * paid: one Rotation line per daypart of the paid row (M-F 7p-12a and Sa-Su 8p-12a are
    two lines) over each unbroken run of weeks, max/day = the largest day cell;
  * bonus (ROS): booked on the days the IO lists them. Each week's cells split by their
    count into (days, count) lines; consecutive weeks with the same pair are one line;
    the window is the paid daypart of those days;
  * a ":15/:15" order is a bookend: the IO count is the line's count, Top and Bottom;
  * code `Saeshe CC <yymm> <C|V>`, description `Cache Creek LNY <yyyy> <Chinese|Viet>`
    (LNY only when the IO names Lunar New Year), Customer Order ref `<job>-<C|V>`;
  * separation 15/0/0, market from the IO's "Market:" line (Sacramento → CVC).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

from browser_automation.customer_defaults import DEFAULT_DB_PATH as CUSTOMER_DB_PATH
from browser_automation.etere_client import EtereClient
from browser_automation.etere_direct_client import AGENCY_IDS, parse_day_bits
from browser_automation.line_planner import (
    broadcast_yymm,
    confirm_start_date,
    fmt_mmddyyyy,
    parse_date,
)
from browser_automation.parsers.saeshe_parser import (
    AGENCY_NAME,
    DAY_NAMES,
    SaesheOrder,
    parse_saeshe,
)

DEFAULT_CUSTOMER_ID = 209  # Cache Creek Casino
DEFAULT_CODE_NAME = "Saeshe CC"
DEFAULT_DESCRIPTION_NAME = "Cache Creek"
DEFAULT_SEPARATION = (15, 0, 0)
DEFAULT_AGENCY_FEE = 15.0
DEFAULT_MARKET = "CVC"
_MARKETS = ("CVC", "SFO", "LAX", "SEA", "HOU", "CMP", "WDC", "NYC", "MMT", "DAL")
_BILLING_NAMES = {316: "Broadcast", 317: "Calendar"}
_LABEL = "[SAESHE]"


def gross_total(net: float, fee_pct: float) -> float:
    return float(net) / (1.0 - fee_pct / 100.0)


def spot_rate(net: float, fee_pct: float, paid_spots: int) -> float:
    """The package net, grossed up, spread over the paid spots (rounded to cents)."""
    if paid_spots <= 0:
        raise ValueError("no paid spots to carry the package amount")
    return round(gross_total(net, fee_pct) / paid_spots, 2)


def days_label(days) -> str:
    """(0,1,2,3,4) → 'M-F'; (0,1,4) → 'M,Tu,F'; (2,) → 'W'."""
    days = sorted(days)
    if not days:
        raise ValueError("a line with no days")
    if len(days) == 1:
        return DAY_NAMES[days[0]]
    if days == list(range(days[0], days[-1] + 1)):
        return f"{DAY_NAMES[days[0]]}-{DAY_NAMES[days[-1]]}"
    return ",".join(DAY_NAMES[d] for d in days)


# ─── Planner (single source of truth for preview AND writer) ─────────────────


def creative_tag(order: SaesheOrder, creative: str) -> str:
    """'C1' for '... (Creative #1)': the IO's own number, else the creative's place in the IO."""
    m = re.search(r"Creative\s*#?\s*(\d+)", creative or "", re.IGNORECASE)
    if m:
        return f"C{int(m.group(1))}"
    return f"C{order.creatives.index(creative) + 1}"


def _creative_weeks(order: SaesheOrder, kind: str, creative: str, start_from: date):
    """(monday, 7 day cells) per week for one creative; days before the start are dropped."""
    out = []
    for w in order.weeks:
        cells = [0] * 7
        for r in w.rows:
            if r.kind == kind and r.creative == creative:
                for i, (d, c) in enumerate(zip(w.dates, r.counts)):
                    if d >= start_from:
                        cells[i] += c
        out.append((w.monday, cells))
    return out


def line_plan(order: SaesheOrder, start_from: date, fee_pct: float) -> list[dict]:
    """Lines as entered (Lee 12/10/2026).

    PAID: one line per creative, per daypart, per WEEK; consecutive weeks join only when
    their day cells are the same. Etere's scheduler places the daily maximum every day
    until a line is full, so one line over the flight ran out of spots before the end of
    the order (3326: 98 spots, max 4/day). A week's line holds that week's spots.
    BONUS: the IO's own days, per creative.
    Every description ends with the creative tag (C1, C2 ...), so traffic is per line.
    """
    rate = spot_rate(order.net_total, fee_pct, order.paid_spots)
    net_rate = order.net_total / order.paid_spots
    plan: list[dict] = []

    def add(kind, tag, seg, days, d_from, d_to, total, per_week, max_daily):
        label = days_label(days)
        t_from, t_to = EtereClient.parse_time_range(seg.time)
        bits = parse_day_bits(label)
        want = {DAY_NAMES[d] for d in days}
        got = {n for n, key in zip(DAY_NAMES, list(bits)) if bits[key]}
        if len(got) != len(want):
            raise ValueError(f"day pattern {label!r} did not parse to {sorted(want)}")
        desc = (
            f"{label} {order.language_name} {tag}"
            if kind == "paid"
            else f"BNS {label} {order.language_name} ROS {tag}"
        )
        plan.append(
            {
                "kind": kind,
                "creative": tag,
                "days": label,
                "time_range": f"{t_from}-{t_to}",
                "description": desc[:60],
                "date_from": d_from,
                "date_to": d_to,
                "total_spots": total,
                "spots_per_week": per_week,
                "max_daily": max_daily,
                "is_bonus": kind == "bonus",
                "rate": rate if kind == "paid" else 0.0,
                "net_rate": net_rate if kind == "paid" else 0.0,
                "length_sec": order.length_sec,
                "is_bookend": order.is_bookend,
            }
        )

    week = timedelta(days=7)
    runs: list[dict] = []
    for creative in order.creatives:
        tag = creative_tag(order, creative)

        # paid: a run of consecutive weeks with the same day cells
        paid_weeks = _creative_weeks(order, "paid", creative, start_from)
        for si, seg in enumerate(order.segments):
            run = None
            for mon, counts in paid_weeks:
                cells = tuple(counts[i] if i in seg.days else 0 for i in range(7))
                if not any(cells):
                    run = None
                    continue
                if run and run["cells"] == cells and mon - run["last"] == week:
                    run["last"] = mon
                    run["weeks"] += 1
                    continue
                run = {
                    "kind": "paid",
                    "tag": tag,
                    "si": si,
                    "cells": cells,
                    "first": mon,
                    "last": mon,
                    "weeks": 1,
                }
                runs.append(run)

        # bonus: the IO's own days. (daypart, days, count) per week; equal neighbours merge
        open_lines: dict[tuple, dict] = {}
        for mon, counts in _creative_weeks(order, "bonus", creative, start_from):
            keys = set()
            for si, seg in enumerate(order.segments):
                by_count: dict[int, list[int]] = {}
                for i in seg.days:
                    if counts[i]:
                        by_count.setdefault(counts[i], []).append(i)
                for count, days in by_count.items():
                    keys.add((si, tuple(days), count))
            for key in list(open_lines):
                if key not in keys or mon - open_lines[key]["last"] != week:
                    del open_lines[key]
            for key in sorted(keys):
                if key in open_lines:
                    open_lines[key]["last"] = mon
                    open_lines[key]["weeks"] += 1
                else:
                    si, days, count = key
                    cells = tuple(count if i in days else 0 for i in range(7))
                    open_lines[key] = {
                        "kind": "bonus",
                        "tag": tag,
                        "si": si,
                        "cells": cells,
                        "first": mon,
                        "last": mon,
                        "weeks": 1,
                    }
                    runs.append(open_lines[key])

    # paid lines first, each group in date order, then by creative and daypart
    for r in sorted(
        runs, key=lambda r: (r["kind"] != "paid", r["first"], r["tag"], r["si"], r["cells"])
    ):
        days = [i for i in range(7) if r["cells"][i]]
        per_week = sum(r["cells"])
        add(
            r["kind"],
            r["tag"],
            order.segments[r["si"]],
            days,
            r["first"] + timedelta(days=days[0]),
            r["last"] + timedelta(days=days[-1]),
            per_week * r["weeks"],
            per_week,
            max(r["cells"]),
        )
    return plan


def plan_spots(plan: list[dict], kind: str) -> int:
    return sum(p["total_spots"] for p in plan if p["kind"] == kind)


def print_plan(order: SaesheOrder, plan: list[dict], fee_pct: float) -> None:
    gross = gross_total(order.net_total, fee_pct)
    print(
        f"\n  Etere lines (package NET ${order.net_total:,.2f} → gross ${gross:,.2f} at {fee_pct:g}% "
        f"÷ {order.paid_spots} paid spots):"
    )
    for p in plan:
        money = f"${p['rate']:>7.2f}" if p["rate"] else "   bonus"
        print(
            f"    {p['description']:<28} {p['time_range']}  "
            f"{fmt_mmddyyyy(p['date_from'])}–{fmt_mmddyyyy(p['date_to'])}  "
            f"{p['total_spots']:>3} spots  max {p['max_daily']}/day  {money}"
            f"{'  bookend' if p['is_bookend'] else ''}"
        )
    paid, bonus = plan_spots(plan, "paid"), plan_spots(plan, "bonus")
    lines_gross = sum(p["rate"] * p["total_spots"] for p in plan)
    print(
        f"    {paid} paid + {bonus} bonus = {paid + bonus} spots   lines gross ${lines_gross:,.2f} "
        f"(package ${gross:,.2f}, rounding ${lines_gross - gross:+,.2f})"
    )
    if paid != order.paid_spots or bonus != order.bonus_spots:
        print(
            f"    ⚠ the IO orders {order.paid_spots} paid + {order.bonus_spots} bonus; "
            f"{order.paid_spots - paid} paid and {order.bonus_spots - bonus} bonus fall before the start date"
        )


# ─── customers.db / ANAGRAF ───────────────────────────────────────────────────


def _lookup_customer_db(name: str):
    try:
        import os

        from src.data_access.repositories.customer_repository import CustomerRepository
        from src.domain.enums import OrderType

        if not os.path.exists(CUSTOMER_DB_PATH):
            return None
        repo = CustomerRepository(CUSTOMER_DB_PATH)
        return repo.find_by_name(name, OrderType.SAESHE) or repo.find_by_name_any_type(name)
    except Exception:
        return None


def _upsert_customer_db(
    name, customer_id, code_name, description_name, separation, billing_type, market
) -> None:
    try:
        from src.data_access.repositories.customer_repository import CustomerRepository
        from src.domain.entities import Customer
        from src.domain.enums import OrderType

        CustomerRepository(CUSTOMER_DB_PATH).save(
            Customer(
                customer_id=str(customer_id),
                customer_name=name,
                order_type=OrderType.SAESHE,
                billing_type=billing_type,
                code_name=code_name,
                description_name=description_name,
                separation_customer=separation[0],
                separation_order=separation[1],
                separation_event=separation[2],
                default_market=market,
            )
        )
    except Exception as exc:
        print(f"[CUSTOMER] customers.db upsert failed (non-fatal): {exc}")


def _anagraf_defaults(customer_id: int) -> dict:
    """{'name', 'agency_id', 'agency_name', 'agency_pct', 'media_center_id'} or {}."""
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
            "media_center_id": int(row[4] or 0),
        }
    except Exception as exc:
        print(f"[CUSTOMER] ANAGRAF lookup failed: {exc}")
        return {}


# ─── Gather ───────────────────────────────────────────────────────────────────


def default_code(code_name: str, order: SaesheOrder, start: date) -> str:
    return f"{code_name} {broadcast_yymm(start)} {order.language_code}".strip()


def default_description(description_name: str, order: SaesheOrder, start: date) -> str:
    yymm = broadcast_yymm(start)
    if order.campaign == "Lunar New Year":
        return f"{description_name} LNY 20{yymm[:2]} {order.language_name}"
    return f"{description_name} {yymm} {order.language_name}"


def gather_saeshe_inputs(source_path: str) -> Optional[dict]:
    """Gather inputs for a Saeshe insertion order. Returns dict or None to abort."""
    order = parse_saeshe(source_path)

    print(f"\n{'=' * 64}")
    print(f"Agency:     {AGENCY_NAME}   Job {order.job}   IO dated {order.order_date}")
    print(f"Client:     {order.client}   {order.language_name}")
    print(f"Market:     {order.market_name} → {order.market_code or '?'}")
    print(f"Flight:     {fmt_mmddyyyy(order.flight_start)} → {fmt_mmddyyyy(order.flight_end)}")
    print(
        f"Spots:      :{order.length_sec}{' bookend pairs' if order.is_bookend else ''}   "
        f"{order.paid_spots} paid + {order.bonus_spots} bonus = {order.total_spots} (from the day cells)"
    )
    print(f"Money:      NET ${order.net_total:,.2f} package for the whole order")
    print("\n  IO weeks (M Tu W Th F Sa Su):")
    for w in order.weeks:
        paid = " ".join(str(c) if c else "." for c in w.day_counts("paid"))
        bns = " ".join(str(c) if c else "." for c in w.day_counts("bonus"))
        print(
            f"    {w.monday.month:>2}/{w.monday.day:<2}/{w.monday.year % 100:02d}  paid {paid} = {w.total('paid'):>2}"
            f"   bonus {bns} = {w.total('bonus'):>2}"
        )
    for x in order.warnings:
        print(f"  ⚠ {x}")
    if order.warnings:
        # The daily cells are always the order, never the printed weekly totals; the
        # question stays so the operator SEES the IO is wrong and agrees (Lee 12/10/2026).
        raw = input(
            "  The IO's printed totals do not match its day cells (above). "
            "Enter the day cells? [Y/n]: "
        )
        if raw.strip().lower() in ("n", "no"):
            print("  ✗ Aborted")
            return None

    raw = input(f"  Market [{order.market_code or DEFAULT_MARKET}]: ").strip().upper()
    market_code = (order.market_code or DEFAULT_MARKET) if not raw or raw in ("Y", "YES") else raw
    if market_code not in _MARKETS:
        print("  ✗ Unknown market — aborting")
        return None

    start_override = confirm_start_date(order.flight_start, order.flight_end)
    if start_override is None:
        print("  ✗ No flight start date — aborting")
        return None

    from browser_automation.customer_defaults import prompt_customer_id

    cust = _lookup_customer_db(order.client)
    default_id = str(cust.customer_id) if cust and cust.customer_id else str(DEFAULT_CUSTOMER_ID)
    raw_id = prompt_customer_id(default_id)
    if raw_id is None:
        print("  ✗ No customer ID — aborting")
        return None
    customer_id = int(raw_id)

    anag = _anagraf_defaults(customer_id)
    cust_name = anag.get("name") or (cust.customer_name if cust else "") or order.client
    agency_id = anag.get("agency_id") or AGENCY_IDS["SAESHE"]
    fee_pct = anag.get("agency_pct") if anag.get("agency_id") else DEFAULT_AGENCY_FEE
    billing_calendar = _BILLING_NAMES.get(anag.get("media_center_id", 0), "?")
    print(
        f"  [CUSTOMER] ANAGRAF {customer_id} = {cust_name}   agency {agency_id} "
        f"{anag.get('agency_name') or AGENCY_NAME} @ {fee_pct:g}%   billing {billing_calendar}"
    )
    if agency_id != AGENCY_IDS["SAESHE"]:
        print(
            f"  ⚠ ANAGRAF links this client to agency {agency_id}, not Saeshe ({AGENCY_IDS['SAESHE']}) — ANAGRAF wins."
        )

    separation = DEFAULT_SEPARATION
    billing_type = "agency"
    if cust:
        billing_type = cust.billing_type or billing_type
        separation = (cust.separation_customer, cust.separation_order, cust.separation_event)
    code_name = (cust.code_name if cust and getattr(cust, "code_name", "") else "") or (
        DEFAULT_CODE_NAME
    )
    description_name = (
        cust.description_name if cust and getattr(cust, "description_name", "") else ""
    ) or DEFAULT_DESCRIPTION_NAME

    plan = line_plan(order, start_override, fee_pct)
    print_plan(order, plan, fee_pct)
    lost = order.total_spots - plan_spots(plan, "paid") - plan_spots(plan, "bonus")
    if lost:
        raw = (
            input(f"  {lost} ordered spot(s) will NOT be entered. Continue? [y/N]: ")
            .strip()
            .lower()
        )
        if raw not in ("y", "yes"):
            print("  ✗ Aborted")
            return None

    d_code = default_code(code_name, order, start_override)
    d_desc = default_description(description_name, order, start_override)
    print()
    raw = input(f"  Contract code [{d_code}]: ").strip()
    contract_code = raw or d_code
    raw = input(f"  Description [{d_desc}]: ").strip()
    description = raw or d_desc
    raw = input(f"  Customer Order ref [{order.customer_ref}]: ").strip()
    customer_ref = raw or order.customer_ref

    _upsert_customer_db(
        order.client,
        customer_id,
        code_name=code_name,
        description_name=description_name,
        separation=separation,
        billing_type=billing_type,
        market=market_code,
    )

    return {
        "customer_id": customer_id,
        "agency_id": agency_id,
        "agency_pct": fee_pct,
        "billing_type": billing_type,
        "separation": separation,
        "contract_code": contract_code,
        "description": description,
        "customer_ref": customer_ref,
        "start_date_override": fmt_mmddyyyy(start_override),
        "market": market_code,
    }


# ─── Direct DB entry ──────────────────────────────────────────────────────────


def _create_saeshe_contract(
    order: SaesheOrder, inputs: dict, dry_run: bool = False
) -> Optional[str]:
    from browser_automation.etere_direct_client import EtereDirectClient, connect

    customer_id = inputs.get("customer_id")
    if customer_id is None:
        print(f"{_LABEL} ✗ No customer_id")
        return None
    separation = tuple(inputs.get("separation", DEFAULT_SEPARATION))
    billing_type = inputs.get("billing_type", "agency")
    override = inputs.get("start_date_override")
    flight_start_d = parse_date(override) if override else order.flight_start
    contract_code = inputs.get("contract_code") or default_code(
        DEFAULT_CODE_NAME, order, flight_start_d
    )
    description = inputs.get("description") or default_description(
        DEFAULT_DESCRIPTION_NAME, order, flight_start_d
    )
    market_code = inputs.get("market") or order.market_code or DEFAULT_MARKET
    customer_ref = inputs.get("customer_ref") or order.customer_ref
    fee_pct = float(inputs.get("agency_pct", DEFAULT_AGENCY_FEE))

    conn = None
    try:
        plan = line_plan(order, flight_start_d, fee_pct)
        if not plan:
            raise RuntimeError("nothing to enter after the start date")
        conn = connect()
        client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
        client.set_master_market("NYC")

        contract_id = client.create_contract_header(
            code=contract_code,
            description=description,
            customer_id=int(customer_id),
            agency_id=AGENCY_IDS["SAESHE"],  # fallback; ANAGRAF (lookup) decides agency + %
            lookup_customer_defaults=True,  # also the billing calendar (Cache Creek = Calendar)
            contract_date=min(p["date_from"] for p in plan),
            contract_end_date=max(p["date_to"] for p in plan),
            contract_type=1,
            billing_type=billing_type,
            customer_order_ref=customer_ref,
            allow_rename=True,
        )
        print(
            f"{_LABEL} ✓ Contract header: ID={contract_id}  code='{contract_code}'  ref='{customer_ref}'"
        )

        cur = conn.cursor()
        cur.execute(
            "SELECT P_AGENZIA, AGENZIA, CUSTOMERREF, CENTROMEDIA FROM CONTRATTITESTATA "
            "WHERE ID_CONTRATTITESTATA = %s",
            (contract_id,),
        )
        p_ag, ag, ref, centro = cur.fetchone()
        if abs(float(p_ag or 0) - fee_pct) > 0.001:
            raise RuntimeError(
                f"header commission {p_ag}% != {fee_pct}% used for the gross-up — rolling back"
            )
        if (ref or "").strip() != customer_ref:
            raise RuntimeError(f"CUSTOMERREF readback {ref!r} != {customer_ref!r} — rolling back")

        for i, p in enumerate(plan, 1):
            print(
                f"  [LINE {i}] {market_code} {p['description']}: {p['time_range']} "
                f"{fmt_mmddyyyy(p['date_from'])}–{fmt_mmddyyyy(p['date_to'])} "
                f"{p['total_spots']} spots :{p['length_sec']}s rate={p['rate']} max {p['max_daily']}/day"
            )
            client.add_contract_line(
                market=market_code,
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
                # every line is Rotation (the oracles are); a bookend keeps Top and Bottom
                scheduling_type=None if p["is_bookend"] else 1,
                separation_intervals=separation,
            )

        # Read back what was written where the user reads it.
        cur.execute(
            "SELECT ID_CONTRATTIRIGHE, IMPORTO, N_PASSAGGI, PRENOTAZIONE, ID_BOOKINGCODE, "
            "DATESTART, DATEEND, ROWSTATUS, LUNEDI, MARTEDI, MERCOLEDI, GIOVEDI, VENERDI, SABATO, "
            "DOMENICA FROM CONTRATTIRIGHE WHERE ID_CONTRATTITESTATA = %s ORDER BY ID_CONTRATTIRIGHE",
            (contract_id,),
        )
        rows = cur.fetchall()
        if len(rows) != len(plan):
            raise RuntimeError(f"{len(rows)} lines in Etere vs {len(plan)} planned — rolling back")
        for p, row in zip(plan, rows):
            if abs(float(row[1] or 0) - p["rate"]) > 0.005 or int(row[2] or 0) != p["total_spots"]:
                raise RuntimeError(
                    f"line {row[0]} readback rate={row[1]} spots={row[2]} vs planned "
                    f"{p['rate']}/{p['total_spots']} — rolling back"
                )
            if int(row[3] or 0) != 1 and not p["is_bookend"]:
                raise RuntimeError(f"line {row[0]} is not Rotation (PRENOTAZIONE={row[3]})")
            if row[5].date() != p["date_from"] or row[6].date() != p["date_to"]:
                raise RuntimeError(
                    f"line {row[0]} dates {row[5]}..{row[6]} are not the planned ones"
                )
            if int(row[7] or 0) != 0:
                raise RuntimeError(f"line {row[0]} ROWSTATUS={row[7]}, expected 0 (Ready)")
            got = sum(1 for v in row[8:15] if v)
            want = sum(1 for v in parse_day_bits(p["days"]).values() if v)
            if got != want:
                raise RuntimeError(
                    f"line {row[0]} has {got} day flags, planned {want} ({p['days']})"
                )
        gross = sum(p["rate"] * p["total_spots"] for p in plan)
        print(
            f"{_LABEL} readback OK: {len(rows)} lines, {plan_spots(plan, 'paid')} paid + "
            f"{plan_spots(plan, 'bonus')} bonus, gross ${gross:,.2f} (package net "
            f"${order.net_total:,.2f} at {fee_pct:g}%), ref {ref!r}, agency {ag}, commission {p_ag}%, "
            f"billing {_BILLING_NAMES.get(int(centro or 0), centro)}"
        )

        if dry_run:
            conn.rollback()
            conn.close()
            print(f"{_LABEL} DRY RUN: {len(rows)} lines in txn — ROLLED BACK")
            return contract_code

        conn.commit()
        conn.close()
        print(f"{_LABEL} ✓ {len(rows)} lines committed.")
        return contract_code

    except Exception as exc:
        print(f"{_LABEL} ✗ {exc}")
        import traceback

        traceback.print_exc()
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        return None


def run_saeshe_order(order: SaesheOrder, inputs: dict) -> list[tuple[str, bool]]:
    """One contract per IO. Returns [(contract_code, success)]."""
    code = _create_saeshe_contract(order, inputs)
    label = inputs.get("contract_code") or DEFAULT_CODE_NAME
    return [(label, code is not None)]


if __name__ == "__main__":  # pragma: no cover
    import argparse

    ap = argparse.ArgumentParser(description="Saeshe insertion order → Etere (dry run rolls back)")
    ap.add_argument("pdf")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--start", help="start date m/d/yyyy (default: the IO's)")
    a = ap.parse_args()
    o = parse_saeshe(a.pdf)
    for x in o.warnings:
        print("⚠", x)
    start = parse_date(a.start) if a.start else o.flight_start
    anag = _anagraf_defaults(DEFAULT_CUSTOMER_ID)
    fee = anag.get("agency_pct") or DEFAULT_AGENCY_FEE
    print_plan(o, line_plan(o, start, fee), fee)
    if a.dry_run:
        inputs = {
            "customer_id": DEFAULT_CUSTOMER_ID,
            "agency_pct": fee,
            "billing_type": "agency",
            "separation": DEFAULT_SEPARATION,
            "contract_code": f"{default_code(DEFAULT_CODE_NAME, o, start)} DRYRUN",
            "description": default_description(DEFAULT_DESCRIPTION_NAME, o, start),
            "customer_ref": o.customer_ref,
            "start_date_override": fmt_mmddyyyy(start),
            "market": o.market_code or DEFAULT_MARKET,
        }
        _create_saeshe_contract(o, inputs, dry_run=True)
