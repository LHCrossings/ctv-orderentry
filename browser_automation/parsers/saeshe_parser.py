"""
Saeshe "INSERTION ORDER (TV)" PDF parser (Cache Creek Casino Resort; NET package).

Layout (two landscape pages, one grid per page, one block per WEEK):

    INSERTION ORDER (TV)
    Date: 12/3/26
    Job #: CK 1020      Media Outlet: KBTV Channel 8.1/... (Crossing TV)- Vietnamese
    Client: Cache Creek Casino Resort
    Market: Sacramento
    Program | December 12/28/26 | ... 7 day columns ... | Total Spot | Total Net
      KBTV Channel 8.1/Xfinity Channel 398 (Crossing TV)- Vietnamese      (banner)
      :15 Cash + Car + Lion Dance + Earn and Get (Creative #1)             (creative)
      :15 M-Su 11a-1p (News/Drama/...)          2 2 2 2 1 2 2   13         (paid)
      :15 M-Su ROS (every other week)             1 1 1          3         (bonus)
      Website / Static Web Banner Ads           Web Banner Ads             (not airtime)
      Vietnamese -- - week of 12/28/26                           16        (week total)
    ...
    Total Net/Spots                                               44  $ 3,825.00

Rules:
  * every cell is read by POSITION: the table's own row bands (y) and the day columns
    found from the date header cells (x). A zero cell is not printed, so a count only
    means a day through its x position;
  * the money is one NET package amount for the whole order ("Total Net/Spots ... $"),
    printed on one page and "$ -" on the other; the pages are added;
  * a row label that starts ":15/:15" is a bookend pair; every airtime row of an order
    must agree, and a minority label is reported and outvoted;
  * creative sections (Creative #1, #2 ...) are traffic, not lines: counts of the same
    kind on the same day are added;
  * the agency's printed totals are often wrong (Lee 12/9: use the cells). A row whose
    cells do not add to its printed total is a WARNING with both numbers; the cells win;
  * a week whose counts sit one row too low (on a creative or web-banner row, with the
    paid rows empty) is moved up one row when that lands every count on an airtime row,
    and is reported; anything else on a non-airtime row RAISES.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import List, Optional

import pdfplumber

AGENCY_NAME = "Saeshe"

_MARKET_BY_NAME = {
    "sacramento": "CVC",
    "central valley": "CVC",
    "san francisco": "SFO",
    "los angeles": "LAX",
    "seattle": "SEA",
    "houston": "HOU",
    "chicago": "CMP",
    "washington": "WDC",
    "new york": "NYC",
    "dallas": "DAL",
}

# language named on the Media Outlet line → (short name for descriptions, code letter)
_LANGUAGES = (
    ("chinese", "Chinese", "C"),
    ("mandarin", "Chinese", "C"),
    ("cantonese", "Chinese", "C"),
    ("vietnamese", "Viet", "V"),
    ("filipino", "Filipino", "T"),
    ("tagalog", "Filipino", "T"),
    ("korean", "Korean", "K"),
    ("hmong", "Hmong", "Hm"),
    ("punjabi", "Punjabi", "P"),
    ("hindi", "South Asian", "SA"),
    ("south asian", "South Asian", "SA"),
    ("japanese", "Japanese", "J"),
)

DAY_NAMES = ("M", "Tu", "W", "Th", "F", "Sa", "Su")
_DAY_INDEX = {d.lower(): i for i, d in enumerate(DAY_NAMES)}
_DAY = r"(?:M|Tu|W|Th|F|Sa|Su)"
_SEGMENT_RE = re.compile(
    rf"\b({_DAY})(?:-({_DAY}))?\s+(\d{{1,2}}(?::\d\d)?[ap]m?)\s*-\s*(\d{{1,2}}(?::\d\d)?[ap]m?)\b",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$")
_LENGTH_RE = re.compile(r"^\s*:(\d{2})(/:\d{2})?")
# the amount can extract with a stray space inside it ("$ 3 ,825.00")
_TOTAL_RE = re.compile(r"Total\s+Net/Spots\s+(\d+)\s+\$\s*(\d[\d, ]*\.\d\d|-)", re.IGNORECASE)
_DIGIT_Y_TOL = 0.5  # pt; a count over label text must not merge into the label's word


def is_saeshe_text(text: str) -> bool:
    t = (text or "").lower()
    return "insertion order (tv)" in t and "saeshe" in t


class SaesheParseError(ValueError):
    """The IO could not be read with certainty; nothing may be entered from it."""


@dataclass
class SaesheSegment:
    """One daypart of the paid row: the weekdays it covers and its window."""

    days: tuple[int, ...]  # weekday indexes, Monday = 0
    time: str  # as printed, e.g. "7p-12a"


@dataclass
class SaesheRow:
    kind: str  # "paid" | "bonus"
    creative: str
    counts: tuple[int, ...]  # 7 cells, Monday..Sunday
    printed_total: Optional[int]
    label: str


@dataclass
class SaesheWeek:
    monday: date
    dates: tuple[date, ...]
    rows: List[SaesheRow] = field(default_factory=list)
    printed_total: Optional[int] = None
    page: int = 1

    def day_counts(self, kind: str) -> tuple[int, ...]:
        out = [0] * 7
        for r in self.rows:
            if r.kind == kind:
                for i, c in enumerate(r.counts):
                    out[i] += c
        return tuple(out)

    def total(self, kind: Optional[str] = None) -> int:
        return sum(sum(r.counts) for r in self.rows if kind is None or r.kind == kind)


@dataclass
class SaesheOrder:
    source_path: str
    order_date: str
    job: str  # "CK 1020"
    client: str
    market_name: str
    market_code: str
    media_outlet: str
    language_name: str  # "Chinese" | "Viet" ...
    language_code: str  # "C" | "V" ...
    campaign: str
    length_sec: int
    is_bookend: bool
    segments: List[SaesheSegment]
    weeks: List[SaesheWeek]
    net_total: float
    creatives: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    agency: str = AGENCY_NAME
    rates_are_net: bool = True

    @property
    def job_number(self) -> str:
        m = re.search(r"\d+", self.job)
        return m.group(0) if m else self.job.strip()

    @property
    def estimate_number(self) -> str:
        return f"{self.job_number}-{self.language_code}"

    @property
    def customer_ref(self) -> str:
        return self.estimate_number

    @property
    def flight_start(self) -> date:
        return min(d for w in self.weeks for d, c in zip(w.dates, _all_counts(w)) if c)

    @property
    def flight_end(self) -> date:
        return max(d for w in self.weeks for d, c in zip(w.dates, _all_counts(w)) if c)

    @property
    def paid_spots(self) -> int:
        return sum(w.total("paid") for w in self.weeks)

    @property
    def bonus_spots(self) -> int:
        return sum(w.total("bonus") for w in self.weeks)

    @property
    def total_spots(self) -> int:
        return self.paid_spots + self.bonus_spots

    def segment_for(self, weekday: int) -> SaesheSegment:
        for s in self.segments:
            if weekday in s.days:
                return s
        raise SaesheParseError(f"no daypart covers {DAY_NAMES[weekday]}")


def _all_counts(w: SaesheWeek) -> tuple[int, ...]:
    return tuple(a + b for a, b in zip(w.day_counts("paid"), w.day_counts("bonus")))


# ─── helpers ──────────────────────────────────────────────────────────────────


def _parse_date(tok: str) -> Optional[date]:
    m = _DATE_RE.match(tok)
    if not m:
        return None
    y = int(m.group(3))
    y += 2000 if y < 100 else 0
    try:
        return date(y, int(m.group(1)), int(m.group(2)))
    except ValueError:
        return None


def parse_segments(label: str) -> List[SaesheSegment]:
    """'M-F 7p-12a (...) / Sa- Su 8p-12a (...)' → [(Mon..Fri, 7p-12a), (Sat, Sun, 8p-12a)]."""
    text = re.sub(rf"({_DAY})\s*-\s*({_DAY})\b", r"\1-\2", label, flags=re.IGNORECASE)
    text = re.sub(r"\bSaSu\b", "Sa-Su", text, flags=re.IGNORECASE)
    out: List[SaesheSegment] = []
    for m in _SEGMENT_RE.finditer(text):
        a = _DAY_INDEX[m.group(1).lower()]
        b = _DAY_INDEX[m.group(2).lower()] if m.group(2) else a
        if b < a:
            raise SaesheParseError(f"day range {m.group(0)!r} runs backwards")
        out.append(SaesheSegment(days=tuple(range(a, b + 1)), time=f"{m.group(3)}-{m.group(4)}"))
    seen: set[int] = set()
    for s in out:
        if seen & set(s.days):
            raise SaesheParseError(f"dayparts overlap in {label!r}")
        seen |= set(s.days)
    return out


def _language(media_outlet: str) -> tuple[str, str]:
    tail = media_outlet.split(")-")[-1].lower() if ")-" in media_outlet else media_outlet.lower()
    for key, name, code in _LANGUAGES:
        if key in tail:
            return name, code
    raise SaesheParseError(f"no language on the Media Outlet line: {media_outlet!r}")


def _header_field(text: str, label: str, stops: tuple[str, ...]) -> str:
    stop = "|".join(re.escape(s) for s in stops)
    m = re.search(rf"{re.escape(label)}\s*(.*?)\s*(?=(?:{stop})|$)", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def client_from_text(text: str) -> str:
    """The Client: value alone. The header is two columns, so the same extracted line
    continues with Saeshe's ship-to block (our mailing address); the name ends at the
    first street number."""
    client = _header_field(text, "Client:", ("\n",))
    return re.sub(r"\s+\d.*$", "", client).strip()


def queue_label(text: str) -> str:
    """Client name for the orders queue; the language tells sibling IOs apart."""
    client = client_from_text(text) or "Cache Creek Casino Resort"
    try:
        language, _ = _language(_header_field(text, "Media Outlet:", ("\n",)))
    except SaesheParseError:
        return client
    return f"{client} ({language})"


def _bracket(x: float, edges: list[float]) -> Optional[tuple[float, float]]:
    for a, b in zip(edges, edges[1:]):
        if a <= x < b:
            return (a, b)
    return None


def _classify(label: str) -> str:
    low = label.lower()
    if not low:
        return "blank"
    if "total net/spots" in low:
        return "page_total"
    if "week of" in low:
        return "week_total"
    if low.startswith("kbtv") or low.startswith("program"):
        return "banner"
    if "web banner" in low or low.startswith("website"):
        return "web"
    if re.search(r"\bros\b", low):
        return "bonus"
    if parse_segments(label):
        return "paid"
    return "creative"


# ─── page reader ──────────────────────────────────────────────────────────────


def _read_page(page, page_no: int, warnings: list[str]) -> tuple[list[SaesheWeek], list[dict]]:
    tables = page.find_tables()
    if not tables:
        raise SaesheParseError(f"page {page_no}: no grid found")
    table = max(tables, key=lambda t: len(t.rows))
    y_edges = sorted({round(v, 1) for r in table.rows for v in (r.bbox[1], r.bbox[3])})
    x_edges = sorted({round(v, 1) for c in table.cells for v in (c[0], c[2])})
    words = [
        w
        for w in page.extract_words(y_tolerance=_DIGIT_Y_TOL, x_tolerance=1.5)
        if table.bbox[1] - 1 <= (w["top"] + w["bottom"]) / 2 <= table.bbox[3] + 1
    ]

    def band_of(w) -> Optional[int]:
        yc = (w["top"] + w["bottom"]) / 2
        for i, (a, b) in enumerate(zip(y_edges, y_edges[1:])):
            if a <= yc < b:
                return i
        return None

    bands: dict[int, list[dict]] = {}
    for w in words:
        b = band_of(w)
        if b is not None:
            bands.setdefault(b, []).append(w)

    weeks: list[SaesheWeek] = []
    all_rows: list[dict] = []  # every classified band, for the label vote
    cols: list[tuple[float, float]] = []
    total_col: Optional[tuple[float, float]] = None
    label_edge = 0.0
    week: Optional[SaesheWeek] = None
    raw: list[dict] = []  # rows of the open week, before the shift check
    creative = ""

    def close_week(printed: Optional[int]) -> None:
        nonlocal week, raw, creative
        if week is None:
            return
        _repair_shift(raw, week, page_no, warnings)
        for r in raw:
            if r["kind"] in ("paid", "bonus") and (sum(r["counts"]) or r["printed"]):
                week.rows.append(
                    SaesheRow(
                        r["kind"], r["creative"], tuple(r["counts"]), r["printed"], r["label"]
                    )
                )
                if r["printed"] is not None and r["printed"] != sum(r["counts"]):
                    warnings.append(
                        f"week of {week.monday.month}/{week.monday.day}/{week.monday.year % 100:02d}, "
                        f"{r['kind']} row: the day cells add to {sum(r['counts'])}, the IO prints "
                        f"{r['printed']}; the cells are entered"
                    )
        week.printed_total = printed
        if printed is not None and printed != week.total():
            warnings.append(
                f"week of {week.monday.month}/{week.monday.day}/{week.monday.year % 100:02d}: "
                f"the rows add to {week.total()}, the IO prints {printed}"
            )
        weeks.append(week)
        week, raw, creative = None, [], ""

    for bi in sorted(bands):
        ws = sorted(bands[bi], key=lambda w: (round(w["top"]), w["x0"]))
        date_ws = [(w, _parse_date(w["text"])) for w in ws]
        date_ws = [(w, d) for w, d in date_ws if d]
        if len(date_ws) >= 7:
            if week is not None:
                raise SaesheParseError(
                    f"page {page_no}: week of {week.monday} has no 'week of' total row"
                )
            date_ws = sorted(date_ws[:7], key=lambda p: p[0]["x0"])
            cols = []
            for w, _ in date_ws:
                br = _bracket((w["x0"] + w["x1"]) / 2, x_edges)
                if br is None:
                    raise SaesheParseError(f"page {page_no}: date {w['text']} is outside the grid")
                cols.append(br)
            if len(set(cols)) != 7:
                raise SaesheParseError(
                    f"page {page_no}: the seven dates do not sit in seven columns"
                )
            dates = tuple(d for _, d in date_ws)
            if dates[0].weekday() != 0 or any(
                b - a != timedelta(days=1) for a, b in zip(dates, dates[1:])
            ):
                raise SaesheParseError(
                    f"page {page_no}: the dates {dates[0]}..{dates[-1]} are not a Monday-Sunday week"
                )
            label_edge = cols[0][0]
            nxt = _bracket(cols[-1][1] + 1, x_edges)
            if nxt is None:
                raise SaesheParseError(f"page {page_no}: no Total Spot column")
            total_col = nxt
            week = SaesheWeek(monday=dates[0], dates=dates, page=page_no)
            continue
        if not cols or total_col is None:
            continue

        label = " ".join(w["text"] for w in ws if (w["x0"] + w["x1"]) / 2 < label_edge).strip()
        kind = _classify(label)
        counts = [0] * 7
        for w in ws:
            xc = (w["x0"] + w["x1"]) / 2
            if not w["text"].isdigit():
                continue
            for ci, (a, b) in enumerate(cols):
                if a <= xc < b:
                    counts[ci] += int(w["text"])
        printed = None
        for w in ws:
            xc = (w["x0"] + w["x1"]) / 2
            if total_col[0] <= xc < total_col[1] and w["text"].isdigit():
                printed = int(w["text"])

        if kind == "page_total":
            close_week(None)
            continue
        if kind == "week_total":
            close_week(printed)
            continue
        if week is None:
            continue
        if kind == "creative":
            creative = label
        row = {
            "kind": kind,
            "label": label,
            "creative": creative,
            "counts": counts,
            "printed": printed,
        }
        raw.append(row)
        all_rows.append(row)
    if week is not None:
        raise SaesheParseError(f"page {page_no}: week of {week.monday} has no 'week of' total row")
    if not weeks:
        raise SaesheParseError(f"page {page_no}: no week blocks found")
    return weeks, all_rows


def _repair_shift(raw: list[dict], week: SaesheWeek, page_no: int, warnings: list[str]) -> None:
    """Counts on a creative / web-banner row: move the week's counts up one row when that
    puts every count on an airtime row and the airtime rows were the empty ones."""
    rows = [r for r in raw if r["kind"] in ("paid", "bonus", "creative", "web")]
    bad = [
        i
        for i, r in enumerate(rows)
        if r["kind"] in ("creative", "web") and (sum(r["counts"]) or r["printed"])
    ]
    if not bad:
        return
    where = f"page {page_no}, week of {week.monday.month}/{week.monday.day}/{week.monday.year % 100:02d}"
    carriers = [i for i, r in enumerate(rows) if sum(r["counts"]) or r["printed"]]
    ok = all(i > 0 and rows[i - 1]["kind"] in ("paid", "bonus") for i in carriers) and not any(
        rows[i - 1]["kind"] in ("paid", "bonus") and i - 1 in carriers and i not in carriers
        for i in carriers
    )
    targets = {i - 1 for i in carriers}
    if not ok or any(
        rows[i]["kind"] in ("paid", "bonus") and i not in targets and i in carriers
        for i in range(len(rows))
    ):
        names = ", ".join(repr(rows[i]["label"][:40]) for i in bad)
        raise SaesheParseError(
            f"{where}: spot counts are printed on a row that is not airtime ({names}) "
            "and moving the week up one row does not fix it"
        )
    moved = [(rows[i]["counts"], rows[i]["printed"]) for i in carriers]
    for i in carriers:
        rows[i]["counts"], rows[i]["printed"] = [0] * 7, None
    for i, (c, p) in zip(carriers, moved):
        rows[i - 1]["counts"], rows[i - 1]["printed"] = c, p
    warnings.append(
        f"{where}: every count is printed one row too low (on "
        f"{', '.join(repr(rows[i]['label'][:32]) for i in bad)}); read one row up"
    )


# ─── order ────────────────────────────────────────────────────────────────────


def parse_saeshe(path: str) -> SaesheOrder:
    warnings: list[str] = []
    weeks: list[SaesheWeek] = []
    rows: list[dict] = []
    texts: list[str] = []
    with pdfplumber.open(path) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ""
            if "INSERTION ORDER" not in text.upper():
                continue
            texts.append(text)
            w, r = _read_page(page, n, warnings)
            weeks.extend(w)
            rows.extend(r)
    if not weeks:
        raise SaesheParseError("no Saeshe insertion order grid in this file")

    weeks.sort(key=lambda w: w.monday)
    for a, b in zip(weeks, weeks[1:]):
        if a.monday == b.monday:
            raise SaesheParseError(f"the week of {a.monday} is on the order twice")

    head = texts[0]
    stops = ("Media Contact:", "Media Outlet:", "Creative", "\n")
    jobs = [j for j in (_header_field(t, "Job #:", stops) for t in texts) if j]
    job = jobs[0] if jobs else ""
    if not job:
        raise SaesheParseError("no Job # on the order")
    if len({re.sub(r"\s+", "", j) for j in jobs}) > 1:
        warnings.append(
            f"the pages carry different Job numbers ({', '.join(dict.fromkeys(jobs))}); "
            f"page 1's {job} is used"
        )
    media_outlet = _header_field(head, "Media Outlet:", ("\n",))
    language_name, language_code = _language(media_outlet)
    client = client_from_text(head)
    # the creative note can extract onto the Market line; keep the market name only
    market_field = _header_field(head, "Market:", ("Creative", "\n"))
    market_name, market_code = market_field.split(" You will")[0].strip(), ""
    for key, code in _MARKET_BY_NAME.items():
        if market_field.lower().startswith(key):
            market_name, market_code = market_field[: len(key)], code
            break

    # one net amount per page ("$ -" on the page that carries none)
    net_total = 0.0
    for t in texts:
        for m in _TOTAL_RE.finditer(t):
            if m.group(2) != "-":
                net_total += float(re.sub(r"[, ]", "", m.group(2)))
    if net_total <= 0:
        raise SaesheParseError("no net package amount on the 'Total Net/Spots' row")
    printed_pages = [int(m.group(1)) for t in texts for m in _TOTAL_RE.finditer(t)]
    by_page: dict[int, int] = {}
    printed_weeks: dict[int, int] = {}
    for w in weeks:
        by_page[w.page] = by_page.get(w.page, 0) + w.total()
        printed_weeks[w.page] = printed_weeks.get(w.page, 0) + (w.printed_total or 0)
    for (pg, cells), printed in zip(sorted(by_page.items()), printed_pages):
        if cells != printed:
            warnings.append(
                f"page {pg}: the day cells add to {cells} spots, the IO prints {printed}"
            )

    # dayparts and length come from the airtime row labels; every row must agree
    airtime = [r for r in rows if r["kind"] in ("paid", "bonus")]
    paid_labels = [r["label"] for r in rows if r["kind"] == "paid"]
    if not paid_labels:
        raise SaesheParseError("no paid daypart row on the order")
    seg_sets = {tuple((s.days, s.time) for s in parse_segments(lb)) for lb in paid_labels}
    if len(seg_sets) != 1:
        raise SaesheParseError(f"the paid rows name different dayparts: {sorted(seg_sets)}")
    segments = [SaesheSegment(days=d, time=t) for d, t in next(iter(seg_sets))]

    lengths, pair_votes = set(), []
    for r in airtime:
        m = _LENGTH_RE.match(r["label"])
        if not m:
            raise SaesheParseError(f"no spot length at the start of row {r['label'][:50]!r}")
        lengths.add(int(m.group(1)))
        pair_votes.append(bool(m.group(2)))
    if len(lengths) != 1:
        raise SaesheParseError(f"the rows name different spot lengths: {sorted(lengths)}")
    pairs, singles = sum(pair_votes), len(pair_votes) - sum(pair_votes)
    if pairs and singles:
        if pairs == singles:
            raise SaesheParseError("half the rows say ':15/:15' (bookend) and half do not")
        warnings.append(
            f"{min(pairs, singles)} of {len(pair_votes)} row labels "
            f"{'say' if pairs < singles else 'do not say'} ':15/:15' (bookend); the order is read as "
            f"{'single spots' if pairs < singles else 'bookend pairs'} like the other rows"
        )
    is_bookend = pairs > singles

    # counts must sit on days a daypart covers
    covered = {d for s in segments for d in s.days}
    for w in weeks:
        for i, c in enumerate(_all_counts(w)):
            if c and i not in covered:
                raise SaesheParseError(
                    f"week of {w.monday}: spots on {DAY_NAMES[i]}, a day no daypart covers"
                )
    if not any(w.total("paid") for w in weeks):
        raise SaesheParseError("the order has no paid spots")

    campaign = ""
    m = re.search(
        r"((?:19|20)\d\d\s+Lunar New Year|Lunar New Year)", " ".join(texts), re.IGNORECASE
    )
    if m:
        campaign = "Lunar New Year"
    creatives = list(dict.fromkeys(r["label"] for r in rows if r["kind"] == "creative"))

    return SaesheOrder(
        source_path=str(path),
        order_date=_header_field(head, "Date:", ("\n",)),
        job=job,
        client=client or "Cache Creek Casino Resort",
        market_name=market_name,
        market_code=market_code,
        media_outlet=media_outlet,
        language_name=language_name,
        language_code=language_code,
        campaign=campaign,
        length_sec=next(iter(lengths)),
        is_bookend=is_bookend,
        segments=segments,
        weeks=weeks,
        net_total=round(net_total, 2),
        creatives=creatives,
        warnings=list(dict.fromkeys(warnings)),
    )


if __name__ == "__main__":  # pragma: no cover
    import sys

    for p in sys.argv[1:]:
        o = parse_saeshe(p)
        print(f"\n{p}")
        print(
            f"  Job {o.job} ({o.customer_ref})  {o.client}  {o.market_name}→{o.market_code}  "
            f"{o.language_name}  :{o.length_sec}{' bookend' if o.is_bookend else ''}  "
            f"{o.campaign}  NET ${o.net_total:,.2f}"
        )
        print("  dayparts:", [("".join(DAY_NAMES[d] for d in s.days), s.time) for s in o.segments])
        for w in o.weeks:
            print(
                f"  p{w.page} {w.monday}  paid {w.day_counts('paid')} = {w.total('paid'):>2}   "
                f"bonus {w.day_counts('bonus')} = {w.total('bonus'):>2}   printed {w.printed_total}"
            )
        print(f"  paid {o.paid_spots} + bonus {o.bonus_spots} = {o.total_spots}")
        for x in o.warnings:
            print("  ⚠", x)
