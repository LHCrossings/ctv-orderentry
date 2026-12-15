"""
Sacramento Area Sewer District (SacSewer) media plan, placed by 3Fold Communications.

The "Crossings TV MEDIA PLAN" PDF that 3Fold sends (the template of the LRCCD and
SacRT plans), read from the PDF's own table cells:

    Advertiser: Sacramento Area Sewer District (SacSewe…   Billing Cycle: Calendar
    Campaign Name: 26 -27 Awareness                        Market: CVC

    January 2027                                            <- one table per FLIGHT
    Spot Name | Market | Language Block | Day Part/Program | Length | Start Date |
    End Date | Spot Type | Total Spot # | Spot Cost (NET) | Line Total Cost (NET)
    SacSewer | CVC | Mandarin Weekday PM | M-F (8p-11:30p) | 30 seconds | 1/4/2027 | ...
    SacSewer | CVC | Mandarin ROS (excluding Children's ) | M-F (8p-11:30p): Sa-Sun (8p-12a) | ... BNS
    Subtotal 58 ... $ 1,700.00

    April - May 2027                                        <- the next flight
    ...
    CAMPAIGN SUMMARY: Total Airtime Investment (NET) | Total Spot # | Paid | Bonus

Rules:
  * The route is keyed on the client (detection), the reader on the template: the
    reader takes any Spot Name, so the next 3Fold client is a routing line.
  * Each flight table is one Etere contract (Lee 2026-12-15).
  * Rates are NET. 3Fold is the agency on the contract (ANAGRAF 489 -> 203 at 15%),
    so entry grosses each rate up; the backwrite gets the NET rate + rates_are_net.
  * Columns are mapped by header label, never by position.
  * A row's count is the TOTAL for its own Start/End dates (no weekly columns), so
    each row enters as one Rotation line.
  * A BONUS row may print two dayparts for one count ("M-F (4p-7p); Sa-Su (4p-6p)").
    The line takes the union (days joined, earliest start to latest end) and the
    description keeps both windows; the block-language step at entry removes the
    blocks that are not the line's language. A PAID row with two dayparts refuses:
    the plan does not say how the money splits.
  * The plan is its own oracle: per row ``rate x spots == Line Total``, each flight
    against its Subtotal row (spots and cost), and all flights against the CAMPAIGN
    SUMMARY (cost, spots, paid, bonus). A mismatch REFUSES.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Optional

try:  # tests swap the module-level name for the real library
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None

CLIENT_NAME = "Sacramento Area Sewer District"
AGENCY_NAME = "3Fold Communications"
_MARKETS = ("CVC", "SFO", "LAX", "SEA", "HOU", "CMP", "WDC", "NYC", "MMT", "DAL")

# Language Block names as printed -> the name the line description carries.
_LANGUAGES = {
    "mandarin": "Mandarin",
    "cantonese": "Cantonese",
    "chinese": "Chinese",
    "filipino": "Filipino",
    "tagalog": "Filipino",
    "hmong": "Hmong",
    "korean": "Korean",
    "punjabi": "Punjabi",
    "pubjabi": "Punjabi",  # recurring typo on 3Fold plans
    "vietnamese": "Vietnamese",
    "south asian": "South Asian",
    "japanese": "Japanese",
}
_LANG_RE = re.compile("|".join(_LANGUAGES), re.IGNORECASE)

# Header label -> field. Matched on the label text with whitespace collapsed.
_COLUMNS = {
    "spot_name": ("spot name",),
    "market": ("market",),
    "language": ("language block",),
    "daypart": ("day part",),
    "length": ("length",),
    "start": ("start date",),
    "end": ("end date",),
    "type": ("spot type",),
    "spots": ("total spot",),
    "rate": ("spot cost",),
    "total": ("line total",),
}

_DAY_INDEX = {
    "m": 0, "mon": 0,
    "t": 1, "tu": 1, "tue": 1, "tues": 1,
    "w": 2, "wed": 2,
    "th": 3, "thu": 3, "thur": 3, "thurs": 3, "r": 3,
    "f": 4, "fri": 4,
    "sa": 5, "sat": 5,
    "su": 6, "sun": 6,
}  # fmt: skip
_DAY_NAMES = ("M", "Tu", "W", "Th", "F", "Sa", "Su")

# "<days> (<time>)", e.g. "M - F (4p-7p)", "Sa-Sun (8p-12a)", "Sa-Su (6-8p)".
_DAYPART_RE = re.compile(r"([A-Za-z]{1,5}(?:\s*-\s*[A-Za-z]{1,5})?)\s*\(([^)]*)\)")


class SacSewerParseError(ValueError):
    pass


def is_sacsewer_text(text: str) -> bool:
    t = " ".join((text or "").split()).lower()
    if "sacramento area sewer district" in t:
        return True
    return "sacsewer" in t and "media plan" in t


# ─── Data classes ────────────────────────────────────────────────────────────


@dataclass
class SacSewerLine:
    language: str  # Mandarin / Filipino / Hmong / Vietnamese ...
    block: str  # Language Block as printed (one line)
    daypart_raw: str  # Day Part cell as printed (one line)
    windows: List[tuple]  # [(days, time)], e.g. [("M-F", "4p-7p"), ("Sa-Su", "4p-6p")]
    days: str  # union of the windows' days, e.g. "M-Su"
    duration: int  # seconds
    total_spots: int  # flight total (no weekly columns)
    net_rate: float  # per spot, NET as printed (0.0 for bonus)
    net_total: float
    is_bonus: bool
    start: date
    end: date
    market: str

    @property
    def time(self) -> str:
        """Time for the Etere line: one window, or "a; b" which
        EtereClient.parse_time_range reads as earliest start to latest end."""
        return "; ".join(t for _, t in self.windows)

    @property
    def description(self) -> str:
        label = "; ".join(f"{d} {t}" for d, t in self.windows)
        text = f"{self.language} {label}"
        return (f"BNS {text}" if self.is_bonus else text)[:60]


@dataclass
class SacSewerFlight:
    """One flight table: becomes one Etere contract."""

    label: str  # "January 2027" / "April - May 2027"
    lines: List[SacSewerLine] = field(default_factory=list)
    subtotal_spots: int = 0
    subtotal_net: float = 0.0

    @property
    def start(self) -> date:
        return min(ln.start for ln in self.lines)

    @property
    def end(self) -> date:
        return max(ln.end for ln in self.lines)

    @property
    def paid_lines(self) -> List[SacSewerLine]:
        return [ln for ln in self.lines if not ln.is_bonus]

    @property
    def bonus_lines(self) -> List[SacSewerLine]:
        return [ln for ln in self.lines if ln.is_bonus]

    @property
    def paid_spots(self) -> int:
        return sum(ln.total_spots for ln in self.paid_lines)

    @property
    def bonus_spots(self) -> int:
        return sum(ln.total_spots for ln in self.bonus_lines)

    @property
    def total_spots(self) -> int:
        return self.paid_spots + self.bonus_spots

    @property
    def net_total(self) -> float:
        return round(sum(ln.net_total for ln in self.lines), 2)


@dataclass
class SacSewerPlan:
    """The whole PDF: header + one SacSewerFlight per table."""

    flights: List[SacSewerFlight] = field(default_factory=list)
    advertiser: str = CLIENT_NAME
    campaign: str = ""
    billing_cycle: str = ""  # "Calendar" / "Broadcast" as the plan states it
    market: str = ""
    revision_date: str = ""
    buyer: str = ""
    client: str = CLIENT_NAME
    agency: str = AGENCY_NAME
    rates_are_net: bool = True

    @property
    def lines(self) -> List[SacSewerLine]:
        return [ln for f in self.flights for ln in f.lines]

    @property
    def markets(self) -> List[str]:
        return [self.market] if self.market else []

    @property
    def total_spots(self) -> int:
        return sum(f.total_spots for f in self.flights)

    @property
    def net_total(self) -> float:
        return round(sum(f.net_total for f in self.flights), 2)

    def flight(self, label: str) -> Optional[SacSewerFlight]:
        for f in self.flights:
            if f.label == label:
                return f
        return None


# ─── Cell helpers ────────────────────────────────────────────────────────────


def _flat(v) -> str:
    """A table cell on one line; a word broken at a hyphen ("Sa-\\nSun") is rejoined."""
    s = str(v or "").replace("-\n", "-").replace("(\n", "(")
    return re.sub(r"\s+", " ", s).strip()


def _money(v, what: str) -> float:
    """ "$ 45.00" -> 45.0, "$ -" -> 0.0; anything else REFUSES (never a silent 0)."""
    s = _flat(v).replace("$", "").replace(",", "").strip()
    if s == "-":
        return 0.0
    try:
        return float(s)
    except ValueError:
        raise SacSewerParseError(f"{what}: cannot read the amount {_flat(v)!r}") from None


def _date(v, what: str) -> date:
    s = _flat(v)
    for fmt in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise SacSewerParseError(f"{what}: cannot read the date {s!r}")


def _day_set(text: str, what: str) -> set:
    """ "M - F" -> {0..4}; "Sa-Sun" -> {5, 6}; "M-Su" -> {0..6}."""
    parts = [p.strip().lower() for p in text.split("-")]
    try:
        idx = [_DAY_INDEX[p] for p in parts]
    except KeyError:
        raise SacSewerParseError(f"{what}: cannot read the days {text!r}") from None
    if len(idx) == 1:
        return {idx[0]}
    if len(idx) != 2 or idx[1] < idx[0]:
        raise SacSewerParseError(f"{what}: cannot read the days {text!r}")
    return set(range(idx[0], idx[1] + 1))


def _day_label(days: set) -> str:
    """{0..4} -> "M-F"; a set with a gap -> "M,W,F"."""
    order = sorted(days)
    if len(order) == 1:
        return _DAY_NAMES[order[0]]
    if order == list(range(order[0], order[-1] + 1)):
        return f"{_DAY_NAMES[order[0]]}-{_DAY_NAMES[order[-1]]}"
    return ",".join(_DAY_NAMES[i] for i in order)


def parse_dayparts(raw: str, language: str, what: str) -> tuple[list, str]:
    """Day Part cell -> ([(days, time)], union days).

    Every character of the cell must belong to a "<days> (<time>)" pair or a
    separator; a cell with no window is read only when it is "ROS" (the language's
    house ROS window).
    """
    cell = _flat(raw)
    found = list(_DAYPART_RE.finditer(cell))
    if not found:
        if re.fullmatch(r"(?i)ROS(\s+ROS)?", cell):
            from browser_automation.ros_definitions import ROS_SCHEDULES

            sched = ROS_SCHEDULES.get(language)
            if not sched:
                raise SacSewerParseError(f"{what}: no house ROS window for {language}")
            return [(sched["days"], sched["time"])], sched["days"]
        raise SacSewerParseError(f"{what}: no day and time window in {cell!r}")
    rest = _DAYPART_RE.sub("", cell)
    if rest.strip(" ;:,/&"):
        raise SacSewerParseError(f"{what}: cannot read all of the daypart {cell!r}")
    windows, union = [], set()
    for m in found:
        days = _day_set(m.group(1), what)
        time_raw = re.sub(r"\s+", "", m.group(2))
        if not re.fullmatch(r"\d{1,2}(:\d{2})?[apn]?m?-\d{1,2}(:\d{2})?[apn]m?", time_raw, re.I):
            raise SacSewerParseError(f"{what}: cannot read the time {m.group(2)!r}")
        windows.append((_day_label(days), time_raw))
        union |= days
    return windows, _day_label(union)


def _header_field(text: str, label: str, stops: tuple) -> str:
    """Value after ``label:`` up to the next known label on the line, or end of line."""
    stop = "|".join(re.escape(s) for s in stops)
    tail = rf"(?=\s*(?:{stop})|\s*$)" if stops else r"\s*$"
    m = re.search(rf"{re.escape(label)}\s*:\s*(.*?){tail}", text, re.IGNORECASE | re.MULTILINE)
    return m.group(1).strip() if m else ""


def _column_map(header: list) -> dict:
    cols = {}
    for i, cell in enumerate(header):
        label = _flat(cell).lower()
        for name, keys in _COLUMNS.items():
            if name not in cols and any(k in label for k in keys):
                cols[name] = i
                break
    missing = [n for n in _COLUMNS if n not in cols]
    if missing:
        raise SacSewerParseError(
            f"media plan table: column(s) not found by label: {', '.join(missing)}"
        )
    return cols


def _is_grid_header(row: list) -> bool:
    text = " ".join(_flat(c).lower() for c in row)
    return "language block" in text and "day part" in text and "spot type" in text


# ─── Reader ──────────────────────────────────────────────────────────────────


def _read_flight(table: list, header_i: int, market: str) -> SacSewerFlight:
    cols = _column_map(table[header_i])
    label = ""
    for row in reversed(table[:header_i]):
        label = _flat(next((c for c in row if _flat(c)), ""))
        if label:
            break
    flight = SacSewerFlight(label=re.sub(r"\s*-\s*", " - ", label))
    seen_subtotal = False

    for row in table[header_i + 1 :]:
        joined = " ".join(_flat(c) for c in row if _flat(c))
        if not joined:
            continue
        m = re.match(r"(?i)Subtotal\s+(\d+)\s+\$\s*([\d,]+\.\d{2})\s*$", joined)
        if m:
            flight.subtotal_spots = int(m.group(1))
            flight.subtotal_net = float(m.group(2).replace(",", ""))
            seen_subtotal = True
            break

        def cell(name, _row=row):
            i = cols[name]
            return _row[i] if i < len(_row) else None

        what = f"{flight.label or 'flight'} row {len(flight.lines) + 1}"
        block = _flat(cell("language"))
        lang_m = _LANG_RE.search(block)
        if not lang_m:
            raise SacSewerParseError(f"{what}: no language in {block!r} ({joined!r})")
        language = _LANGUAGES[lang_m.group(0).lower()]
        what = f"{what} ({block})"

        row_market = _flat(cell("market")).upper()
        if row_market != market:
            raise SacSewerParseError(f"{what}: market {row_market!r}, the plan says {market}")

        kind = _flat(cell("type")).upper()
        if kind not in ("COM", "BNS"):
            raise SacSewerParseError(f"{what}: spot type {kind!r} is not COM or BNS")
        is_bonus = kind == "BNS"

        m = re.fullmatch(r"(\d+)\s*sec(?:ond)?s?", _flat(cell("length")), re.IGNORECASE)
        if not m:
            raise SacSewerParseError(f"{what}: cannot read the length {_flat(cell('length'))!r}")
        spots_raw = _flat(cell("spots"))
        if not spots_raw.isdigit():
            raise SacSewerParseError(f"{what}: cannot read the spot count {spots_raw!r}")
        spots = int(spots_raw)
        rate = _money(cell("rate"), what)
        total = _money(cell("total"), what)
        if is_bonus and (rate or total):
            raise SacSewerParseError(f"{what}: a BNS row carries money (${rate:.2f})")
        if not is_bonus and rate <= 0:
            raise SacSewerParseError(f"{what}: a COM row has no rate")
        if abs(rate * spots - total) > 0.005:
            raise SacSewerParseError(
                f"{what}: {spots} x ${rate:.2f} = ${rate * spots:,.2f}, the row says ${total:,.2f}"
            )

        windows, days = parse_dayparts(cell("daypart"), language, what)
        if len(windows) > 1 and not is_bonus:
            raise SacSewerParseError(
                f"{what}: a paid row with two dayparts carries one count for both; "
                "ask the buyer to split it"
            )
        start, end = _date(cell("start"), what), _date(cell("end"), what)
        if end < start:
            raise SacSewerParseError(f"{what}: ends {end} before it starts {start}")

        flight.lines.append(
            SacSewerLine(
                language=language,
                block=block,
                daypart_raw=_flat(cell("daypart")),
                windows=windows,
                days=days,
                duration=int(m.group(1)),
                total_spots=spots,
                net_rate=rate,
                net_total=total,
                is_bonus=is_bonus,
                start=start,
                end=end,
                market=market,
            )
        )

    name = flight.label or "flight"
    if not flight.lines:
        raise SacSewerParseError(f"{name}: no airtime rows under the table header")
    if not seen_subtotal:
        raise SacSewerParseError(f"{name}: no Subtotal row to check the rows against")
    if flight.total_spots != flight.subtotal_spots:
        raise SacSewerParseError(
            f"{name}: rows add to {flight.total_spots} spots, Subtotal says {flight.subtotal_spots}"
        )
    if abs(flight.net_total - flight.subtotal_net) > 0.005:
        raise SacSewerParseError(
            f"{name}: rows add to ${flight.net_total:,.2f}, Subtotal says ${flight.subtotal_net:,.2f}"
        )
    if not flight.label:
        flight.label = f"{flight.start:%B %Y}"
    return flight


def _check_campaign_summary(plan: SacSewerPlan, tables: list) -> None:
    for table in tables:
        for i, row in enumerate(table[:-1]):
            if "total airtime investment" not in " ".join(_flat(c).lower() for c in row):
                continue
            vals = [_flat(c) for c in table[i + 1]]
            what = "CAMPAIGN SUMMARY"
            if len(vals) < 4 or not all(v.replace(",", "").isdigit() for v in vals[1:4]):
                raise SacSewerParseError(f"{what}: cannot read the totals row {vals!r}")
            net = _money(vals[0], what)
            spots, paid, bonus = (int(v.replace(",", "")) for v in vals[1:4])
            got = (
                plan.net_total,
                plan.total_spots,
                sum(f.paid_spots for f in plan.flights),
                sum(f.bonus_spots for f in plan.flights),
            )
            if abs(got[0] - net) > 0.005 or got[1:] != (spots, paid, bonus):
                raise SacSewerParseError(
                    f"{what} says ${net:,.2f} / {spots} spots ({paid} paid, {bonus} bonus); "
                    f"the flights add to ${got[0]:,.2f} / {got[1]} ({got[2]} paid, {got[3]} bonus)"
                )
            return
    raise SacSewerParseError("no CAMPAIGN SUMMARY to check the flights against")


def build_plan(text: str, tables: list) -> SacSewerPlan:
    """Page text + ``extract_tables()`` cells of every page -> SacSewerPlan."""
    plan = SacSewerPlan()
    adv = _header_field(text, "Advertiser", ("Billing Cycle",))
    adv = re.sub(r"\s*\([^)]*$", "", adv).strip()  # "… District (SacSewe" (cell cut off)
    if adv:
        plan.advertiser = adv
    plan.billing_cycle = _header_field(text, "Billing Cycle", ()).split(" ")[0].capitalize()
    plan.campaign = re.sub(r"\s*-\s*", "-", _header_field(text, "Campaign Name", ("Market",)))
    plan.market = _header_field(text, "Market", ()).split(" ")[0].upper()
    plan.revision_date = _header_field(text, "Reivison Date", ("Media Buying",)) or _header_field(
        text, "Revision Date", ("Media Buying",)
    )
    plan.buyer = _header_field(text, "Media Buyer", ("Buyer Email",))
    if plan.market not in _MARKETS:
        raise SacSewerParseError(f"Market: {plan.market!r} is not a market code")
    if plan.billing_cycle not in ("Calendar", "Broadcast"):
        raise SacSewerParseError(
            f"Billing Cycle: {plan.billing_cycle!r} is not Calendar or Broadcast"
        )

    for table in tables:
        for i, row in enumerate(table):
            if _is_grid_header(row):
                plan.flights.append(_read_flight(table, i, plan.market))
                break
    if not plan.flights:
        raise SacSewerParseError(
            "no flight table found (header 'Language Block | Day Part/Program | ... | Spot Type')"
        )
    labels = [f.label for f in plan.flights]
    if len(set(labels)) != len(labels):
        raise SacSewerParseError(f"two flights carry the same label: {labels}")
    _check_campaign_summary(plan, tables)
    return plan


def parse_sacsewer(path: str) -> SacSewerPlan:
    """Parse a 3Fold media plan for the Sacramento Area Sewer District (every page)."""
    if pdfplumber is None:  # pragma: no cover
        raise RuntimeError("pdfplumber is required: uv add pdfplumber")
    texts, tables = [], []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            texts.append(page.extract_text() or "")
            tables.extend(page.extract_tables() or [])
    return build_plan("\n".join(texts), tables)


if __name__ == "__main__":  # pragma: no cover
    import sys

    p = parse_sacsewer(sys.argv[1])
    print(f"{p.advertiser} | {p.campaign} | {p.market} | {p.billing_cycle}")
    for f in p.flights:
        print(f"\n{f.label}: {f.start} to {f.end}  {f.total_spots} spots  ${f.net_total:,.2f} net")
        for ln in f.lines:
            print(
                f"  {ln.description:<45} {ln.days:<5} {ln.time:<18} :{ln.duration} "
                f"{ln.total_spots:>3}  ${ln.net_rate:.2f}"
            )
