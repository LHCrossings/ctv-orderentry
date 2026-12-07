"""
Sacramento County Water Agency (SCWA) Automation

Handles browser automation for SCWA Crossings TV media proposal orders.

Structure:
- One Etere contract per order
- One line per language block
- All lines are ROS paid spots (COM, spot_code=2) — NOT bonus
- Rate = Promo Unit Cost from the PDF
- Total spots covers the full flight; no weekly breakdown
- Max daily run = ceil(total_spots / eligible_days_in_flight)
- No agency: direct client billing
- Late order: when the flight starts tomorrow or earlier the gather asks for
  the real start date. A line keeps ALL its spots and opens on that date, so
  its max/day is recalculated over the days that remain; a line with no
  eligible day left cannot be delivered and needs an explicit "y" to enter
  the order without it. `_line_plan` drives both the preview and the writer.

ROS schedule (as of Apr 1, 2026):
  Chinese (M/C):   M-Su  6a–11:59p
  Filipino:        M-Su  4p–7p
  Hmong:           Sa-Su 6p–8p
  South Asian:     M-Su  1p–4p
  Vietnamese:      M-Su  10a–1p   ← updated Apr 1, 2026 (was 11a–1p)
"""

import math
import os
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

_project_root = Path(__file__).parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from browser_automation.etere_client import EtereClient
from browser_automation.line_planner import active_days, confirm_start_date, fmt_mmddyyyy
from browser_automation.parsers.scwa_parser import SCWAOrder, parse_scwa_pdf
from src.domain.enums import OrderType, SeparationInterval

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

SCWA_MARKET     = "CVC"
SCWA_SEPARATION = SeparationInterval.SCWA.value   # (15, 0, 0)
from browser_automation.customer_defaults import DEFAULT_DB_PATH as CUSTOMER_DB_PATH

# ROS schedule per language key → (days, time_str)
# Vietnamese updated Apr 1, 2026: was 11a-1p, now 10a-1p
_ROS_MAP: dict[str, tuple[str, str]] = {
    'chinese':     ('M-Su',  '6a-11:59p'),
    'filipino':    ('M-Su',  '4p-7p'),
    'hmong':       ('Sa-Su', '6p-8p'),
    'south asian': ('M-Su',  '1p-4p'),
    'vietnamese':  ('M-Su',  '10a-1p'),
}


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _parse_date(date_str: str) -> date:
    """Convert MM/DD/YYYY string to date object."""
    return datetime.strptime(date_str, '%m/%d/%Y').date()


def _secs_to_duration(seconds: int) -> str:
    """Convert duration in seconds to Etere duration string (e.g. 30 → ':30')."""
    return f":{seconds}"


# ─────────────────────────────────────────────────────────────────────────────
# LANGUAGE MAPPING
# ─────────────────────────────────────────────────────────────────────────────

def _language_key(language_block: str) -> str:
    """
    Map a language block label to a _ROS_MAP key.

    "Chinese (Mandarin /Cantonese, excluding Children)" → "chinese"
    "South Asian (Hindi/Punjabi)"                       → "south asian"
    "Filipino"                                          → "filipino"
    "Hmong"                                             → "hmong"
    "Vietnamese"                                        → "vietnamese"
    """
    lb = language_block.lower()
    if any(k in lb for k in ('chinese', 'mandarin', 'cantonese')):
        return 'chinese'
    if 'south asian' in lb or 'hindi' in lb or 'punjabi' in lb:
        return 'south asian'
    if 'filipino' in lb or 'tagalog' in lb:
        return 'filipino'
    if 'hmong' in lb:
        return 'hmong'
    if 'vietnamese' in lb:
        return 'vietnamese'
    return ''


# ─────────────────────────────────────────────────────────────────────────────
# LINE PLAN (single source of truth for the gather preview AND the writer)
# ─────────────────────────────────────────────────────────────────────────────

def _flight(order: SCWAOrder) -> tuple[date, date]:
    """Earliest line start and latest line end (the order has no header dates)."""
    return (min(_parse_date(ln.start_date) for ln in order.lines),
            max(_parse_date(ln.end_date) for ln in order.lines))


def _line_plan(order: SCWAOrder, start_from: Optional[date] = None) -> tuple[list[dict], list[str]]:
    """One Etere line per proposal line, with a late start applied.

    A line that opens before `start_from` opens ON it and keeps every spot, so
    its max/day is recalculated over the eligible days that remain. A line with
    no eligible day on or after `start_from` is left out and reported in
    `notes`, as is a line whose language block has no ROS window.

    Returns (plan, notes). Each plan row carries `line_idx`, the line's index
    in `order.lines` (the per-line language answers are keyed on it).
    """
    from browser_automation.etere_direct_client import parse_day_bits

    plan: list[dict] = []
    notes: list[str] = []
    for line_idx, line in enumerate(order.lines):
        lang_label = line.language_block.split('(')[0].strip()
        lang_key = _language_key(line.language_block)
        if not lang_key or lang_key not in _ROS_MAP:
            notes.append(f"{line.total_spots} spot(s) not entered: unknown language block "
                         f"{line.language_block!r}")
            continue

        days, time_str = _ROS_MAP[lang_key]
        time_from, time_to = EtereClient.parse_time_range(time_str)
        days, _ = EtereClient.check_sunday_6_7a_rule(days, time_str)

        orig_from = _parse_date(line.start_date)
        date_to = _parse_date(line.end_date)
        date_from = max(orig_from, start_from) if start_from else orig_from
        n_days = active_days(date_from, date_to, parse_day_bits(days)) if date_from <= date_to else 0
        if n_days == 0:
            notes.append(f"{line.total_spots} spot(s) dropped: {lang_label} "
                         f"{line.start_date}–{line.end_date} has no {days} day on or after "
                         f"{fmt_mmddyyyy(date_from)}")
            continue

        plan.append({
            'line_idx':    line_idx,
            'line':        line,
            'label':       lang_label,
            'days':        days,
            'time_range':  f"{time_from}-{time_to}",
            'description': f"{days} {lang_label} ROS",
            'date_from':   date_from,
            'date_to':     date_to,
            'total_spots': line.total_spots,
            'active_days': n_days,
            'max_daily':   max(1, math.ceil(line.total_spots / n_days)),
            'moved':       date_from != orig_from,
        })
    return plan, notes


def _print_plan(plan: list[dict]) -> None:
    for p in plan:
        tag = "  ← late start" if p['moved'] else ""
        print(f"    {p['description']:<24} {fmt_mmddyyyy(p['date_from'])}–{fmt_mmddyyyy(p['date_to'])}  "
              f"{p['total_spots']:>3} spots  max {p['max_daily']}/day over {p['active_days']} day(s)  "
              f"${p['line'].rate:,.2f}{tag}")


# ─────────────────────────────────────────────────────────────────────────────
# CUSTOMER DB
# ─────────────────────────────────────────────────────────────────────────────

def _lookup_customer(advertiser: str) -> Optional[int]:
    if not os.path.exists(CUSTOMER_DB_PATH):
        return None
    try:
        from src.data_access.repositories.customer_repository import CustomerRepository
        repo = CustomerRepository(CUSTOMER_DB_PATH)
        customer = (
            repo.find_by_name(advertiser, OrderType.SCWA) or
            repo.find_by_name_fuzzy(advertiser, OrderType.SCWA)
        )
        return int(customer.customer_id) if customer else None
    except Exception as exc:
        print(f"[CUSTOMER DB] ⚠ Lookup failed: {exc}")
        return None


def _upsert_customer(customer_id: int, advertiser: str) -> None:
    try:
        from src.data_access.repositories.customer_repository import CustomerRepository
        from src.domain.entities import Customer
        repo = CustomerRepository(CUSTOMER_DB_PATH)
        repo.save(Customer(
            customer_id=str(customer_id),
            customer_name=advertiser,
            order_type=OrderType.SCWA,
            billing_type="client",
            default_market=SCWA_MARKET,
            separation_customer=SCWA_SEPARATION[0],
            separation_order=SCWA_SEPARATION[1],
            separation_event=SCWA_SEPARATION[2],
        ))
        print(f"[CUSTOMER DB] ✓ Saved: {advertiser} → ID {customer_id}")
    except Exception as exc:
        print(f"[CUSTOMER DB] ✗ Save failed: {exc}")


# ─────────────────────────────────────────────────────────────────────────────
# DIRECT DB ENTRY
# ─────────────────────────────────────────────────────────────────────────────

def _create_scwa_contract_direct(order: SCWAOrder, inputs: dict) -> Optional[int]:
    """Enter SCWA order directly via DB stored procedures (no browser).

    Returns contract_id on success, None on failure (rolls back fully).
    """
    from browser_automation.etere_direct_client import EtereDirectClient, connect

    customer_id = inputs.get('customer_id')
    if customer_id is None:
        print("[SCWA DIRECT] ✗ No customer_id — cannot enter without a known ID")
        return None

    conn = None
    try:
        conn = connect()
        client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
        client.set_master_market("NYC")

        separation = inputs.get('separation', SCWA_SEPARATION)

        override = inputs.get('start_date_override')
        plan, notes = _line_plan(order, _parse_date(override) if override else None)
        for note in notes:
            print(f"  ⚠ {note}")
        if not plan:
            print("[SCWA DIRECT] ✗ No line can be entered for this start date")
            conn.close()
            return None

        contract_id = client.create_contract_header(
            code=inputs['contract_code'],
            description=inputs['description'],
            customer_id=int(customer_id),
            contract_date=min(p['date_from'] for p in plan),
            contract_end_date=max(p['date_to'] for p in plan),
            contract_type=1,
            billing_type="client",
            note=inputs.get('notes', ''),
            customer_order_ref='',
            allow_rename=True,
        )
        if not contract_id:
            print("[SCWA DIRECT] ✗ Failed to create contract header")
            return None
        print(f"[SCWA DIRECT] ✓ Contract header ID={contract_id}")

        line_languages = inputs.get('line_languages') or []

        line_count = 0
        for p in plan:
            line, line_idx = p['line'], p['line_idx']
            line_count += 1
            print(f"  [LINE {line_count}] {p['label']}: {fmt_mmddyyyy(p['date_from'])}–"
                  f"{fmt_mmddyyyy(p['date_to'])} {p['total_spots']} spots @ ${line.rate} "
                  f"max {p['max_daily']}/day")

            client.add_contract_line(
                market=SCWA_MARKET,
                days=p['days'],
                time_range=p['time_range'],
                description=p['description'],
                rate=float(line.rate),
                total_spots=p['total_spots'],
                spots_per_week=0,
                max_daily_run=p['max_daily'],
                date_from=p['date_from'],
                date_to=p['date_to'],
                duration=_secs_to_duration(line.duration_seconds),
                is_bonus=False,
                booking_code=2,   # always Paid Commercial for SCWA
                separation_intervals=separation,
                language=line_languages[line_idx] if line_idx < len(line_languages) else None,
            )

        conn.commit()
        conn.close()
        print(f"[SCWA DIRECT] ✓ {line_count} lines committed.")
        return contract_id

    except Exception as exc:
        print(f"[SCWA DIRECT] ✗ {exc}")
        import traceback
        traceback.print_exc()
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        return None


# ─────────────────────────────────────────────────────────────────────────────
# UPFRONT INPUT GATHERING
# ─────────────────────────────────────────────────────────────────────────────

def gather_scwa_inputs(pdf_path: str) -> Optional[dict]:
    """
    Parse PDF and gather all user inputs before the browser session opens.

    Returns dict with contract_code, description, notes, customer_id, separation.
    Returns None if user cancels.
    """
    print("\n" + "=" * 70)
    print("SACRAMENTO COUNTY WATER AGENCY — INPUT COLLECTION")
    print("=" * 70)

    print("\n[PARSE] Reading PDF…")
    try:
        order = parse_scwa_pdf(pdf_path)
    except Exception as exc:
        print(f"[PARSE] ✗ Failed: {exc}")
        return None

    print(f"\nAdvertiser: {order.advertiser}")
    print(f"Contact:    {order.contact}  {order.email}")
    print(f"Campaign:   {order.campaign}")
    print(f"Market:     {order.market}")
    total_spots = sum(ln.total_spots for ln in order.lines)
    total_cost  = sum(ln.total_spots * ln.rate for ln in order.lines)
    print(f"Lines:      {len(order.lines)}  ({total_spots} spots, ${total_cost:,.2f})")

    # ── Start date (asked when the order is late) + the lines it produces ──
    flight_start, flight_end = _flight(order)
    start = confirm_start_date(flight_start, flight_end)
    plan, plan_notes = _line_plan(order, start)
    print(f"\n  Etere lines for a {fmt_mmddyyyy(start)} start:")
    _print_plan(plan)
    if plan_notes:
        entered = sum(p['total_spots'] for p in plan)
        print("\n  ⚠ Some spots will NOT be entered:")
        for note in plan_notes:
            print(f"      - {note}")
        print(f"    Entering {entered} of {total_spots} ordered spots.")
        if not plan or input("  Enter the order without them? (y/n): ").strip().lower() not in ('y', 'yes'):
            print("  ✗ Cancelled — nothing entered")
            return None
    print()

    # ── Customer lookup ────────────────────────────────────────────────────
    customer_id = _lookup_customer(order.advertiser)
    if customer_id:
        print(f"[CUSTOMER] ✓ Found in DB: {order.advertiser} → ID {customer_id}")
    else:
        print(f"[CUSTOMER] Not found in DB for '{order.advertiser}'")
        raw_id = input("  Enter Etere customer ID (or blank to select in browser): ").strip()
        if raw_id.isdigit():
            customer_id = int(raw_id)
            save_yn = input(
                f"  Save '{order.advertiser}' (ID {customer_id}) to DB? (y/n): "
            ).strip().lower()
            if save_yn == 'y':
                _upsert_customer(customer_id, order.advertiser)
    print()

    # Build yymm from flight dates
    from datetime import datetime as _dt
    _starts = sorted(order.lines, key=lambda ln: _dt.strptime(ln.start_date, '%m/%d/%Y'))
    _ends   = sorted(order.lines, key=lambda ln: _dt.strptime(ln.end_date,   '%m/%d/%Y'))
    fs = _starts[0].start_date   # earliest start (MM/DD/YYYY)
    fe = _ends[-1].end_date      # latest end
    yy = fs[8:10]
    start_mm = fs[0:2]
    end_mm   = fe[0:2]
    code_yymm = f"{yy}{start_mm}"                                          # first month only
    end_yy = fe[8:10]                                                      # a Dec-Jan flight ends next year
    desc_yymm = (code_yymm if (yy, start_mm) == (end_yy, end_mm)
                 else f"{yy}{start_mm}-{end_yy}{end_mm}")                  # full range

    # ── Contract code / description ────────────────────────────────────────
    default_code = f"SCWA {code_yymm}"
    default_desc = f"Sacramento County Water Agency {desc_yymm}"

    raw = input(f"  Contract code [{default_code}]: ").strip()
    code = raw or default_code

    raw = input(f"  Description   [{default_desc}]: ").strip()
    description = raw or default_desc

    # ── Notes ──────────────────────────────────────────────────────────────
    print("[3/3] Contract Notes")
    print("-" * 70)
    default_notes = f"Contact: {order.contact}\nEmail: {order.email}"
    print(f"  Notes default:\n    {default_notes.replace(chr(10), chr(10) + '    ')}")
    raw = input("  Notes [Enter to keep]: ").strip()
    notes = raw or default_notes

    # ── Per-line language verification (CTV_LineLanguage catalog) ──────────
    from browser_automation.line_language import confirm_line_languages, guess_language
    line_languages = confirm_line_languages([
        {
            "label": f"{ln.language_block.splitlines()[0].strip()}  "
                     f"{ln.start_date}–{ln.end_date}  {ln.total_spots} spots",
            "guess": guess_language(ln.language_block),
        }
        for ln in order.lines
    ])

    sep = SCWA_SEPARATION

    print("=" * 70)
    print("✓ All inputs gathered — ready for automation")
    print("=" * 70 + "\n")

    return {
        'contract_code': code,
        'description':   description,
        'notes':         notes,
        'customer_id':   customer_id,
        'separation':    sep,
        'line_languages': line_languages,
        'start_date_override': fmt_mmddyyyy(start),
    }


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PROCESSING FUNCTION
# ─────────────────────────────────────────────────────────────────────────────

def process_scwa_order(
    pdf_path: str,
    shared_session=None,
    pre_gathered_inputs: Optional[dict] = None,
) -> bool:
    """
    Process an SCWA media proposal PDF and create one Etere contract.

    Returns True on success, False on failure.
    """
    try:
        order = parse_scwa_pdf(pdf_path)

        print(f"\n{'=' * 70}")
        print("SACRAMENTO COUNTY WATER AGENCY PROCESSING")
        print(f"{'=' * 70}")
        print(f"Advertiser: {order.advertiser}")
        print(f"Campaign:   {order.campaign}")
        print(f"Market:     {order.market}")
        print(f"Lines:      {len(order.lines)}")
        print(f"{'=' * 70}\n")

        if pre_gathered_inputs:
            inputs = pre_gathered_inputs
            print("[INFO] Using pre-gathered inputs\n")
        else:
            inputs = gather_scwa_inputs(pdf_path)

        if not inputs:
            print("\n✗ Input gathering cancelled")
            return False

        contract_id = _create_scwa_contract_direct(order, inputs)
        return contract_id is not None

    except Exception as exc:
        import traceback
        print(f"\n[SCWA] ✗ Error: {exc}")
        traceback.print_exc()
        return False
