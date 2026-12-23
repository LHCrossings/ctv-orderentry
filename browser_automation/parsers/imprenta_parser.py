"""
imprenta_parser.py — Imprenta / PG&E Order Parser (XLSX and PDF)

Supported formats:
  - XLSX (original spreadsheet format)
  - PDF  (printed/exported version of the same order)

XLSX format (single-sheet):
    Row 2:  Campaign title
    Row 3:  "IMPRENTA: <client>"
    Row 4:  Flight date range
    Row 5:  Column headers — B=Net Amount, C=Length, D–G=week dates (datetime), H=Total Spots
    Row 6+: One market-label row, then program data rows
            Col A: program name with embedded days + time
            Col B: net rate
            Col C: duration (':15', ':30')
            Cols D–G: spots per week (aligns with dates in row 5)
    Notes section (no spot data) follows the summary rows.
    A18 area: "Media type: 15-second bookends" if order is bookend

When multiple time ranges appear in col A (e.g. "7p-8p, 11:30p-12a"),
they are joined with "; " so EtereClient merges them to earliest-start/
latest-end via its semicolon rule.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import openpyxl

try:  # package import (app, tests) or script import (parsers/ on sys.path)
    from .week_years import guess_year, roll_years
except ImportError:  # pragma: no cover
    from week_years import guess_year, roll_years

# ── Market name → Etere code ─────────────────────────────────────────────────
_MARKET_MAP: dict[str, str] = {
    "central valley": "CVC",
    "sacramento": "CVC",
    "cvc": "CVC",
    "san francisco": "SFO",
    "sfo": "SFO",
    "sf": "SFO",
    "new york": "NYC",
    "nyc": "NYC",
    "los angeles": "LAX",
    "lax": "LAX",
    "seattle": "SEA",
    "houston": "HOU",
    "chicago": "CMP",
    "washington": "WDC",
}


def _market_code(raw: str) -> str:
    key = raw.strip().lower()
    for k, v in _MARKET_MAP.items():
        if k in key:
            return v
    return raw.strip().upper()


# ── Duration ──────────────────────────────────────────────────────────────────
def _parse_duration(s: str) -> int:
    """':15' → 15, ':30' → 30."""
    m = re.search(r':(\d+)', str(s))
    return int(m.group(1)) if m else 30


# ── Days extraction ───────────────────────────────────────────────────────────
_DAY_PATTERNS: list[tuple[str, str]] = [
    (r'\bM-?Su(?:n(?:day)?)?\b',   'M-Su'),
    (r'\bM-?Sat(?:urday)?\b',       'M-Sa'),
    (r'\bM-?F(?:ri(?:day)?)?\b',    'M-F'),
    (r'\bSat(?:urday)?-?Su(?:n)?\b','Sa-Su'),
    (r'\bSa-?Su\b',                 'Sa-Su'),
    (r'\bM(?:on(?:day)?)?\b',       'M'),
    (r'\bF(?:ri(?:day)?)?\b',       'F'),
    (r'\bSat(?:urday)?\b',          'Sa'),
    (r'\bSu(?:n(?:day)?)?\b',       'Su'),
]


def _extract_days(program: str) -> str:
    for pattern, result in _DAY_PATTERNS:
        if re.search(pattern, program, re.IGNORECASE):
            return result
    return "M-Su"


# ── Time extraction ───────────────────────────────────────────────────────────
# Matches "7p-8p", "11:30p-12a", "8:00AM-9:00PM", etc.
_TIME_RE = re.compile(
    r'\d{1,2}(?::\d{2})?\s*[aApP]\.?[mM]?\.?\s*[-–]\s*\d{1,2}(?::\d{2})?\s*[aApP]\.?[mM]?\.?'
)


def _extract_time(program: str) -> str:
    """Return all time ranges found, joined with '; ' for EtereClient."""
    matches = _TIME_RE.findall(program)
    return '; '.join(m.strip() for m in matches)


# ── Program name cleanup ──────────────────────────────────────────────────────
def _clean_program(raw: str) -> str:
    """Strip embedded days and times from the program name cell."""
    s = raw
    s = _TIME_RE.sub('', s)
    for pattern, _ in _DAY_PATTERNS:
        s = re.sub(pattern, '', s, flags=re.IGNORECASE)
    # Remove leading/trailing punctuation and whitespace (preserve balanced parens)
    s = re.sub(r'[\s\-–,;/]+$', '', s.strip())
    s = re.sub(r'^[\s\-–,;/]+', '', s.strip())
    s = re.sub(r'\s{2,}', ' ', s)
    return s.strip()


# ── PDF-specific helpers ──────────────────────────────────────────────────────

def _parse_pdf_date(s: str) -> Optional[date]:
    """Parse '3/16/26', '3/16/2026', or '11-May' → date, or None."""
    s = s.strip()
    for fmt in ('%m/%d/%y', '%m/%d/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    # Handle "DD-Mon" format (no year: the occurrence nearest today, a Monday first)
    import calendar as _cal
    m = re.match(r'^(\d{1,2})-([A-Za-z]{3,9})$', s)
    if m:
        try:
            mon = list(_cal.month_abbr).index(m.group(2).capitalize()[:3])
            if mon > 0:
                return date(guess_year(mon, int(m.group(1))), mon, int(m.group(1)))
        except (ValueError, IndexError):
            pass
    return None


def _parse_rate(raw) -> float:
    """Parse a PDF rate string like '$ 2 5.00' or '$ -' → float.

    PDF rendering sometimes inserts spaces inside numbers; stripping all
    whitespace and '$' before parsing handles that artifact.
    """
    s = re.sub(r'[\$\s]', '', str(raw or ''))
    if not s or s == '-':
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _market_code_if_exact(s: str) -> str:
    """Return market code when the entire string is a known market name, else ''."""
    return _MARKET_MAP.get(s.strip().lower(), '')


# ── Data classes ──────────────────────────────────────────────────────────────
@dataclass
class ImprentaLine:
    program: str
    days: str
    time: str                        # semicolon-joined if multiple ranges
    duration: int                    # seconds
    rate_net: float
    rate_gross: float
    spots_by_week: list[int]
    week_date_ranges: list[tuple[date, date]]
    market: str                      # Etere market code
    is_bonus: bool
    is_bookend: bool                 # True for all paid lines if order is bookend


@dataclass
class ImprentaParseResult:
    lines: list[ImprentaLine]
    flight_start: date
    flight_end: date
    campaign: str
    client: str
    market: str                      # primary Etere market code
    week_start_dates: list[date]
    is_bookend: bool
    gross_up_factor: float


# ── Format B detection + parser ──────────────────────────────────────────────

def _is_format_b_sheet(ws) -> bool:
    """True if worksheet uses Format B layout (Agency: IMPRENTA header)."""
    for row in ws.iter_rows(max_row=15):
        for i, cell in enumerate(row):
            v = str(cell.value or "").strip()
            if re.match(r'(?i)^Agency\s*:?$', v):
                if i + 1 < len(row) and str(row[i + 1].value or "").strip().upper() == "IMPRENTA":
                    return True
    return False


def _parse_imprenta_xlsx_format_b(
    ws,
    gross_up_factor: float,
) -> ImprentaParseResult:
    """Parse an Imprenta XLSX Format B order (per-row market + daypart columns)."""
    is_bookend = False
    campaign = str(ws.cell(row=3, column=4).value or "").strip()
    client = ""
    flight_start: Optional[date] = None
    flight_end: Optional[date] = None
    duration = 30

    for row in ws.iter_rows(max_row=20):
        for cell in row:
            v = str(cell.value or "").strip()
            vl = v.lower()
            if "bookend" in vl:
                is_bookend = True
            dur_m = re.search(r':(\d+)\s*sec', vl)
            if dur_m:
                duration = int(dur_m.group(1))
            if not flight_start and ("flight" in vl or "estimate" in vl):
                dates = re.findall(r'\d{1,2}/\d{1,2}/\d{4}', v)
                if len(dates) >= 2:
                    try:
                        flight_start = datetime.strptime(dates[0], "%m/%d/%Y").date()
                        flight_end   = datetime.strptime(dates[1], "%m/%d/%Y").date()
                    except ValueError:
                        pass

    header_row_idx: Optional[int] = None
    week_start_dates: list[date] = []
    week_cols: list[int] = []

    for row in ws.iter_rows():
        date_cells = [
            (cell.column, cell.value.date())
            for cell in row
            if isinstance(cell.value, datetime)
        ]
        if len(date_cells) >= 2:
            date_cells.sort(key=lambda x: x[0])
            dates_only = [d for _, d in date_cells]
            if all((dates_only[i + 1] - dates_only[i]).days == 7 for i in range(len(dates_only) - 1)):
                header_row_idx = row[0].row
                week_start_dates = dates_only
                week_cols = [c for c, _ in date_cells]
                break

    if not week_start_dates:
        raise ValueError("Could not find weekly date header row in Format B XLSX")

    week_date_ranges: list[tuple[date, date]] = [
        (s, s + timedelta(days=(6 - s.weekday()) % 7))
        for s in week_start_dates
    ]
    if flight_start is None:
        flight_start = week_date_ranges[0][0]
    if flight_end is None:
        flight_end = week_date_ranges[-1][1]

    lines: list[ImprentaLine] = []

    for row in ws.iter_rows(min_row=header_row_idx + 1):
        col_c = str(row[2].value or "").strip()  # Language Block / program
        if not col_c:
            continue
        if col_c.lower().startswith("total") or col_c.lower().startswith("approved"):
            break

        col_d = str(row[3].value or "").strip()   # Market
        market = _market_code(col_d) if col_d else ""

        col_e = str(row[4].value or "").strip()   # Day Part
        days    = _extract_days(col_e) if col_e else "M-Su"
        time_str = _extract_time(col_e) if col_e else ""

        try:
            rate_net = float(row[5].value or 0)   # NET rate (col F)
        except (TypeError, ValueError):
            continue

        spot_vals: list[int] = []
        for wc in week_cols:
            try:
                spot_vals.append(int(row[wc - 1].value or 0))
            except (TypeError, ValueError):
                spot_vals.append(0)

        if not any(s > 0 for s in spot_vals):
            continue

        is_bonus = rate_net == 0 or "bonus" in col_c.lower()
        rate_gross = 0.0 if is_bonus else round(rate_net * gross_up_factor, 2)

        lines.append(ImprentaLine(
            program=col_c,
            days=days,
            time=time_str,
            duration=duration,
            rate_net=rate_net,
            rate_gross=rate_gross,
            spots_by_week=list(spot_vals),
            week_date_ranges=list(week_date_ranges),
            market=market,
            is_bonus=is_bonus,
            is_bookend=is_bookend and not is_bonus,
        ))

    return ImprentaParseResult(
        lines=lines,
        flight_start=flight_start,
        flight_end=flight_end,
        campaign=campaign,
        client=client,
        market=lines[0].market if lines else "",
        week_start_dates=week_start_dates,
        is_bookend=is_bookend,
        gross_up_factor=gross_up_factor,
    )


# ── XLSX parser ───────────────────────────────────────────────────────────────
def _parse_imprenta_xlsx(
    file_path: Path,
    gross_up_factor: float,
) -> ImprentaParseResult:
    """Parse an Imprenta XLSX broadcast order."""
    wb = openpyxl.load_workbook(str(file_path), data_only=True)
    for sheet_name in wb.sheetnames:
        if _is_format_b_sheet(wb[sheet_name]):
            return _parse_imprenta_xlsx_format_b(wb[sheet_name], gross_up_factor)
    ws = wb.active

    # ── Scan header area for metadata ────────────────────────────────────────
    is_bookend = False
    campaign = ""
    client = ""
    flight_start: Optional[date] = None
    flight_end: Optional[date] = None

    for row in ws.iter_rows():
        for cell in row:
            v = str(cell.value or "").strip()
            if not v:
                continue
            vl = v.lower()
            if "bookend" in vl:
                is_bookend = True
            if "campaign" in vl and not campaign:
                campaign = re.sub(r'(?i)^campaign\s*:', '', v).strip()
            if "client" in vl and not client:
                client = re.sub(r'(?i)^client\s*:', '', v).strip()
            if "flight" in vl and not flight_start:
                dates = re.findall(r'\d{1,2}/\d{1,2}/\d{4}', v)
                if len(dates) >= 2:
                    try:
                        flight_start = datetime.strptime(dates[0], "%m/%d/%Y").date()
                        flight_end   = datetime.strptime(dates[1], "%m/%d/%Y").date()
                    except ValueError:
                        pass
                elif len(dates) == 1:
                    try:
                        flight_start = datetime.strptime(dates[0], "%m/%d/%Y").date()
                    except ValueError:
                        pass

    # ── Find week-date header row ─────────────────────────────────────────────
    # Locate the row containing sequentially weekly datetime values.
    header_row_idx: Optional[int] = None
    week_start_dates: list[date] = []
    week_cols: list[int] = []  # 1-based column indices

    for row in ws.iter_rows():
        date_cells = [
            (cell.column, cell.value.date())
            for cell in row
            if isinstance(cell.value, datetime)
        ]
        if len(date_cells) >= 2:
            date_cells.sort(key=lambda x: x[0])
            dates_only = [d for _, d in date_cells]
            if all((dates_only[i+1] - dates_only[i]).days == 7 for i in range(len(dates_only)-1)):
                header_row_idx = row[0].row
                week_start_dates = dates_only
                week_cols = [c for c, _ in date_cells]
                break

    if not week_start_dates:
        raise ValueError("Could not find weekly date header row in XLSX")

    # Week end dates snap to broadcast-week Sunday
    week_date_ranges: list[tuple[date, date]] = [
        (s, s + timedelta(days=(6 - s.weekday()) % 7))
        for s in week_start_dates
    ]

    if flight_start is None:
        flight_start = week_date_ranges[0][0]
    if flight_end is None:
        flight_end = week_date_ranges[-1][1]

    # ── Parse data rows ───────────────────────────────────────────────────────
    lines: list[ImprentaLine] = []
    current_market = ""

    for row in ws.iter_rows(min_row=header_row_idx + 1):
        col_a = str(row[0].value or "").strip()
        if not col_a or col_a == "``":
            continue

        # Stop at standalone metadata labels that follow the data section
        if col_a.upper() in ("TV",):
            break

        # Skip summary rows
        if col_a.lower().startswith("total"):
            continue

        # Read spot counts for this row
        spot_vals: list[int] = []
        for wc in week_cols:
            try:
                spot_vals.append(int(row[wc - 1].value or 0))
            except (TypeError, ValueError):
                spot_vals.append(0)

        if not any(s > 0 for s in spot_vals):
            # No spots → market label row or notes
            col_b = row[1].value
            if col_b is None:
                current_market = _market_code(col_a)
            continue

        # Net rate
        try:
            rate_net = float(row[1].value or 0)
        except (TypeError, ValueError):
            continue

        duration = _parse_duration(str(row[2].value or ""))
        is_bonus = rate_net == 0 or "bonus" in col_a.lower()
        days = _extract_days(col_a)
        time_str = _extract_time(col_a)
        program = _clean_program(col_a)

        rate_gross = 0.0 if is_bonus else round(rate_net * gross_up_factor, 2)

        lines.append(ImprentaLine(
            program=program,
            days=days,
            time=time_str,
            duration=duration,
            rate_net=rate_net,
            rate_gross=rate_gross,
            spots_by_week=list(spot_vals),
            week_date_ranges=list(week_date_ranges),
            market=current_market,
            is_bonus=is_bonus,
            is_bookend=is_bookend and not is_bonus,
        ))

    primary_market = current_market or (lines[0].market if lines else "")

    return ImprentaParseResult(
        lines=lines,
        flight_start=flight_start,
        flight_end=flight_end,
        campaign=campaign,
        client=client,
        market=primary_market,
        week_start_dates=week_start_dates,
        is_bookend=is_bookend,
        gross_up_factor=gross_up_factor,
    )


# ── PDF parser ────────────────────────────────────────────────────────────────
def _parse_imprenta_pdf(
    file_path: Path,
    gross_up_factor: float,
) -> ImprentaParseResult:
    """Parse an Imprenta PDF broadcast order."""
    import pdfplumber

    lines: list[ImprentaLine] = []
    is_bookend = False
    campaign = ""
    client = ""
    flight_start: Optional[date] = None
    flight_end: Optional[date] = None
    week_start_dates: list[date] = []
    week_date_ranges: list[tuple[date, date]] = []
    primary_market = ""
    is_format_b = False
    duration_b = 30  # used only for format B

    # Pre-scan page 1 to detect format B and extract duration
    with pdfplumber.open(str(file_path)) as _pre:
        if _pre.pages:
            _first = _pre.pages[0].extract_text() or ""
            _lines = _first.splitlines()
            for _i, _lt in enumerate(_lines):
                if re.search(r'(?i)^Agency\s*:', _lt.strip()):
                    _ctx = _lt + (" " + _lines[_i + 1] if _i + 1 < len(_lines) else "")
                    if "IMPRENTA" in _ctx.upper():
                        is_format_b = True
                    break
            if is_format_b:
                for _lt in _lines:
                    _dm = re.search(r':(\d+)\s*sec', _lt.lower())
                    if _dm:
                        duration_b = int(_dm.group(1))
                        break
                # First non-empty line is the campaign title
                for _lt in _lines:
                    if _lt.strip():
                        campaign = _lt.strip()
                        break

    with pdfplumber.open(str(file_path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            current_market = primary_market  # inherit market from previous pages

            # ── Metadata + market labels from page text ───────────────────
            for line_text in text.splitlines():
                v = line_text.strip()
                if not v:
                    continue
                vl = v.lower()
                if "bookend" in vl:
                    is_bookend = True
                if "campaign" in vl and not campaign:
                    campaign = re.sub(r'(?i)^campaign\s*:', '', v).strip()
                if re.search(r'(?i)\bclient\s*:', v) and not client and not is_format_b:
                    client = re.sub(r'(?i)^.*\bclient\s*:\s*', '', v).strip()
                if ("flight" in vl or "estimate" in vl) and not flight_start:
                    dates = re.findall(r'\d{1,2}/\d{1,2}/\d{4}', v)
                    if len(dates) >= 2:
                        try:
                            flight_start = datetime.strptime(dates[0], "%m/%d/%Y").date()
                            flight_end   = datetime.strptime(dates[1], "%m/%d/%Y").date()
                        except ValueError:
                            pass
                    elif len(dates) == 1:
                        try:
                            flight_start = datetime.strptime(dates[0], "%m/%d/%Y").date()
                        except ValueError:
                            pass
                mcode = _market_code_if_exact(v)
                if mcode:
                    current_market = mcode
                    if not primary_market:
                        primary_market = mcode

            # ── Table data ────────────────────────────────────────────────
            for table in page.extract_tables():
                if not table:
                    continue

                # Find header row: contains ≥2 sequentially weekly date strings
                header_idx: Optional[int] = None
                local_week_cols: list[int] = []
                local_week_dates: list[date] = []

                for row_i, row in enumerate(table):
                    date_hits = []
                    for col_i, cell in enumerate(row):
                        if cell:
                            d = _parse_pdf_date(str(cell))
                            if d:
                                date_hits.append((col_i, d))
                    if len(date_hits) >= 2:
                        date_hits.sort(key=lambda x: x[0])
                        # year-less columns: the year by position (28-Dec, 4-Jan)
                        dates_seq = roll_years([d for _, d in date_hits])
                        if all(
                            (dates_seq[i + 1] - dates_seq[i]).days == 7
                            for i in range(len(dates_seq) - 1)
                        ):
                            header_idx = row_i
                            local_week_cols = [c for c, _ in date_hits]
                            local_week_dates = dates_seq
                            break

                if not local_week_dates:
                    continue

                if not week_start_dates:
                    week_start_dates = local_week_dates
                    week_date_ranges = [
                        (s, s + timedelta(days=(6 - s.weekday()) % 7))
                        for s in week_start_dates
                    ]

                # Parse data rows
                table_market = current_market
                for row in table[header_idx + 1:]:
                    if not row or not row[0]:
                        continue
                    col_a = str(row[0]).strip()
                    if not col_a or col_a == '``':
                        continue
                    if col_a.lower().startswith('total'):
                        continue

                    # Spot counts per week
                    spot_vals: list[int] = []
                    for col_i in local_week_cols:
                        try:
                            spot_vals.append(int(str(row[col_i] or '0').strip()))
                        except (TypeError, ValueError):
                            spot_vals.append(0)

                    if not any(s > 0 for s in spot_vals):
                        continue

                    if is_format_b:
                        # Format B: col0=program, col1=market, col2=daypart, col3=rate
                        col_a = re.sub(r'\s+', ' ', col_a)  # collapse embedded newlines
                        col_market = str(row[1] or "").strip() if len(row) > 1 else ""
                        row_market = _market_code(col_market) if col_market else table_market
                        col_daypart = str(row[2] or "").strip() if len(row) > 2 else ""
                        days     = _extract_days(col_daypart) if col_daypart else "M-Su"
                        time_str = _extract_time(col_daypart) if col_daypart else ""
                        rate_net = _parse_rate(row[3] if len(row) > 3 else None)
                        is_bonus = rate_net == 0 or 'bonus' in col_a.lower()
                        rate_gross = 0.0 if is_bonus else round(rate_net * gross_up_factor, 2)
                        lines.append(ImprentaLine(
                            program=col_a,
                            days=days,
                            time=time_str,
                            duration=duration_b,
                            rate_net=rate_net,
                            rate_gross=rate_gross,
                            spots_by_week=list(spot_vals),
                            week_date_ranges=list(week_date_ranges),
                            market=row_market,
                            is_bonus=is_bonus,
                            is_bookend=is_bookend and not is_bonus,
                        ))
                    else:
                        # Format A: market label rows, col0=program+days+time, col1=rate, col2=duration
                        mcode = _market_code_if_exact(col_a)
                        if mcode:
                            table_market = mcode
                            continue
                        rate_net  = _parse_rate(row[1] if len(row) > 1 else None)
                        duration  = _parse_duration(str(row[2] or '') if len(row) > 2 else '')
                        is_bonus  = rate_net == 0 or 'bonus' in col_a.lower()
                        days      = _extract_days(col_a)
                        time_str  = _extract_time(col_a)
                        program   = _clean_program(col_a)
                        rate_gross = 0.0 if is_bonus else round(rate_net * gross_up_factor, 2)
                        lines.append(ImprentaLine(
                            program=program,
                            days=days,
                            time=time_str,
                            duration=duration,
                            rate_net=rate_net,
                            rate_gross=rate_gross,
                            spots_by_week=list(spot_vals),
                            week_date_ranges=list(week_date_ranges),
                            market=table_market,
                            is_bonus=is_bonus,
                            is_bookend=is_bookend and not is_bonus,
                        ))

    if flight_start is None and week_date_ranges:
        flight_start = week_date_ranges[0][0]
    if flight_end is None and week_date_ranges:
        flight_end = week_date_ranges[-1][1]
    if not primary_market and lines:
        primary_market = lines[0].market

    return ImprentaParseResult(
        lines=lines,
        flight_start=flight_start,
        flight_end=flight_end,
        campaign=campaign,
        client=client,
        market=primary_market,
        week_start_dates=week_start_dates,
        is_bookend=is_bookend,
        gross_up_factor=gross_up_factor,
    )


# ── Public entry point ────────────────────────────────────────────────────────
def parse_imprenta_file(
    file_path: Path,
    gross_up_factor: float = 1 / 0.85,
) -> ImprentaParseResult:
    """Parse an Imprenta XLSX or PDF broadcast order."""
    file_path = Path(file_path)
    if file_path.suffix.lower() == '.pdf':
        return _parse_imprenta_pdf(file_path, gross_up_factor)
    return _parse_imprenta_xlsx(file_path, gross_up_factor)
