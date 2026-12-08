"""
Crispin LLC order parser (advertiser: Bay Area AQMD).

Crispin is an AGENCY parser: the agency is fixed (Crispin LLC → ANAGRAF agency
446) and the advertiser is looked up in ANAGRAF. Bay Area AQMD exists TWICE in
Etere (183 = Allison & Partners / AGENZIA 187, 448 = Crispin / AGENZIA 446); the
correct customer is disambiguated by the agency link (see crispin_automation).

TWO source formats, one `CrispinOrder` shape — use `parse_crispin(path)`:

1. **Proposal workbook** (.xlsx/.xlsm) — `parse_crispin_xlsx`. What we quote:
   - header block (Agency / Advertiser / Contact / …) as label→value cell pairs
   - a market banner row ("San Francisco Bay Area - Xfinity Channel 3131 …")
   - a column-header row: Language | Daypart | Unit Value | Discounted Rate |
     Length | <week-date columns…> | Total Spots | Total Value | Proposed Amount
   - airtime rows, then Total Paid / Total Bonuses / Total footer rows
   Rate rule (Lee): use the **Discounted Rate** column, never Unit Value. A
   discounted rate of 0 marks a bonus line (the :15s ROS added-value spots).
   Proposal rates are NET (no commission was attached when we quoted).

2. **Official IO** (.pdf) — `parse_crispin_pdf`. A "Brand Time Schedule", the
   same agency-system layout Daviselen and Intertrend send. The August 2026 IO
   printed **GROSS** rates (net ÷ 0.85) that enter verbatim and the ANAGRAF
   agency commission nets back down. The November 2026 IO (order 216085)
   prints them Mediaocean's other way, `N120.00` = **net $120 per spot** (Lee
   11/6): the line keeps the NET rate, `rates_are_net` is True, and
   `crispin_automation` grosses up at entry with the ANAGRAF commission (the
   iwcca/gauger pattern) while the backwrite gets the net rate. The IO's own
   PTS/DOLS totals are gross at Mediaocean's per-spot cents rounding, so the
   reconciliation grosses the net rate the same way before comparing.

   Structural traps this reader exists to survive (all live in the 8/10/26 IO):
   - A long flight is split into **column regimes** of ~13 weeks each. Every
     line repeats once per regime and must be merged by line number.
   - A single page can carry **two regimes** (a regime's summary block, a
     `-----` divider, then the next regime's header mid-page), so column
     mapping is per-REGION, never per-page.
   - **Zero cells are not printed.** Spot counts must be read by x-coordinate
     against the day-number header, not by splitting text.
   - Flight dates are **per line** (the DATES column), not per order.
   - Non-airtime rows ride in the grid as ordinary lines (`TRANSLATION COST`)
     and must become CONTRATTISPESE charges, never contract lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import openpyxl

# ─── Market detection ────────────────────────────────────────────────────────
_MARKET_MAP = [
    (("san francisco", "bay area", "sfo"), "SFO"),
    (("sacramento", "central valley", "cvc"), "CVC"),
    (("seattle", "sea"), "SEA"),
    (("los angeles", "lax"), "LAX"),
    (("houston", "hou"), "HOU"),
    (("chicago", "minneapolis", "cmp"), "CMP"),
    (("washington", "wdc"), "WDC"),
    (("new york", "nyc"), "NYC"),
]

# Base languages used to normalise a line's language block for ROS mapping.
_BASE_LANGUAGES = [
    "Cantonese",
    "Mandarin",
    "Filipino",
    "Vietnamese",
    "Korean",
    "Hmong",
    "Punjabi",
    "Japanese",
    "Hindi",
    "South Asian",
    "Chinese",
]


def _respell_language(program: str) -> str:
    """Correct a language word the buyer misspelt ('Catonese' → 'Cantonese').

    Only a near miss of ONE known language name is corrected (one or two
    letters off); anything else is returned unchanged and the caller refuses.
    """
    import difflib

    names = [n for n in _BASE_LANGUAGES if " " not in n]
    out = []
    for word in program.split():
        hit = difflib.get_close_matches(word.title(), names, n=1, cutoff=0.85)
        out.append(hit[0] if hit else word)
    return " ".join(out)


# Time range at the END of a daypart string, e.g. "M-F 7p-8p" → "7p-8p".
_TIME_RE = re.compile(r"(\d{1,2}(?::\d{2})?\s*[apAP]?\s*[-–]\s*\d{1,2}(?::\d{2})?\s*[apAP])")


def split_daypart(daypart: str) -> tuple[str, str]:
    """'M-F 7p-8p' → ('M-F', '7p-8p'). Returns (days, '') if no time found."""
    dp = (daypart or "").strip()
    m = _TIME_RE.search(dp)
    if not m:
        return dp, ""
    return dp[: m.start()].strip(), m.group(1).strip()


def _num(v) -> float:
    """Coerce a money/count cell to float. '$120.00', '42.5', '-', None, '' → float."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("$", "").replace(",", "").strip()
    if s in ("", "-", "–"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _to_date(v) -> Optional[date]:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _xlsx_charges(tail: List[tuple], amount_col: Optional[int]) -> List["CrispinCharge"]:
    """The production / translation money below the airtime footer, in either shape
    Charmaine's template has used:

      A. one row — `Translation costs ( :30s & :15s)` with the amount in the
         Proposed Contract Amount column (REV1, net-quoting sheet);
      B. a block — `Translation services: …` heading, Retail Value rows, then
         `Discounted` <net> NET and <gross> GROSS rows (Winter 2026). The GROSS
         figure is the one the agency wants (Lee 9/25); `Discounted` is the
         fallback when no GROSS row exists.

    A sheet carries at most ONE such charge; the same amount found twice (the
    heading and a sentence both say "translation") collapses, two different
    amounts refuse.
    """
    found: List[tuple] = []  # (description, amount)
    for i, r in enumerate(tail):
        texts = [(ci, str(c).strip()) for ci, c in enumerate(r) if isinstance(c, str) and c.strip()]
        if not texts:
            continue
        label = texts[0][1]
        low = label.lower()
        if low.startswith("total") or not _CHARGE_RE.search(label):
            continue
        nums = {ci: float(c) for ci, c in enumerate(r) if _is_num(c)}
        if amount_col is not None and amount_col in nums:  # shape A
            found.append((label.split("(")[0].strip(" :"), nums[amount_col]))
            continue
        gross = disc = None  # shape B
        for r2 in tail[i + 1 : i + 12]:
            strs = [str(c).strip().lower() for c in r2 if isinstance(c, str) and str(c).strip()]
            nums2 = [float(c) for c in r2 if _is_num(c)]
            if not nums2:
                continue
            if "gross" in strs and gross is None:
                gross = nums2[0]
            elif strs and strs[0].startswith("discounted") and disc is None:
                disc = nums2[0]
        amt = gross if gross is not None else disc
        if amt is not None:
            found.append((label.split(":")[0].strip(" :"), amt))
    amounts = {round(a, 2) for _, a in found}
    if len(amounts) > 1:
        raise ValueError(
            "Crispin parser: more than one production/translation amount below the grid "
            f"({sorted(amounts)}) — cannot tell which is the charge; refusing."
        )
    if not found:
        return []
    desc, amt = found[0]
    return [CrispinCharge(description=desc, amount=round(amt, 2))] if amt > 0 else []


# ─── Data model ──────────────────────────────────────────────────────────────


@dataclass
class CrispinLine:
    language_block: str  # raw, e.g. "Cantonese News" or "Cantonese"
    daypart: str  # raw, e.g. "M-F 7p-8p" or "ROS"
    unit_value: float  # standard rate card (informational)
    rate: float  # the billed rate (0 ⇒ bonus)
    length_sec: int  # 30 / 15 from the Length column
    week_dates: List[date]  # Monday of each flight week
    week_spots: List[int]  # spots per week (parallel to week_dates)
    # ── PDF-IO only (the proposal has no per-line flight) ──
    line_number: str = ""  # the IO's own LINE# ("006")
    date_from: Optional[date] = None  # this line's flight start (DATES column)
    date_to: Optional[date] = None  # this line's flight end
    total_spots_stated: Optional[int] = None  # the IO's own TOT, for reconciling
    # ── proposal workbook only ──
    amount_stated: Optional[float] = None  # 'Proposed Contract Amount' cell (rate × spots)

    @property
    def is_bonus(self) -> bool:
        return round(self.rate, 4) == 0.0

    @property
    def total_spots(self) -> int:
        return sum(self.week_spots)

    # Aliases so the generic parser_bridge normalizer (web preview) picks these up.
    @property
    def weekly_spots(self) -> List[int]:
        return self.week_spots

    @property
    def length(self) -> int:
        return self.length_sec

    @property
    def base_language(self) -> str:
        """Normalised language for ROS mapping ('Cantonese News' → 'Cantonese')."""
        low = self.language_block.strip().lower()
        for lang in _BASE_LANGUAGES:
            if low.startswith(lang.lower()):
                return lang
        return self.language_block.strip()


@dataclass
class CrispinCharge:
    """A non-airtime row riding in the IO grid (translation / production cost).

    Enters Etere as a CONTRATTISPESE row attached to an airtime line, never as a
    contract line of its own — see `crispin_automation._write_production_charges`.
    """

    description: str  # as printed, e.g. "TRANSLATION COST"
    amount: float  # IMPORTO (same gross/net basis as the rates)
    line_number: str = ""  # the IO's own LINE#
    date_from: Optional[date] = None
    date_to: Optional[date] = None


@dataclass
class CrispinOrder:
    agency: str
    advertiser: str
    contact: str
    email: str
    market_code: str
    market_label: str
    order_date: Optional[date]
    lines: List[CrispinLine] = field(default_factory=list)
    rates_are_net: bool = False  # PDF IO quotes GROSS; proposal quotes net
    source_path: str = ""
    charges: List[CrispinCharge] = field(default_factory=list)
    # ── PDF-IO header fields (blank for the proposal) ──
    source_format: str = "xlsx"  # 'xlsx' | 'pdf'
    order_number: str = ""  # "212735" (leading zeros stripped)
    estimate: str = ""  # "0001"
    estimate_detail: str = ""  # "BAAQ 2026 TV SUMMERCAMPAIGN"
    revision: str = ""  # "2"
    client_code: str = ""  # "BAAQ"
    product_code: str = ""  # "BAAQ"
    product_name: str = ""  # "Bay Area Air Quality"
    station_code: str = ""  # "3131CA"
    # ── proposal workbook only ──
    title: str = ""  # the sheet banner, e.g. "Crossings TV:  BAAQMD"
    subtitle: str = ""  # variant label under it, e.g. "NEW CREATIVE"
    sheet_name: str = ""  # the tab this order was read from
    notes: List[str] = field(default_factory=list)  # what the reader corrected or assumed

    @property
    def paid_lines(self) -> List[CrispinLine]:
        return [ln for ln in self.lines if not ln.is_bonus]

    @property
    def bonus_lines(self) -> List[CrispinLine]:
        return [ln for ln in self.lines if ln.is_bonus]

    @property
    def week_dates(self) -> List[date]:
        """Union of every line's week columns, ascending.

        The proposal has one shared week grid, so this is `lines[0]`'s columns.
        The PDF IO splits a long flight across column regimes and each line
        carries only the weeks it appears under, so the union is the real grid.
        """
        seen = {d for ln in self.lines for d in ln.week_dates}
        return sorted(seen)

    @property
    def flight_start(self) -> Optional[str]:
        """Earliest line flight start — the DATES column when the IO gives one,
        else the first week column."""
        starts = [ln.date_from for ln in self.lines if ln.date_from]
        if starts:
            return min(starts).strftime("%m/%d/%Y")
        wd = self.week_dates
        return wd[0].strftime("%m/%d/%Y") if wd else None

    @property
    def flight_end(self) -> Optional[str]:
        """Latest line flight end, else the Sunday of the last week column."""
        ends = [ln.date_to for ln in self.lines if ln.date_to]
        if ends:
            return max(ends).strftime("%m/%d/%Y")
        wd = self.week_dates
        return (wd[-1] + timedelta(days=6)).strftime("%m/%d/%Y") if wd else None


# ─── Parser ──────────────────────────────────────────────────────────────────

_HEADER_LABELS = {
    "agency",
    "advertiser",
    "contact",
    "email",
    "station",
    "languages",
    "payment terms",
    "revision",
    "market",
    "date",
}


# A bare money label. Which of two such columns is the rate and which the line
# amount is decided by position against the week grid, never by the word.
_MONEY_LABELS = {"rate", "gross", "net", "gross rate", "net rate", "unit rate", "amount", "total"}


def _repair_week_years(
    week_dates: List[date], sheet_date: Optional[date]
) -> tuple[List[date], List[str]]:
    """Week columns typed with the wrong year (the EQC lesson, 9/29): January 2027
    columns typed in December 2026 as 1/4/2026, a Sunday eleven months before the
    sheet's own date. Repaired only when it is deterministic: no column is a Monday
    as typed, every column is before the sheet's date, and every column is a Monday
    one year later. Anything else is left as typed, with a note when a column is
    not a Monday."""
    if all(d.weekday() == 0 for d in week_dates):
        return week_dates, []
    ref = sheet_date or date.today()
    try:
        shifted = [d.replace(year=d.year + 1) for d in week_dates]
    except ValueError:  # Feb 29
        shifted = []
    if (
        shifted
        and all(d.weekday() != 0 and d < ref for d in week_dates)
        and all(d.weekday() == 0 for d in shifted)
    ):
        a, b = week_dates[0], shifted[0]
        return shifted, [
            f"Week dates corrected: the sheet says {a.month}/{a.day}/{a.year} "
            f"({a.strftime('%A')}, before the sheet's own date); read as "
            f"{b.month}/{b.day}/{b.year} (Monday). Fix the year in the workbook."
        ]
    bad = next(d for d in week_dates if d.weekday() != 0)
    return week_dates, [
        f"Week column {bad.month}/{bad.day}/{bad.year} is a {bad.strftime('%A')}, not a "
        "Monday. Broadcast weeks start on Monday; check the week dates."
    ]


def _is_proposal_sheet(ws) -> bool:
    for row in ws.iter_rows(values_only=True):
        cells = [str(c).strip().lower() for c in row if c is not None]
        if "language" in cells and "daypart" in cells:
            return True
    return False


def _pick_sheet(wb):
    """Return the first worksheet holding the airtime grid (Language + Daypart header)."""
    for ws in wb.worksheets:
        if _is_proposal_sheet(ws):
            return ws
    return wb.active


def proposal_sheet_names(path: str) -> List[str]:
    """Every tab that carries a Language/Daypart grid — a workbook can hold several
    proposal variants (e.g. 'new creative' and 'REUSE'), one XML each."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        return [ws.title for ws in wb.worksheets if _is_proposal_sheet(ws)]
    finally:
        wb.close()


def parse_crispin_xlsx(path: str, sheet_name: Optional[str] = None) -> CrispinOrder:
    wb = openpyxl.load_workbook(path, data_only=True)
    if sheet_name is not None:
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"Crispin parser: no sheet named '{sheet_name}'")
        ws = wb[sheet_name]
    else:
        ws = _pick_sheet(wb)
    rows = list(ws.iter_rows(values_only=True))

    # ── Header label→value pairs (label cell, value = next non-empty cell) ──
    hdr: dict[str, str] = {}
    for r in rows:
        for i, c in enumerate(r):
            if c is None:
                continue
            label = str(c).strip().lower()
            # 'Revision ( revised the start date)' → key on the leading word
            key = next((k for k in _HEADER_LABELS if label.startswith(k)), None)
            if key and key not in hdr:
                for c2 in r[i + 1 :]:
                    if c2 is not None and str(c2).strip():
                        hdr[key] = str(c2).strip() if not isinstance(c2, (datetime, date)) else c2
                        break

    agency = str(hdr.get("agency", "")).strip()
    advertiser = str(hdr.get("advertiser", "")).strip()
    contact = str(hdr.get("contact", "")).strip()
    email = str(hdr.get("email", "")).strip()
    order_date = _to_date(hdr.get("revision")) or _to_date(hdr.get("date"))
    # Sheet title: the "Crossings TV:  <client>" banner above the header block.
    # (The Station cell is a bare "Crossings TV" — the colon is the discriminator.)
    # The cell directly under it is the variant subtitle ("NEW CREATIVE" / "RE-USE
    # CREATIVE") when the workbook offers several proposals as separate tabs.
    title = subtitle = ""
    for ri, r in enumerate(rows):
        for ci, c in enumerate(r):
            if isinstance(c, str) and c.strip().lower().startswith("crossings tv:"):
                title = " ".join(c.split())
                below = rows[ri + 1][ci] if ri + 1 < len(rows) and ci < len(rows[ri + 1]) else None
                if isinstance(below, str) and below.strip():
                    subtitle = " ".join(below.split())
                break
        if title:
            break

    # ── Market banner + column-header row ──
    market_label = ""
    market_locked = False
    header_ri = None
    col: dict[str, int] = {}
    week_cols: List[int] = []
    week_dates: List[date] = []
    money_cols: List[int] = []

    for ri, r in enumerate(rows):
        cells_l = [str(c).strip().lower() if c is not None else "" for c in r]
        if header_ri is None and "language" in cells_l and "daypart" in cells_l:
            header_ri = ri
            for ci, cl in enumerate(cells_l):
                if cl == "language":
                    col["lang"] = ci
                elif cl == "daypart":
                    col["daypart"] = ci
                elif cl.startswith("unit value"):
                    col["unit"] = ci
                elif cl.startswith("discounted"):
                    col["disc"] = ci
                elif cl in _MONEY_LABELS:
                    money_cols.append(ci)
                elif cl == "length":
                    col["length"] = ci
                elif cl.startswith("total spots"):
                    col["total_spots"] = ci
                elif "proposed contract" in cl:  # 'GROSS Proposed Contract Amount' too
                    col["amount"] = ci
            # week columns = header cells that are real dates
            for ci, cval in enumerate(r):
                d = _to_date(cval)
                if d is not None:
                    week_cols.append(ci)
                    week_dates.append(d)
            # A sheet without the template's 'Discounted Rate' / 'Proposed Contract
            # Amount' labels (Charmaine's H&L avails, 12/7: 'GROSS' twice) names the
            # two money columns by POSITION: the one left of the week grid is the
            # rate, the one right of it is the line amount. The rate x spots ==
            # amount reconciliation below then proves the reading.
            if week_cols:
                if "disc" not in col:
                    left = [ci for ci in money_cols if ci < week_cols[0]]
                    if len(left) == 1:
                        col["disc"] = left[0]
                if "amount" not in col:
                    right = [ci for ci in money_cols if ci > week_cols[-1]]
                    if len(right) == 1:
                        col["amount"] = right[0]
            break
        # Market banner (before the grid): a row naming a market. The real
        # banner ("San Francisco Bay Area - Xfinity Channel 3131 / KQTA 15.3")
        # carries a channel marker — prefer and lock onto it, since the
        # Advertiser header row can also contain a city name.
        if not market_locked:
            joined = " ".join(cells_l)
            is_banner = any(k in joined for k in ("xfinity", "kqta", "channel"))
            for keys, code in _MARKET_MAP:
                if any(k in joined for k in keys):
                    market_label = " ".join(str(c).strip() for c in r if c is not None)
                    market_locked = is_banner
                    break

    if header_ri is None:
        raise ValueError("Crispin parser: could not find the 'Language/Daypart' column header row")
    if not week_cols:
        raise ValueError("Crispin parser: no weekly date columns found in the header row")
    if "disc" not in col:
        raise ValueError(
            "the grid has no rate column: label ONE column left of the week dates "
            "'Discounted Rate', 'Rate', 'Gross' or 'Net'"
        )
    for req, label in (("lang", "Language"), ("daypart", "Daypart"), ("length", "Length")):
        if req not in col:
            raise ValueError(f"the grid's header row has no '{label}' column")
    week_dates, notes = _repair_week_years(week_dates, order_date)

    # A 'Market' header cell names the market when no channel banner does.
    stated_market = str(hdr.get("market", "")).strip()
    if stated_market and not market_locked:
        if any(k in stated_market.lower() for keys, _c in _MARKET_MAP for k in keys):
            market_label = stated_market

    market_code = "SFO"
    for keys, code in _MARKET_MAP:
        if any(k in market_label.lower() for k in keys):
            market_code = code
            break

    # ── Airtime rows ──
    # The airtime block is followed by a Total Paid / Total Bonuses / Total
    # footer and then unrelated sections (translation costs, impressions table,
    # T&Cs). Capture the two footer totals for reconciliation, then stop; and
    # only accept a row as a line when its daypart is real (a time range or ROS)
    # so stray text/impression rows can never masquerade as airtime.
    lines: List[CrispinLine] = []
    footer_paid = footer_bonus = None
    in_totals = False
    tail_start = len(rows)
    for ri, r in enumerate(rows[header_ri + 1 :], start=header_ri + 1):
        joined_l = " ".join(str(c).strip().lower() for c in r if c is not None)
        if "total paid" in joined_l:
            if "total_spots" in col and col["total_spots"] < len(r):
                footer_paid = int(_num(r[col["total_spots"]]))
            in_totals = True
            continue
        if "total bonus" in joined_l:
            if "total_spots" in col and col["total_spots"] < len(r):
                footer_bonus = int(_num(r[col["total_spots"]]))
            in_totals = True
            continue
        if in_totals:
            tail_start = ri
            break  # past the airtime block — footers captured, stop

        lang_raw = r[col["lang"]] if col["lang"] < len(r) else None
        if lang_raw is None or not str(lang_raw).strip():
            continue

        daypart = (
            str(r[col["daypart"]]).strip() if col["daypart"] < len(r) and r[col["daypart"]] else ""
        )
        # Airtime guard: a real line has a time range (paid) or "ROS" (bonus).
        if not (daypart.upper() == "ROS" or _TIME_RE.search(daypart)):
            continue
        unit_value = _num(r[col["unit"]]) if "unit" in col and col["unit"] < len(r) else 0.0
        rate = _num(r[col["disc"]]) if col["disc"] < len(r) else 0.0
        length_cell = str(r[col["length"]]) if col["length"] < len(r) else ""
        m = re.search(r"(\d+)", length_cell)
        length_sec = int(m.group(1)) if m else 30

        spots = [int(_num(r[ci])) if ci < len(r) else 0 for ci in week_cols]
        amount_stated = None
        if "amount" in col and col["amount"] < len(r) and r[col["amount"]] not in (None, ""):
            amount_stated = _num(r[col["amount"]])

        lines.append(
            CrispinLine(
                language_block=str(lang_raw).strip(),
                daypart=daypart,
                unit_value=unit_value,
                rate=rate,
                length_sec=length_sec,
                week_dates=list(week_dates),
                week_spots=spots,
                amount_stated=amount_stated,
            )
        )

    if not lines:
        raise ValueError("Crispin parser: no airtime lines found")

    order = CrispinOrder(
        agency=agency,
        advertiser=advertiser,
        contact=contact,
        email=email,
        market_code=market_code,
        market_label=market_label,
        order_date=order_date,
        lines=lines,
        source_path=path,
        title=title,
        subtitle=subtitle,
        sheet_name=ws.title,
        notes=notes,
    )

    # ── Reconcile each line's money against the sheet's own arithmetic ──
    # 'Proposed Contract Amount' = Discounted Rate × Total Spots. A mismatch
    # means the wrong column was read as the rate (DART lesson) — refuse.
    for ln in lines:
        if ln.amount_stated is None:
            continue
        expect = round(ln.rate * ln.total_spots, 2)
        if abs(expect - round(ln.amount_stated, 2)) > 0.005:
            raise ValueError(
                f"Crispin parser: line '{ln.language_block}' rate {ln.rate:.2f} × {ln.total_spots} "
                f"spots = {expect:.2f} but the sheet's Proposed Contract Amount is "
                f"{ln.amount_stated:.2f} — refusing."
            )

    # ── Production / translation charge below the grid, and the contract total ──
    order.charges = _xlsx_charges(rows[tail_start:], col.get("amount"))
    paid_total = round(sum(ln.rate * ln.total_spots for ln in lines), 2)
    charge_total = round(sum(c.amount for c in order.charges), 2)
    for r in rows[tail_start:]:
        first = next(
            (str(c).strip().lower() for c in r if isinstance(c, str) and str(c).strip()), ""
        )
        if (
            first.startswith("total amount of contract")
            and "amount" in col
            and col["amount"] < len(r)
            and _is_num(r[col["amount"]])
        ):
            stated = round(float(r[col["amount"]]), 2)
            if (
                abs(stated - paid_total) > 0.011
                and abs(stated - (paid_total + charge_total)) > 0.011
            ):
                raise ValueError(
                    f"Crispin parser: 'Total Amount of Contract' {stated:.2f} is neither the paid "
                    f"airtime {paid_total:.2f} nor airtime + charge {paid_total + charge_total:.2f} "
                    f"— refusing."
                )
            break

    # ── Reconcile against the footer (Brentan/SCWA totals lesson) ──
    paid_sum = sum(ln.total_spots for ln in order.paid_lines)
    bonus_sum = sum(ln.total_spots for ln in order.bonus_lines)
    if footer_paid is not None and paid_sum != footer_paid:
        raise ValueError(
            f"Crispin parser: paid spot total {paid_sum} != footer 'Total Paid' {footer_paid} "
            f"— a line was likely dropped; refusing to enter."
        )
    if footer_bonus is not None and bonus_sum != footer_bonus:
        raise ValueError(
            f"Crispin parser: bonus spot total {bonus_sum} != footer 'Total Bonuses' {footer_bonus}."
        )

    return order


# ─── Brand Time Schedule PDF (the official IO) ───────────────────────────────
#
# Read by coordinate, mapped by HEADER LABEL. Zero cells are not printed, so the
# only way to know which week a "3" belongs to is its x-position against the
# day-number header — and the day-number header changes partway down page 3.

_ROW_TOL = 2.0  # cluster words into rows on RAW top floats. Intra-row jitter
# is ~0.5pt (28.6/28.8 twin title rows); row pitch is ~8.9pt.
# Never round() first — that manufactures phantom rows.
_COL_TOL = 8.0  # week-cell centre vs column centre. Column pitch is ~19.3pt,
# so this sits well inside half-pitch and cannot cross columns.
_BAND_PAD = 3.0  # a value sits at, or a hair right of, its header label's x0.
_GRID_X_MIN = 290.0  # left edge of the week grid — text left of this is never a cell

_MONTHS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}

# Column labels of the schedule grid, in print order. Mapping by label (never by
# index) is the DART rule: the agency adding a column must be a no-op, and a
# RENAMED column must fail loudly instead of falling back to a positional guess.
_PDF_LABELS = ["LINE#", "DAY(S)", "TIME", "DATES", "PROGRAM", "LEN", "DP"]

_DAYS_NORMAL = {
    "M-SU": "M-Su",
    "M-SA": "M-Sa",
    "M-F": "M-F",
    "SA-SU": "Sa-Su",
    "SA": "Sa",
    "SU": "Su",
    "M-TH": "M-Th",
    "SU-SA": "Su-Sa",
}

# A grid row naming no language is NOT airtime. It is only accepted as a charge
# when it also names a recognisable non-airtime cost; anything else raises,
# because silently entering it either way would be wrong.
_CHARGE_RE = re.compile(
    r"\b(TRANSA?L?A?TION|PRODUCTION|DUBBING|DUB|VOICE\s*-?\s*OVER|VOICEOVER|TALENT"
    r"|POST|EDIT|CAPTION|SUBTITL\w*|FEE|COST|CHARGE|SERVICES?)\b",
    re.IGNORECASE,
)

# Mediaocean prints a net-quoted IO's money as 'N120.00' and its PTS/DOLS totals
# as the per-spot GROSS at the agency's standard commission, rounded to cents
# (120 → 141.18, 2500 → 2941.18 on order 216085). This is the DOCUMENT's own
# arithmetic, used only to reconcile the sheet against itself; the commission
# that enters Etere comes from ANAGRAF in crispin_automation.
_MEDIAOCEAN_GROSS_PCT = Decimal("15")


def _io_gross(net: Decimal) -> Decimal:
    """Net per-spot → the gross Mediaocean prints in its totals (cents, half-up)."""
    from decimal import ROUND_HALF_UP

    return (net / (Decimal(1) - _MEDIAOCEAN_GROSS_PCT / Decimal(100))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _pdf_money(text: str) -> Tuple[Optional[Decimal], bool]:
    """'141.18' → (141.18, False); 'N120.00' → (120.00, True) — Mediaocean's net marker."""
    raw = (text or "").strip()
    is_net = bool(re.fullmatch(r"N[\d,]+\.\d+", raw, re.IGNORECASE))
    return _pdf_num(raw[1:] if is_net else raw), is_net


def _pdf_num(text: str) -> Optional[Decimal]:
    """'2447.06' / '12' / '23,529.94' → Decimal. Non-numeric → None."""
    s = (text or "").replace(",", "").replace("$", "").strip()
    if not s:
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def _cluster_rows(words: List[dict]) -> List[Tuple[float, List[dict]]]:
    """Group words into visual rows on RAW `top`, ascending. See _ROW_TOL."""
    rows: List[Tuple[float, List[dict]]] = []
    for w in sorted(words, key=lambda w: w["top"]):
        if rows and w["top"] - rows[-1][0] <= _ROW_TOL:
            rows[-1][1].append(w)
        else:
            rows.append((w["top"], [w]))
    return [(top, sorted(ws, key=lambda w: w["x0"])) for top, ws in rows]


def _band_text(words: List[dict], lo: float, hi: float) -> str:
    """Join the words whose x0 falls in [lo, hi)."""
    return " ".join(w["text"] for w in words if lo <= w["x0"] < hi).strip()


def _centre(w: dict) -> float:
    return (w["x0"] + w["x1"]) / 2.0


def _parse_pdf_time(raw: str) -> Optional[str]:
    """'0600A' → '6:00a', '0100P' → '1:00p', '1200A' → '12:00a'."""
    m = re.fullmatch(r"(\d{1,2})(\d{2})\s*([AP])", (raw or "").strip(), re.IGNORECASE)
    if not m:
        return None
    return f"{int(m.group(1))}:{m.group(2)}{m.group(3).lower()}"


def _compact_range(t_from: str, t_to: str) -> str:
    """'6:00a'+'12:00a' → '6a-12a'; '11:00a'+'1:00p' → '11a-1p'; '7:00p'+'8:00p' → '7-8p'.

    Matches how Lee writes line descriptions in Etere ("Cantonese 7-8p"), and
    still parses back through EtereClient.parse_time_range.
    """

    def part(t: str) -> Tuple[str, str]:
        m = re.fullmatch(r"(\d{1,2}):(\d{2})([ap])", t)
        if not m:
            return t, ""
        hh, mm, mer = m.group(1), m.group(2), m.group(3)
        return (hh if mm == "00" else f"{hh}:{mm}"), mer

    a, mer_a = part(t_from)
    b, mer_b = part(t_to)
    if not mer_a or not mer_b:
        return f"{t_from}-{t_to}"
    return f"{a}-{b}{mer_b}" if mer_a == mer_b else f"{a}{mer_a}-{b}{mer_b}"


def _parse_pdf_date(raw: str, anchor_year: int, anchor_month: int) -> Optional[date]:
    """'AUG10' → date(2026, 8, 10), rolling the year when the month wraps back
    past the estimate period's start month."""
    m = re.fullmatch(r"([A-Z]{3})(\d{1,2})", (raw or "").strip().upper())
    if not m or m.group(1) not in _MONTHS:
        return None
    month = _MONTHS[m.group(1)]
    year = anchor_year if month >= anchor_month else anchor_year + 1
    try:
        return date(year, month, int(m.group(2)))
    except ValueError:
        return None


def _pdf_days(raw: str) -> str:
    return _DAYS_NORMAL.get((raw or "").strip().upper(), (raw or "").strip())


def parse_crispin_pdf(path: str) -> CrispinOrder:
    """Parse a Crispin 'Brand Time Schedule' insertion order PDF."""
    import pdfplumber

    from browser_automation.line_language import guess_language

    with pdfplumber.open(path) as pdf:
        pages = [(_cluster_rows(pg.extract_words()), pg.extract_text() or "") for pg in pdf.pages]

    all_text = "\n".join(t for _, t in pages)

    # ── Header fields ────────────────────────────────────────────────────────
    station_code = ""
    m = re.search(r"Brand Time Schedule\s*-\s*(\S+)", all_text)
    if m:
        station_code = m.group(1).strip()

    m = re.search(r"PERIOD FROM\s+([A-Z]{3})(\d{1,2})/(\d{2})", all_text)
    if not m:
        raise ValueError("Crispin PDF: no 'PERIOD FROM' line — not a Brand Time Schedule?")
    anchor_month = _MONTHS.get(m.group(1).upper(), 1)
    anchor_year = 2000 + int(m.group(3))

    advertiser, client_code = "", ""
    m = re.search(r"CLIENT\s+([A-Z0-9]+)\s+(.+?)\s*(?:Market\b|$)", all_text, re.MULTILINE)
    if m:
        client_code = m.group(1).strip()
        advertiser = m.group(2).strip()

    product_code, product_name = "", ""
    m = re.search(r"^PRODUCT\s+([A-Z0-9]+)\s+(.+?)\s*$", all_text, re.MULTILINE)
    if m:
        product_code = m.group(1).strip()
        product_name = m.group(2).strip()

    market_label = ""
    m = re.search(
        r"\bMarket\s+([A-Z]{2,4})\s+([A-Z]{2})\s+(.+?)(?:\s+RTG\b|$)", all_text, re.MULTILINE
    )
    if m:
        market_label = m.group(3).strip()
    market_code = ""
    for keys, code in _MARKET_MAP:
        if any(k in market_label.lower() for k in keys):
            market_code = code
            break
    if not market_code:
        raise ValueError(
            f"Crispin PDF: unrecognised market {market_label!r} — add it to _MARKET_MAP "
            f"rather than defaulting, so the spots cannot land on the wrong station."
        )

    order_number = ""
    m = re.search(r"Order#?\s*(\d+)", all_text)
    if m:
        order_number = m.group(1).lstrip("0") or "0"

    estimate, estimate_detail = "", ""
    m = re.search(r"ESTIMATE\s+(\d+)\s*(.*)", all_text)
    if m:
        estimate = m.group(1).strip()
        estimate_detail = m.group(2).strip()

    revision = ""
    m = re.search(r"REVISION:\s*(\S+)", all_text)
    if m:
        revision = m.group(1).strip()

    # "CRISPIN AGENCY" — a single all-caps token, never a greedy run: the page
    # title ("Brand Time Schedule - 3131CA") shares this text line in extraction.
    agency = "Crispin LLC"
    m = re.search(r"\b([A-Z][A-Z&.\-]{2,})\s+AGENCY\b", all_text)
    if m:
        agency = f"{m.group(1).title()} LLC"

    # ── Walk every page: column regimes, grid rows, summary rows ─────────────
    bands: Dict[str, Tuple[float, float]] = {}
    tot_x0: Optional[float] = None
    regimes: List[dict] = []  # {'page','top','weeks': [(centre, date)]}
    grid: Dict[str, dict] = {}  # LINE# → row record
    grid_order: List[str] = []
    summaries: List[dict] = []  # per-regime PTS/WEEK reconciliation rows
    grand: Optional[dict] = None
    net_flags: List[Tuple[str, bool]] = []  # (LINE#, printed with the 'N' net marker?)

    for pi, (rows, _) in enumerate(pages):
        pending_months: Optional[List[dict]] = None

        for ri, (top, words) in enumerate(rows):
            texts = [w["text"] for w in words]

            # -- the grid's column-header row: learn the field bands once --
            if "LINE#" in texts and "DAY(S)" in texts:
                if not bands:
                    xs = {}
                    for w in words:
                        if w["text"] in _PDF_LABELS or w["text"] == "TOT":
                            xs.setdefault(w["text"], w["x0"])
                    missing = [lb for lb in _PDF_LABELS + ["TOT"] if lb not in xs]
                    if missing:
                        raise ValueError(
                            f"Crispin PDF: schedule header is missing column(s) {missing} — "
                            f"the layout changed; refusing to guess by position."
                        )
                    tot_x0 = xs["TOT"]
                    edges = [(lb, xs[lb]) for lb in _PDF_LABELS]
                    for i, (lb, x) in enumerate(edges):
                        nxt = edges[i + 1][1] if i + 1 < len(edges) else _GRID_X_MIN
                        bands[lb] = (x - _BAND_PAD, nxt - _BAND_PAD)

            # -- month row of a column regime --
            # A regime can be as short as the four February weeks of order 216085,
            # so two month tokens are enough; the day row must match them 1:1.
            months = [w for w in words if w["x0"] >= _GRID_X_MIN and w["text"].upper() in _MONTHS]
            if len(months) >= 2:
                pending_months = months
                # The month row may also BE the row above the main header; the day
                # numbers arrive on the next row either way.
                continue

            # -- day-number row: pairs with the pending month row --
            days_hdr = [
                w
                for w in words
                if w["x0"] >= _GRID_X_MIN
                and re.fullmatch(r"\d{1,2}", w["text"])
                and (tot_x0 is None or w["x0"] < tot_x0 - _COL_TOL)
            ]
            if pending_months and len(days_hdr) >= 2:
                if len(days_hdr) != len(pending_months):
                    raise ValueError(
                        f"Crispin PDF p{pi + 1}: {len(pending_months)} month headers but "
                        f"{len(days_hdr)} day numbers — cannot align the week grid."
                    )
                weeks: List[Tuple[float, date]] = []
                prev_month = None
                year = anchor_year
                for mo_w, dy_w in zip(
                    sorted(pending_months, key=lambda w: w["x0"]),
                    sorted(days_hdr, key=lambda w: w["x0"]),
                ):
                    month = _MONTHS[mo_w["text"].upper()]
                    if prev_month is None:
                        year = anchor_year if month >= anchor_month else anchor_year + 1
                    elif month < prev_month:
                        year += 1
                    prev_month = month
                    weeks.append((_centre(dy_w), date(year, month, int(dy_w["text"]))))
                for a, b in zip(weeks, weeks[1:]):
                    if (b[1] - a[1]).days != 7:
                        raise ValueError(
                            f"Crispin PDF p{pi + 1}: week columns {a[1]} → {b[1]} are "
                            f"{(b[1] - a[1]).days} days apart, expected 7 — the month/day "
                            f"header did not align."
                        )
                regimes.append({"page": pi, "top": top, "weeks": weeks})
                pending_months = None
                continue

            if not bands:
                continue

            def cell_map(ws: List[dict], regime: dict) -> Dict[date, int]:
                """Week cells of one row, matched to columns by centre distance."""
                out: Dict[date, int] = {d: 0 for _, d in regime["weeks"]}
                for w in ws:
                    if w["x0"] < _GRID_X_MIN:
                        continue
                    if tot_x0 is not None and w["x0"] >= tot_x0 - _COL_TOL:
                        continue
                    val = _pdf_num(w["text"])
                    if val is None or val != val.to_integral_value():
                        continue
                    cx, best = _centre(w), None
                    for col_x, d in regime["weeks"]:
                        dist = abs(cx - col_x)
                        if dist <= _COL_TOL and (best is None or dist < best[0]):
                            best = (dist, d)
                    if best:
                        out[best[1]] = int(val)
                return out

            def tail(ws: List[dict]) -> Tuple[Optional[int], Optional[Decimal], bool]:
                """(TOT, money, net?) — the two right-hand columns. Money is the value
                carrying a decimal point, so a shifted right margin can't swap them;
                an 'N' in front of it is Mediaocean's net marker."""
                spots = money = None
                is_net = False
                for w in ws:
                    if tot_x0 is None or w["x0"] < tot_x0 - _COL_TOL:
                        continue
                    val, net = _pdf_money(w["text"])
                    if val is None:
                        continue
                    if "." in w["text"]:
                        if money is None:
                            money, is_net = val, net
                    elif spots is None:
                        spots = int(val)
                return spots, money, is_net

            def regime_for(page: int, y: float) -> dict:
                for reg in reversed(regimes):
                    if reg["page"] < page or (reg["page"] == page and reg["top"] < y):
                        return reg
                raise ValueError(
                    f"Crispin PDF p{page + 1}: a grid row at y={y:.0f} has no week-column "
                    f"header above it."
                )

            # -- station summary rows (reconciliation targets) --
            prog = _band_text(words, *bands["PROGRAM"])
            if station_code and prog.split()[:1] == [station_code]:
                rest = prog.split()[1:]
                spots, money, _ = tail(words)
                if rest[:1] == ["TOT"]:
                    grand = {"spots": spots, "money": money}
                else:
                    reg = regime_for(pi, top)
                    summaries.append(
                        {
                            "label": rest[0] if rest else "",
                            "weeks": [d for _, d in reg["weeks"]],
                            "cells": cell_map(words, reg),
                            "spots": spots,
                            "money": money,
                        }
                    )
                continue

            # -- a schedule line --
            line_no = _band_text(words, *bands["LINE#"])
            if not re.fullmatch(r"\d{3}", line_no):
                continue

            reg = regime_for(pi, top)
            spots, money, is_net = tail(words)
            net_flags.append((line_no, is_net))
            if spots is None or money is None:
                raise ValueError(
                    f"Crispin PDF p{pi + 1} line {line_no}: could not read the TOT/COST "
                    f"columns (got spots={spots}, cost={money})."
                )

            # The continuation row underneath carries the end time and end date.
            end_time = end_date = ""
            if ri + 1 < len(rows):
                nxt = rows[ri + 1][1]
                if not _band_text(nxt, *bands["LINE#"]):
                    end_time = _band_text(nxt, *bands["TIME"])
                    end_date = _band_text(nxt, *bands["DATES"])

            t_from = _parse_pdf_time(_band_text(words, *bands["TIME"]))
            t_to = _parse_pdf_time(end_time)
            d_from = _parse_pdf_date(_band_text(words, *bands["DATES"]), anchor_year, anchor_month)
            d_to = _parse_pdf_date(end_date, anchor_year, anchor_month)
            if d_from and d_to and d_to < d_from:  # flight crosses New Year
                d_to = date(d_to.year + 1, d_to.month, d_to.day)

            len_m = re.search(r"(\d+)", _band_text(words, *bands["LEN"]))
            rec = {
                "line_number": line_no,
                "days": _pdf_days(_band_text(words, *bands["DAY(S)"])),
                "time_from": t_from,
                "time_to": t_to,
                "date_from": d_from,
                "date_to": d_to,
                "program": prog,
                "length_sec": int(len_m.group(1)) if len_m else 30,
                "dp": _band_text(words, *bands["DP"]),
                "rate": money,
                "stated_total": spots,
                "cells": cell_map(words, reg),
            }

            if line_no in grid:  # merge the other regime
                prev = grid[line_no]
                for key in (
                    "days",
                    "time_from",
                    "time_to",
                    "date_from",
                    "date_to",
                    "program",
                    "length_sec",
                    "rate",
                ):
                    if prev[key] != rec[key]:
                        raise ValueError(
                            f"Crispin PDF line {line_no}: {key} differs between column "
                            f"regimes ({prev[key]!r} vs {rec[key]!r}) — these are not the "
                            f"same line."
                        )
                for d, v in rec["cells"].items():
                    if d in prev["cells"] and prev["cells"][d] and prev["cells"][d] != v:
                        raise ValueError(
                            f"Crispin PDF line {line_no}: week {d} read twice with "
                            f"different values ({prev['cells'][d]} vs {v})."
                        )
                    prev["cells"][d] = max(prev["cells"].get(d, 0), v)
                prev["stated_total"] += spots
            else:
                grid[line_no] = rec
                grid_order.append(line_no)

    if not bands:
        raise ValueError("Crispin PDF: no 'LINE# DAY(S) …' schedule header found")
    if not grid:
        raise ValueError("Crispin PDF: no schedule lines found")

    # ── Net or gross: every money cell must say the same thing ───────────────
    net_lines = sorted({no for no, f in net_flags if f})
    gross_lines = sorted({no for no, f in net_flags if not f})
    if net_lines and gross_lines:
        raise ValueError(
            f"Crispin PDF: lines {net_lines} print NET money ('N…') and lines "
            f"{gross_lines} print gross — one IO cannot mix them; refusing to enter."
        )
    rates_are_net = bool(net_lines)

    def money_rate(rec: dict) -> Decimal:
        """The per-spot figure the IO's own totals are built from."""
        return _io_gross(rec["rate"]) if rates_are_net else rec["rate"]

    # ── Reconcile against the IO's own arithmetic BEFORE trusting anything ───
    for no in grid_order:
        rec = grid[no]
        got = sum(rec["cells"].values())
        if got != rec["stated_total"]:
            raise ValueError(
                f"Crispin PDF line {no} ({rec['program']}): week columns sum to {got} "
                f"but the line's own TOT says {rec['stated_total']} — a cell was misread; "
                f"refusing to enter."
            )

    for s in summaries:
        for d in s["weeks"]:
            want = s["cells"].get(d, 0)
            got = sum(rec["cells"].get(d, 0) for rec in grid.values())
            if got != want:
                raise ValueError(
                    f"Crispin PDF summary {s['label']}: week {d} sums to {got} across the "
                    f"lines but the PTS/WEEK row says {want}."
                )
        got_spots = sum(sum(rec["cells"].get(d, 0) for d in s["weeks"]) for rec in grid.values())
        if s["spots"] is not None and got_spots != s["spots"]:
            raise ValueError(
                f"Crispin PDF summary {s['label']}: {got_spots} spots across the lines "
                f"but the summary says {s['spots']}."
            )
        got_money = sum(
            money_rate(rec) * sum(rec["cells"].get(d, 0) for d in s["weeks"])
            for rec in grid.values()
        )
        if s["money"] is not None and abs(got_money - s["money"]) > Decimal("0.01"):
            raise ValueError(
                f"Crispin PDF summary {s['label']}: lines total ${got_money} but the "
                f"summary says ${s['money']}"
                + (
                    f" (net rates grossed at {_MEDIAOCEAN_GROSS_PCT}% per spot for the check)."
                    if rates_are_net
                    else "."
                )
            )

    if grand:
        got_spots = sum(rec["stated_total"] for rec in grid.values())
        if grand["spots"] is not None and got_spots != grand["spots"]:
            raise ValueError(
                f"Crispin PDF: {got_spots} spots parsed but '{station_code} TOT' says "
                f"{grand['spots']} — a line was dropped; refusing to enter."
            )
        got_money = sum(money_rate(rec) * rec["stated_total"] for rec in grid.values())
        if grand["money"] is not None and abs(got_money - grand["money"]) > Decimal("0.01"):
            raise ValueError(
                f"Crispin PDF: parsed total ${got_money} but '{station_code} TOT' says "
                f"${grand['money']} — refusing to enter."
            )

    # ── Split airtime from non-airtime charges ──────────────────────────────
    lines: List[CrispinLine] = []
    charges: List[CrispinCharge] = []
    for no in grid_order:
        rec = grid[no]
        if guess_language(rec["program"]) is None and not _CHARGE_RE.search(rec["program"]):
            fixed = _respell_language(rec["program"])
            if fixed != rec["program"]:
                print(
                    f"[PARSER] ⚠ Crispin PDF line {no}: program {rec['program']!r} "
                    f"read as {fixed!r} (misspelt language on the IO)"
                )
                rec["program"] = fixed
        if guess_language(rec["program"]) is None:
            if not _CHARGE_RE.search(rec["program"]):
                raise ValueError(
                    f"Crispin PDF line {no}: program {rec['program']!r} names no language "
                    f"and no recognisable production cost — cannot tell whether it is "
                    f"airtime or a charge. Add it to _CHARGE_RE or fix the IO."
                )
            charges.append(
                CrispinCharge(
                    description=rec["program"],
                    amount=float(rec["rate"] * rec["stated_total"]),
                    line_number=no,
                    date_from=rec["date_from"],
                    date_to=rec["date_to"],
                )
            )
            continue

        # Keep only the week columns this line's own flight actually covers. A
        # line appears under one regime but is zero-padded across the other's 13
        # columns too, so without this every line reports the full 26-week grid.
        # A dropped column holding spots is a contradiction, not padding.
        weeks = sorted(rec["cells"])
        if rec["date_from"] and rec["date_to"]:
            keep = [
                d
                for d in weeks
                if d <= rec["date_to"] and d + timedelta(days=6) >= rec["date_from"]
            ]
            stray = {d: rec["cells"][d] for d in weeks if d not in keep and rec["cells"][d]}
            if stray:
                raise ValueError(
                    f"Crispin PDF line {no}: {sum(stray.values())} spot(s) in week(s) "
                    f"{sorted(stray)} fall outside the line's stated flight "
                    f"{rec['date_from']}–{rec['date_to']}."
                )
            weeks = keep

        is_bonus = rec["rate"] == 0
        if is_bonus:
            daypart = "ROS"
        elif rec["time_from"] and rec["time_to"]:
            daypart = f"{rec['days']} {_compact_range(rec['time_from'], rec['time_to'])}"
        else:
            raise ValueError(
                f"Crispin PDF line {no}: paid line has no readable time range "
                f"({rec['time_from']!r}–{rec['time_to']!r})."
            )

        lines.append(
            CrispinLine(
                language_block=rec["program"],
                daypart=daypart,
                unit_value=0.0,
                rate=float(rec["rate"]),
                length_sec=rec["length_sec"],
                week_dates=weeks,
                week_spots=[rec["cells"][d] for d in weeks],
                line_number=no,
                date_from=rec["date_from"],
                date_to=rec["date_to"],
                total_spots_stated=rec["stated_total"],
            )
        )

    if not lines:
        # A production-ONLY order takes the zero-spot carrier-line pattern
        # (N_PASSAGGI=1, IMPORTO=0, HIDEFROMSCHEDULER=1, description
        # 'PRODUCTION ONLY - no airtime' + the charge) rather than the Production
        # box, which needs a paid airtime line to hang off. That path is not
        # built — say so instead of half-entering the order.
        total = sum(c.amount for c in charges)
        raise ValueError(
            f"Crispin PDF: no airtime lines — this is a production-only order "
            f"(${total:,.2f} in {len(charges)} charge(s)). Those enter as a zero-spot "
            f"carrier line, which this parser does not build yet; enter it by hand."
        )

    return CrispinOrder(
        agency=agency,
        advertiser=advertiser,
        contact="",
        email="",
        market_code=market_code,
        market_label=market_label,
        order_date=None,
        lines=lines,
        # A gross-printed IO enters verbatim and the ANAGRAF commission nets it
        # down; an 'N…' IO keeps NET rates here and the automation grosses up at
        # entry (the backwrite reads this flag and grosses at full precision).
        rates_are_net=rates_are_net,
        source_path=path,
        charges=charges,
        source_format="pdf",
        order_number=order_number,
        estimate=estimate,
        estimate_detail=estimate_detail,
        revision=revision,
        client_code=client_code,
        product_code=product_code,
        product_name=product_name,
        station_code=station_code,
    )


def parse_crispin(path: str) -> CrispinOrder:
    """Parse a Crispin order — the official Brand Time Schedule IO (.pdf) or the
    proposal workbook (.xlsx/.xlsm). One order shape either way."""
    return (
        parse_crispin_pdf(path) if str(path).lower().endswith(".pdf") else parse_crispin_xlsx(path)
    )


def customer_order_ref(order: CrispinOrder) -> str:
    """Customer Order Ref for an official IO: 'Est 0002, Order 216085' (the
    Daviselen shape, Lee 12/8). Blank for a proposal, which carries no order."""
    if not order.order_number:
        return ""
    est = f"Est {order.estimate}, " if order.estimate else ""
    return f"{est}Order {order.order_number}"


def header_notes(order: CrispinOrder) -> str:
    """Contract Notes for an official IO: the IO's own CLIENT / PRODUCT /
    ESTIMATE block (Lee 12/8). A field the IO does not print is left out."""
    rows = [
        ("CLIENT", order.client_code, order.advertiser),
        ("PRODUCT", order.product_code, order.product_name),
        ("ESTIMATE", order.estimate, order.estimate_detail),
    ]
    if order.source_format != "pdf":
        return ""
    out = [
        " ".join(x for x in (label, code, name) if x) for label, code, name in rows if code or name
    ]
    if order.revision:
        out.append(f"REVISION {order.revision}")
    return "\n".join(out)
