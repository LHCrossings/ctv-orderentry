"""
Charmaine Client Order Parser
Parses Charmaine's Excel-based insertion order PDFs (printed to PDF).

═══════════════════════════════════════════════════════════════════════════════
FORMAT DESCRIPTION
═══════════════════════════════════════════════════════════════════════════════

Charmaine's template is an Excel-based IO printed to PDF. Visual format:

HEADER SECTION:
    - Title line: "Crossings TV: {Advertiser} {Campaign}"
    - Advertiser, Contact, Email, Station, Languages fields
    - "AIRTIME - Schedule -:{duration} seconds   Week of {start} through {end}"
    - Market line: "{Market description}"

TABLE SECTION (pdfplumber extracts cleanly):
    Row 0: Market header row (e.g., "Central Valley of California...")
    Row 1: Column headers: Language | Daypart | Unit Value | Week1 | Week2 | ... | Total Spots | Total Amount
    Row 2+: Data rows:
        - Paid lines: Language name | time range | $rate | spots... | total | $amount
        - Bonus lines: Language name | "{Language} ROS Bonus" | $- | spots... | total | $-
    Summary rows: "Total Paid", "Total Bonus", "Total Units"

KEY CHARACTERISTICS:
    - Bonus rows identified by "ROS Bonus" in Daypart column
    - BONUS rows in text extraction start with "BONUS" prefix
    - Rate column: "$ 30.00" for paid, "$ -" for bonus
    - Week columns contain spot counts per week
    - Single market per page (market detected from header row)
    - No agency name present = likely CLIENT order (not agency)
    - Duration specified in header: ":15 seconds" or ":30 seconds"

═══════════════════════════════════════════════════════════════════════════════
"""

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import pdfplumber

try:  # package import (app, tests) or script import (parsers/ on sys.path)
    from .week_years import guess_year, roll_year_strings
except ImportError:  # pragma: no cover
    from week_years import guess_year, roll_year_strings


@dataclass(frozen=True)
class CharmaineWeekColumn:
    """Represents a week column header with its date."""
    label: str          # e.g., "27-Apr", "4-May"
    start_date: str     # e.g., "04/27/2026" (MM/DD/YYYY for Etere)


@dataclass(frozen=True)
class CharmaineLine:
    """Represents a single line item from Charmaine order."""
    language: str           # "Chinese", "Filipino", "Hmong", etc.
    daypart: str            # "M-F 7p-11p; Sat-Sun 7p-12a" or "Chinese ROS Bonus"
    is_bonus: bool          # True if this is a bonus/ROS line
    rate: float             # Per-spot rate (0.0 for bonus)
    weekly_spots: list[int] # Spots per week [10, 6] etc.
    total_spots: int        # Total spots across all weeks
    total_amount: float     # Total dollar amount


@dataclass
class CharmaineOrder:
    """Complete parsed Charmaine order."""
    advertiser: str                     # "Sacramento Region Community Foundation"
    contact: str                        # "Vasey Coman"
    email: str                          # "Vasey@sacregcf.org"
    campaign: str                       # "Big Day Of Giving" (from title)
    station: str                        # "Crossings TV"
    languages: str                      # "Mandarin, Tagalog, Vietnamese, Hindi, Hmong, Korean"
    market: str                         # "CVC" (detected from market description)
    duration_seconds: int               # 15 or 30
    flight_start: str                   # "04/27/2026" (MM/DD/YYYY)
    flight_end: str                     # "05/07/2026" (MM/DD/YYYY)
    week_columns: list[CharmaineWeekColumn]  # Week date columns
    lines: list[CharmaineLine] = field(default_factory=list)
    pdf_path: str = ""
    year: int = 0                       # Detected or inferred year
    is_single_flight: bool = False      # True when one date-range column (no weekly breakdown)


# ═══════════════════════════════════════════════════════════════════════════════
# MARKET DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

MARKET_KEYWORDS: dict[str, list[str]] = {
    "CVC": ["central valley", "sacramento", "kbtv"],
    "SFO": ["san francisco", "ktsf"],
    "LAX": ["los angeles", "la market"],
    "SEA": ["seattle"],
    "HOU": ["houston"],
    "CMP": ["chicago", "minneapolis"],
    "WDC": ["washington", "d.c."],
    "NYC": ["new york", "new jersey"],
    "MMT": ["multimarket", "national"],
    "DAL": ["dallas"],
}


def detect_market_from_text(text: str) -> str:
    """
    Detect market code from market description text.
    
    Args:
        text: Market description line from PDF
        
    Returns:
        Market code (e.g., "CVC") or "UNKNOWN"
    """
    text_lower = text.lower()
    for market_code, keywords in MARKET_KEYWORDS.items():
        if any(kw in text_lower for kw in keywords):
            return market_code
    return "UNKNOWN"


# ═══════════════════════════════════════════════════════════════════════════════
# DATE PARSING
# ═══════════════════════════════════════════════════════════════════════════════

def parse_flight_dates(header_text: str, year: int) -> tuple[str, str]:
    """
    Parse flight start and end dates from header text.
    
    Handles formats like:
        "Week of 4/27 through May 7"
        "Week of 1/6 through 1/31"
        "3/23/2026 -5/24/2026"
        "3/23/2026-5/24/2026"
        "Flight schedule 3/23/2026 -5/24/2026"
    
    Args:
        header_text: The header text containing dates
        year: Year to use for dates without year
        
    Returns:
        Tuple of (start_date, end_date) in MM/DD/YYYY format
    """
    # Try direct date range: "M/D/YYYY -M/D/YYYY" or "M/D/YYYY-M/D/YYYY"
    direct_match = re.search(
        r'(\d{1,2}/\d{1,2}/\d{4})\s*-\s*(\d{1,2}/\d{1,2}/\d{4})',
        header_text
    )
    if direct_match:
        start_raw = direct_match.group(1)
        end_raw = direct_match.group(2)
        # Normalize to MM/DD/YYYY
        start_date = _normalize_date_mmddyyyy(start_raw)
        end_date = _normalize_date_mmddyyyy(end_raw)
        return start_date, end_date
    
    # Try "M/D through M/D" (no "Week of" prefix — e.g. "Flight Dates 3/4 through 3/17")
    simple_through = re.search(
        r'(\d{1,2}/\d{1,2}(?:/\d{4})?)\s+through\s+(\d{1,2}/\d{1,2}(?:/\d{4})?)',
        header_text
    )
    if simple_through:
        start_raw = simple_through.group(1).strip()
        end_raw = simple_through.group(2).strip()
        start_date = _parse_flexible_date(start_raw, year)
        end_date = _parse_flexible_date(end_raw, year)
        return _range_in_order(start_date, end_date)

    # Try "Week of {start} through {end}"
    match = re.search(
        r'[Ww]eek\s+of\s+(.+?)\s+through\s+(.+?)(?:\s*$)',
        header_text
    )
    if not match:
        return ("", "")
    
    start_raw = match.group(1).strip()
    end_raw = match.group(2).strip()
    
    start_date = _parse_flexible_date(start_raw, year)
    end_date = _parse_flexible_date(end_raw, year)

    return _range_in_order(start_date, end_date)


def _range_in_order(start_date: str, end_date: str) -> tuple[str, str]:
    """Both ends were given one year. An end before its start is in the next year
    ("11/30 through 1/10")."""
    if start_date and end_date:
        start_date, end_date = roll_year_strings([start_date, end_date])
        s = datetime.strptime(start_date, "%m/%d/%Y")
        e = datetime.strptime(end_date, "%m/%d/%Y")
        if e < s:
            end_date = e.replace(year=e.year + 1).strftime("%m/%d/%Y")
    return start_date, end_date


def _year_for_columns(week_labels: list[str], year: int, year_printed: bool) -> int:
    """The year of the first week column. A year printed on the document stands. With no
    year anywhere the first column is the occurrence nearest today (a Monday wins), not
    "the current year": a 4-Jan order entered on 12/23 is next year's."""
    if year_printed:
        return year
    for col in parse_week_column_dates(week_labels, 2000):
        if col.start_date:
            return guess_year(int(col.start_date[0:2]), int(col.start_date[3:5]))
    return year


def _normalize_date_mmddyyyy(date_str: str) -> str:
    """Normalize M/D/YYYY to MM/DD/YYYY."""
    parts = date_str.split('/')
    if len(parts) == 3:
        return f"{int(parts[0]):02d}/{int(parts[1]):02d}/{parts[2]}"
    return date_str


def _parse_flexible_date(date_str: str, year: int) -> str:
    """
    Parse a flexible date string into MM/DD/YYYY format.
    
    Handles: "4/27", "May 7", "October 31", "1/6", "Jan 15"
    
    Args:
        date_str: Flexible date string
        year: Year to use
        
    Returns:
        Date in MM/DD/YYYY format
    """
    month_names = {
        'jan': 1, 'january': 1, 'feb': 2, 'february': 2,
        'mar': 3, 'march': 3, 'apr': 4, 'april': 4,
        'may': 5, 'jun': 6, 'june': 6,
        'jul': 7, 'july': 7, 'aug': 8, 'august': 8,
        'sep': 9, 'september': 9, 'oct': 10, 'october': 10,
        'nov': 11, 'november': 11, 'dec': 12, 'december': 12,
    }
    
    # Try numeric: "4/27"
    numeric_match = re.match(r'(\d{1,2})/(\d{1,2})', date_str)
    if numeric_match:
        month = int(numeric_match.group(1))
        day = int(numeric_match.group(2))
        return f"{month:02d}/{day:02d}/{year}"
    
    # Try named: "May 7", "October 31"
    named_match = re.match(r'([A-Za-z]+)\s+(\d{1,2})', date_str)
    if named_match:
        month_str = named_match.group(1).lower()
        day = int(named_match.group(2))
        month = month_names.get(month_str, 0)
        if month:
            return f"{month:02d}/{day:02d}/{year}"
    
    return ""


def parse_week_column_dates(
    column_labels: list[str],
    year: int
) -> list[CharmaineWeekColumn]:
    """
    Parse week column headers into structured date objects.
    
    Column headers like "27-Apr", "4-May" → CharmaineWeekColumn with start dates.
    
    Args:
        column_labels: List of column header strings
        year: Year to use for dates
        
    Returns:
        List of CharmaineWeekColumn objects
    """
    month_abbrev = {
        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4,
        'may': 5, 'jun': 6, 'jul': 7, 'aug': 8,
        'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12,
    }
    
    columns = []
    for label in column_labels:
        # Try "27-Apr" format
        match = re.match(r'(\d{1,2})-([A-Za-z]+)', label)
        if match:
            day = int(match.group(1))
            month_str = match.group(2).lower()[:3]
            month = month_abbrev.get(month_str, 0)
            if month:
                date_str = f"{month:02d}/{day:02d}/{year}"
                columns.append(CharmaineWeekColumn(label=label, start_date=date_str))
                continue
        
        # Try "Apr-27" format (reversed)
        match = re.match(r'([A-Za-z]+)-(\d{1,2})', label)
        if match:
            month_str = match.group(1).lower()[:3]
            day = int(match.group(2))
            month = month_abbrev.get(month_str, 0)
            if month:
                date_str = f"{month:02d}/{day:02d}/{year}"
                columns.append(CharmaineWeekColumn(label=label, start_date=date_str))
                continue
        
        # Fallback: keep label but empty date
        columns.append(CharmaineWeekColumn(label=label, start_date=""))

    # `year` is the first column's; later columns take theirs by position (28-Dec, 4-Jan).
    rolled = roll_year_strings([c.start_date for c in columns])
    return [CharmaineWeekColumn(label=c.label, start_date=d) for c, d in zip(columns, rolled)]


# ═══════════════════════════════════════════════════════════════════════════════
# RATE PARSING
# ═══════════════════════════════════════════════════════════════════════════════

def parse_rate(rate_str: str) -> float:
    """
    Parse rate from table cell.

    Handles: "$ 30.00", "$30", "$ -", "$-", "-", "", "35,00" (European decimal)
    """
    if not rate_str:
        return 0.0

    cleaned = rate_str.replace('$', '').replace(' ', '').strip()

    if cleaned in ['-', '', '–', '—']:
        return 0.0

    # "35,00" → European decimal (comma + exactly 2 digits, no period) → 35.00
    if re.match(r'^\d+,\d{2}$', cleaned):
        cleaned = cleaned.replace(',', '.')
    else:
        cleaned = cleaned.replace(',', '')

    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_amount(amount_str: str) -> float:
    """
    Parse total amount from table cell.
    
    Handles: "$ 480.00", "$ 2,500.00", "$ -"
    """
    return parse_rate(amount_str)  # Same logic


def parse_spots(spots_str: str) -> int:
    """
    Parse spot count from table cell.
    
    Handles: "10", "0", "", None
    """
    if not spots_str:
        return 0
    try:
        return int(spots_str.strip())
    except ValueError:
        return 0


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN PARSER
# ═══════════════════════════════════════════════════════════════════════════════

def _split_text_language_daypart(text: str) -> tuple[str, str]:
    """
    Split a combined OCR text token into (language, daypart).

    "Chinese(Cantonese)News M—F7p-8p" → ("Chinese(Cantonese)News", "M-F 7p-8p")
    "Chinese ROSBonus" → ("Chinese", "ROS Bonus")
    """
    ros = re.search(r'(?i)ros\s*bonus', text)
    if ros:
        return text[:ros.start()].strip(), "ROS Bonus"

    # Day-range start: day letter → separator → day/month letter
    # Handles M-F, M—F, M~Sat, Sa-Su, etc.
    day_start = re.search(r'(?<![A-Za-z])[MWFSTRU][-—–~][MWFSTRU]', text)
    if day_start:
        lang = text[: day_start.start()].strip()
        daypart = text[day_start.start():]
        daypart = re.sub(r'[—–~]', '-', daypart)
        daypart = re.sub(r'[»›]', '-', daypart)
        return lang, daypart.strip()

    return text.strip(), ""


def _parse_page_text_fallback(
    text: str,
    pdf_path: str,
    page_num: int,
) -> Optional[CharmaineOrder]:
    """
    Text-based fallback for Charmaine PDFs where pdfplumber finds no tables.

    Handles OCR-heavy or image-based PDFs. Parses the structured text
    layout: header row with week columns, then data rows with rate + spot
    counts.
    """
    MONTHS = r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)'
    lines = text.split('\n')

    # ── 1. Find column-header line (≥2 week date tokens) ──────────────────
    header_idx = -1
    week_labels: list[str] = []
    duration_seconds = 30

    for idx, raw_line in enumerate(lines):
        # Normalize OCR artifact 'l' → '1' before a dash; em-dash → hyphen
        cleaned = re.sub(r'\bl(?=[-—–])', '1', raw_line)
        cleaned = re.sub(r'[—–]', '-', cleaned)
        wk = re.findall(rf'\d{{1,2}}-{MONTHS}', cleaned)
        if len(wk) >= 2:
            header_idx = idx
            week_labels = wk
            dm = re.search(r':(\d+)\s*seconds?', raw_line, re.IGNORECASE)
            if dm:
                duration_seconds = int(dm.group(1))
            break

    if header_idx == -1:
        return None

    # ── 2. Parse metadata from lines above the header ─────────────────────
    advertiser = ""
    flight_start = ""
    flight_end = ""
    year = datetime.now().year
    year_printed = False

    for raw_line in lines[:header_idx]:
        ls = raw_line.strip()
        yr_m = re.search(r'20\d{2}', ls)
        if yr_m:
            year = int(yr_m.group())
            year_printed = True
        dm = re.search(r':(\d+)\s*seconds?', ls, re.IGNORECASE)
        if dm and duration_seconds == 30:
            duration_seconds = int(dm.group(1))
        # Client / Advertiser field (handles "Client:", "Clien1z" OCR artifact)
        m = re.match(r'(?:[Cc]lien[t1]|[Aa]dvertiser)\s*[:z\s]\s*(.+)', ls)
        if m and not advertiser:
            val = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', m.group(1).strip())
            advertiser = val
        # Flight dates: "5/5through6/2"
        fm = re.search(r'(\d{1,2}/\d{1,2})\s*through\s*(\d{1,2}/\d{1,2})', ls)
        if fm and not flight_start:
            flight_start, flight_end = _range_in_order(
                _parse_flexible_date(fm.group(1), year),
                _parse_flexible_date(fm.group(2), year),
            )

    # Title-line advertiser fallback
    if not advertiser:
        for raw_line in lines:
            ls = raw_line.strip()
            if ls and len(ls) > 3:
                ls = re.sub(r'\s*[Mm]edia\s+[Cc]ampaign\b.*', '', ls).strip()
                if ls:
                    advertiser = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', ls)
                break

    # ── 3. Parse data rows ─────────────────────────────────────────────────
    DATA_RE = re.compile(
        r'\$\s*([\d,]+\.?\d*|-|[–—])\s+'
        r'((?:[\d%\'"?]+\s+){2,}[\d%\'"?]+)'
    )
    SKIP_PREFIXES = (
        'paid', 'bonuses', 'total', 'airtime', 'editing',
        'amount', 'production', 'airtimecost',
    )

    parsed_lines: list[CharmaineLine] = []
    pending: list[str] = []

    for raw_line in lines[header_idx + 1:]:
        ls = raw_line.strip()
        if not ls or ls in ("'", '"', '—', '─', '–', '-'):
            continue
        ls_norm = ls.lower().replace(' ', '')
        if any(ls_norm.startswith(p.replace(' ', '')) for p in SKIP_PREFIXES):
            pending = []
            continue

        m = DATA_RE.search(ls)
        if m:
            rate_str  = m.group(1)
            spots_raw = m.group(2).strip()
            prefix    = ls[: m.start()].strip()
            full_label = ' '.join(pending + ([prefix] if prefix else []))
            pending = []

            # Parse spot numbers; strip OCR noise like %, ', ?
            spot_nums: list[int] = []
            for tok in spots_raw.split():
                digits = re.sub(r'\D', '', tok)
                spot_nums.append(int(digits) if digits else 0)

            n_weeks = len(week_labels)
            if len(spot_nums) > n_weeks:
                weekly = spot_nums[:n_weeks]
                total  = spot_nums[-1]
            elif len(spot_nums) == n_weeks:
                weekly = spot_nums
                total  = sum(spot_nums)
            else:
                weekly = spot_nums + [0] * (n_weeks - len(spot_nums))
                total  = sum(spot_nums)

            if total == 0 and all(s == 0 for s in weekly):
                continue

            is_bonus = (
                'rosbonus' in full_label.lower().replace(' ', '')
                or rate_str.strip() in ('-', '–', '—')
            )
            rate = parse_rate(rate_str)
            lang, daypart = _split_text_language_daypart(full_label)

            parsed_lines.append(CharmaineLine(
                language=lang,
                daypart=daypart,
                is_bonus=is_bonus,
                rate=rate,
                weekly_spots=weekly,
                total_spots=total,
                total_amount=0.0,
            ))
        else:
            if ls:
                pending.append(ls)

    if not parsed_lines:
        return None

    year = _year_for_columns(week_labels, year, year_printed)
    week_columns = parse_week_column_dates(week_labels, year)
    market       = detect_market_from_text(text)

    # Derive flight dates from week columns when not in the PDF header
    if not flight_start or not flight_end:
        from datetime import datetime as _dt
        from datetime import timedelta as _td
        valid_cols = [w for w in week_columns if w.start_date]
        if valid_cols:
            if not flight_start:
                flight_start = valid_cols[0].start_date  # already MM/DD/YYYY
            if not flight_end:
                last = _dt.strptime(valid_cols[-1].start_date, '%m/%d/%Y').date()
                flight_end = (last + _td(days=6)).strftime('%m/%d/%Y')

    return CharmaineOrder(
        advertiser=advertiser,
        contact="",
        email="",
        campaign="",
        station="Crossings TV",
        languages="",
        market=market,
        duration_seconds=duration_seconds,
        flight_start=flight_start,
        flight_end=flight_end,
        week_columns=week_columns,
        lines=parsed_lines,
        pdf_path=pdf_path,
        year=year,
        is_single_flight=False,
    )


def parse_charmaine_pdf(pdf_path: str) -> list[CharmaineOrder]:
    """
    Parse a Charmaine-style insertion order PDF.

    Each page may represent a separate order (if multi-page with different
    markets or campaigns). Currently handles single-page orders.

    Args:
        pdf_path: Path to the PDF file

    Returns:
        List of CharmaineOrder objects (one per page/order)
    """
    orders: list[CharmaineOrder] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            tables = page.extract_tables()

            # No tables: try text-based fallback (OCR-heavy or unstructured PDFs)
            if not tables:
                order = _parse_page_text_fallback(text, pdf_path, page_num)
                if order and order.lines:
                    orders.append(order)
                continue
            
            # Check if this page has actual order data
            has_order_data = any(
                row for table in tables for row in table
                if row and any(cell and ('$' in str(cell) or 'ROS' in str(cell))
                              for cell in row if cell)
            )
            if not has_order_data:
                continue
            
            order = _parse_page(text, tables, pdf_path, page_num)
            if order and order.lines:
                orders.append(order)
    
    return orders


def _parse_page(
    text: str,
    tables: list,
    pdf_path: str,
    page_num: int
) -> Optional[CharmaineOrder]:
    """
    Parse a single page into a CharmaineOrder.
    
    Args:
        text: Full text of the page
        tables: All tables extracted from the page
        pdf_path: Source PDF path
        page_num: Page number (0-indexed)
        
    Returns:
        CharmaineOrder or None if page doesn't contain valid order data
    """
    lines_text = text.split('\n')
    
    # ═══════════════════════════════════════════════════════════════
    # PARSE HEADER FIELDS FROM TEXT AND TABLES
    # ═══════════════════════════════════════════════════════════════
    
    advertiser = ""
    contact = ""
    email = ""
    station = ""
    languages = ""
    campaign = ""
    duration_seconds = 30  # Default
    year = datetime.now().year
    year_printed = False
    airtime_line = ""  # Initialized early; may be set from text or table
    
    # ── Strategy 1: Parse from free text lines (BDOG-style) ──
    
    for line in lines_text:
        line_stripped = line.strip()
        
        # Title line: "Crossings TV: {Advertiser} "{Campaign}""
        if line_stripped.startswith("Crossings TV:"):
            # Extract campaign from quotes
            quote_match = re.search(r'"(.+?)"', line_stripped)
            if quote_match:
                campaign = quote_match.group(1)
        
        # Explicit fields (BDOG format: "Advertiser Name Here")
        if line_stripped.startswith("Advertiser ") and not advertiser:
            advertiser = line_stripped.replace("Advertiser ", "", 1).strip()
        elif line_stripped.startswith("Client ") and not advertiser:
            val = line_stripped.replace("Client ", "", 1).strip()
            # Strip trailing label tokens from same-line adjacent cells (e.g. "... Address:")
            val = re.sub(r'\s+(?:Address|Phone|Email|Contact|Fax)\s*:.*$', '', val, flags=re.IGNORECASE).strip()
            # Skip signature/placeholder labels (e.g., "Client signature", "Client name")
            if val and val.lower() not in ('signature', 'name', 'print', 'initial', 'date'):
                advertiser = val
        elif line_stripped.startswith("Campaign ") and not campaign:
            campaign = line_stripped.replace("Campaign ", "", 1).strip()
        elif line_stripped.startswith("Contact ") and not contact:
            contact = line_stripped.replace("Contact ", "", 1).strip()
        elif line_stripped.startswith("Email ") and not email:
            email = line_stripped.replace("Email ", "", 1).strip()
        elif line_stripped.startswith("Station ") and not station:
            station = line_stripped.replace("Station ", "", 1).strip()
        elif line_stripped.startswith("Languages ") and not languages:
            languages = line_stripped.replace("Languages ", "", 1).strip()

        # "Airtime :60seconds ..." field (new format, no "Schedule" keyword)
        if line_stripped.lower().startswith("airtime ") and duration_seconds == 30:
            dur_match = re.search(r':(\d+)\s*seconds?', line_stripped, re.IGNORECASE)
            if dur_match:
                duration_seconds = int(dur_match.group(1))

        # "Flight Dates M/D through M/D" field (new format)
        if line_stripped.lower().startswith("flight dates ") and not airtime_line:
            airtime_line = line_stripped[len("flight dates "):].strip()

        # AIRTIME line: duration + flight dates (BDOG format)
        if "AIRTIME" in line_stripped and "Schedule" in line_stripped:
            dur_match = re.search(r':(\d+)\s*seconds?', line_stripped)
            if dur_match:
                duration_seconds = int(dur_match.group(1))
            
            year_match = re.search(r'20\d{2}', line_stripped)
            if year_match:
                year = int(year_match.group())
                year_printed = True
        
        # Flight schedule line (Ntooitive format: "Flight schedule 3/23/2026 -5/24/2026")
        if "flight schedule" in line_stripped.lower() and not year:
            year_match = re.search(r'20\d{2}', line_stripped)
            if year_match:
                year = int(year_match.group())
                year_printed = True
    
    # ── Strategy 2: Parse from header tables (Ntooitive-style) ──
    # These PDFs have structured key-value tables instead of free text
    
    for table in tables:
        if not table or len(table) < 2:
            continue
        
        # Check if this looks like a header table (small, key-value pairs)
        if len(table) > 12:
            continue  # Too many rows — likely a data table
        
        for row in table:
            if not row or len(row) < 2:
                continue
            
            key = str(row[0]).strip().rstrip(':') if row[0] else ""
            val = str(row[1]).strip() if row[1] else ""
            key_lower = key.lower()
            
            if not key or not val:
                continue
            
            if key_lower == "advertiser" and not advertiser:
                # Clean up: "L.A. Care Health (LA Covered) campaign" → stop at "campaign"
                # Some PDFs merge adjacent cells
                advertiser = val
                # Remove trailing noise like "campaign", "Billing", "Broadcast"
                for noise in [" campaign", " Billing", " Broadcast"]:
                    if noise in advertiser:
                        advertiser = advertiser[:advertiser.index(noise)].strip()
            
            elif key_lower == "contact" and not contact:
                contact = val
            
            elif key_lower == "email" and not email:
                email = val
            
            elif key_lower == "media buying agency" and not campaign:
                # Agency name is in this field — but we track it for billing detection
                pass
            
            elif key_lower == "flight schedule":
                # "3/23/2026 -5/24/2026"
                year_match = re.search(r'20\d{2}', val)
                if year_match:
                    year = int(year_match.group())
                    year_printed = True
            
            elif key_lower == "market" and not station:
                station = val
    
    # ── Extract campaign from title or advertiser line ──
    
    if not campaign:
        # Check the data table header row for campaign hints
        # e.g., "California-Los Angeles Spectrum 1519 3/23/2026-5/24/2026"
        # Or check the text for "Crossings TV Media Proposal" (no campaign in title)
        
        # Look in text for explicit campaign label
        for line in lines_text:
            ls = line.strip()
            # "Advertiser: L.A. Care Health (LA Covered) campaign Broadcast"
            # → The word(s) between advertiser and "campaign" keyword are the client
            # → The word after "campaign" is actually the billing cycle, not campaign name
            pass
        
        # If no campaign found, try to infer from context
        # Use "Medi-Cal" from filename or "Broadcast" as generic
        if not campaign:
            # Check filename for campaign hints
            filename = os.path.basename(pdf_path) if pdf_path else ""
            # Look for meaningful keywords between underscores/spaces
            for part in re.split(r'[_\s]+', filename):
                # Remove file extension and parenthetical suffixes
                part_clean = re.sub(r'\.\w+$', '', part).strip()
                part_clean = re.sub(r'\(\d+\)$', '', part_clean).strip()
                if part_clean and part_clean.lower() not in [
                    'crossings', 'tv', 'proposal', 'contract', 'pdf', '003',
                    '(003)', str(year),
                ]:
                    # Skip agency name and advertiser name fragments
                    if advertiser and part_clean.lower() in advertiser.lower():
                        continue
                    # Skip known agency names  
                    _skip_names = [
                        "worldlink", "tatari", "tcaa", "daviselen", "misfit",
                        "igraphix", "admerasia", "opad", "rpm", "sagent",
                        "galeforce", "ntooitive", "the vida agency",
                    ]
                    if part_clean.lower() in _skip_names:
                        continue
                    # This might be a campaign hint
                    if len(part_clean) > 2:
                        # Strip trailing year (e.g., "Medi-Cal2026" → "Medi-Cal")
                        campaign = re.sub(r'20\d{2}$', '', part_clean).strip()
                        if campaign:
                            break
        
        if not campaign:
            campaign = "Broadcast"
    
    # If no explicit year found, check the PDF filename
    if year == datetime.now().year:
        year_in_path = re.search(r'20\d{2}', pdf_path)
        if year_in_path:
            year = int(year_in_path.group())
            year_printed = True
    
    # ═══════════════════════════════════════════════════════════════
    # PARSE MAIN DATA TABLE
    # ═══════════════════════════════════════════════════════════════
    
    # Find the main data table
    # The main table has: language rows, week date columns, and $ amounts
    # Key differentiator: week date headers like "23-Mar", "6-Apr", etc.
    main_table = None
    for table in tables:
        if not table or len(table) < 3:
            continue
        
        # Check if any row has week date patterns (e.g., "23-Mar", "6-Apr", "11-May")
        # or a single date-range column header (e.g., "3/4/2026 - 3/17/2026")
        has_week_dates = False
        has_flight_range = False
        has_dollars = False
        for row in table:
            if not row:
                continue
            for cell in row:
                cell_str = str(cell) if cell else ""
                # Week date pattern: number + dash + month abbreviation
                if re.search(r'\d{1,2}-(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)', cell_str):
                    has_week_dates = True
                # Single flight date range in a column header (>2 cols = not a key-value table)
                if (len(row) > 2 and
                        re.search(r'\d{1,2}/\d{1,2}/\d{4}\s*-\s*\d{1,2}/\d{1,2}/\d{4}', cell_str)):
                    has_flight_range = True
                if '$' in cell_str:
                    has_dollars = True

        if (has_week_dates or has_flight_range) and has_dollars:
            if main_table is None or len(table) > len(main_table):
                main_table = table
    
    if not main_table:
        return None
    
    # ── Detect column layout dynamically ──
    # Some PDFs have an extra leading column (e.g., "BONUS" label in col 0)
    # Find the offset by locating "Language" in the header row.
    #
    # Single-flight format (e.g., Sac County DBHS): row 0 IS the header (no market row),
    # col 0 = Language+Daypart combined, col 1 = Rate, col 2 = spot count for date range.
    # Standard Charmaine: row 0 = market, row 1 = header, col 0 = Language, col 1 = Daypart, etc.

    # Detect if row 0 is the column header row (no separate market row)
    is_single_flight = False
    if main_table[0] and any(
        cell and "language" in str(cell).lower()
        for cell in main_table[0] if cell
    ):
        header_row_idx = 0
        data_start_row = 1
        market_text = ""
    else:
        header_row_idx = 1
        data_start_row = 2
        market_text = ""
        if main_table[0]:
            for cell in main_table[0]:
                if cell and len(str(cell)) > 10:
                    market_text = str(cell)
                    break

    header_row = main_table[header_row_idx] if header_row_idx < len(main_table) else []

    # Detect column offset: find which column has "Language" header
    col_offset = 0
    for i, cell in enumerate(header_row):
        if cell and "language" in str(cell).lower():
            col_offset = i
            break

    # Detect if there are Spot Type / Length columns between Daypart and week data
    # BDOG format:  Language | Daypart | Rate | Week1 | Week2 | ... | Total | Amount
    # Ntooitive:    [extra] | Language | Daypart | SpotType | Length | Week1 | ... | Total | Rate | LineTotal | NetTotal
    has_spot_type_col = False
    spot_type_offset = 0
    for i, cell in enumerate(header_row):
        if cell and "spot type" in str(cell).lower():
            has_spot_type_col = True
            spot_type_offset = 2  # Spot Type + Length = 2 extra columns
            break

    market = detect_market_from_text(market_text)
    if market == "UNKNOWN":
        market = detect_market_from_text(text)  # Full page text fallback

    # Find week column labels from header row
    # Weeks start after: Language, Daypart, [SpotType, Length], then week dates
    week_start_col = col_offset + 2 + spot_type_offset  # After language + daypart + optional cols

    # Find where weeks end: look for "Total" column
    week_end_col = len(header_row)
    for i in range(week_start_col, len(header_row)):
        cell = str(header_row[i]).strip().lower() if header_row[i] else ""
        if "total" in cell:
            week_end_col = i
            break

    # Check if the "week area" contains a date-range column instead of weekly columns
    # e.g., "3/4/2026 - 3/17/2026" → single-flight format
    table_flight_start = ""
    table_flight_end = ""
    for i in range(week_start_col, min(week_end_col + 1, len(header_row))):
        cell_str = str(header_row[i]) if header_row[i] else ""
        date_match = re.search(
            r'(\d{1,2}/\d{1,2}/\d{4})\s*-\s*(\d{1,2}/\d{1,2}/\d{4})', cell_str
        )
        if date_match:
            is_single_flight = True
            table_flight_start = _normalize_date_mmddyyyy(date_match.group(1))
            table_flight_end = _normalize_date_mmddyyyy(date_match.group(2))
            year_match = re.search(r'20\d{2}', cell_str)
            if year_match:
                year = int(year_match.group())
                year_printed = True
            break

    week_labels: list[str] = []
    for i in range(week_start_col, week_end_col):
        cell = header_row[i]
        if cell and str(cell).strip():
            week_labels.append(str(cell).strip())

    if is_single_flight and table_flight_start:
        # Single date-range column: create one week column at flight start
        week_columns = [CharmaineWeekColumn(
            label=week_labels[0] if week_labels else table_flight_start,
            start_date=table_flight_start,
        )]
    else:
        year = _year_for_columns(week_labels, year, year_printed)
        week_columns = parse_week_column_dates(week_labels, year)

    # Parse flight dates from text or header table
    if not airtime_line:
        for line in lines_text:
            if "AIRTIME" in line:
                airtime_line = line.strip()
                break

    # Also check table rows for AIRTIME info
    if not airtime_line and tables:
        for tbl in tables:
            if tbl:
                for row in tbl:
                    for cell in row:
                        if cell and "AIRTIME" in str(cell):
                            airtime_line = str(cell).strip()
                            break

    # Also check for "Flight schedule" format
    if not airtime_line:
        for line in lines_text:
            if "flight schedule" in line.lower():
                airtime_line = line.strip()
                break

    # Try to get flight dates from header table too
    for tbl in tables:
        if tbl and len(tbl) <= 12:
            for row in tbl:
                if row and row[0] and "flight" in str(row[0]).lower():
                    airtime_line = f"{row[0]} {row[1] if len(row) > 1 and row[1] else ''}"
                    break

    flight_start, flight_end = parse_flight_dates(airtime_line, year)

    # Single-flight table: use dates from the column header (they include the year)
    if is_single_flight and table_flight_start:
        flight_start = table_flight_start
        flight_end = table_flight_end

    # ── Detect duration from table data if not found in header ──
    # Look at "Length" column in data rows (e.g., ":30", ":15")
    if duration_seconds == 30:  # Still default, try to confirm from table
        for row_idx in range(data_start_row, min(data_start_row + 3, len(main_table))):
            row = main_table[row_idx]
            if not row:
                continue
            # Length column is at col_offset + 2 + 1 (after SpotType) if has_spot_type_col
            length_col = col_offset + 2 + 1 if has_spot_type_col else -1
            if has_spot_type_col and length_col < len(row) and row[length_col]:
                dur_match = re.search(r':(\d+)', str(row[length_col]))
                if dur_match:
                    duration_seconds = int(dur_match.group(1))
                    break

    # ═══════════════════════════════════════════════════════════════
    # PARSE DATA ROWS
    # ═══════════════════════════════════════════════════════════════

    parsed_lines: list[CharmaineLine] = []

    for row_idx in range(data_start_row, len(main_table)):
        row = main_table[row_idx]

        if not row:
            continue

        if is_single_flight:
            # ── Single-flight format ──
            # Col 0: "Language Daypart" combined (newlines normalized)
            # Col 1: Rate   Col 2 (week_start_col): Spot count for full date range
            lang_daypart_raw = (
                str(row[col_offset]).strip().replace('\n', ' ')
                if col_offset < len(row) and row[col_offset] else ""
            )
            lang_lower = lang_daypart_raw.lower()
            if not lang_daypart_raw or any(
                lang_lower.startswith(s)
                for s in ['total paid', 'total bonus', 'total units', 'language']
            ):
                continue

            # First word = language, rest = daypart
            parts = lang_daypart_raw.split(' ', 1)
            language = parts[0].title()
            daypart = parts[1].strip() if len(parts) > 1 else ""
            is_bonus = daypart.upper() == "ROS"

            rate = (
                parse_rate(str(row[col_offset + 1]))
                if col_offset + 1 < len(row) and row[col_offset + 1] else 0.0
            )
            spots = (
                parse_spots(str(row[week_start_col]))
                if week_start_col < len(row) and row[week_start_col] else 0
            )

            if spots == 0:
                continue

            # Amount: last cell containing '$'
            total_amount = 0.0
            for cell in reversed(row):
                if cell and '$' in str(cell):
                    total_amount = parse_amount(str(cell))
                    break

            parsed_lines.append(CharmaineLine(
                language=language,
                daypart=daypart,
                is_bonus=is_bonus,
                rate=rate,
                weekly_spots=[spots],
                total_spots=spots,
                total_amount=total_amount,
            ))

        else:
            # ── Standard multi-week format ──
            lang_cell = str(row[col_offset]).strip() if col_offset < len(row) and row[col_offset] else ""

            # Also check column before offset for "BONUS" marker
            bonus_marker = ""
            if col_offset > 0 and row[0]:
                bonus_marker = str(row[0]).strip().upper()

            # Skip summary/total rows
            lang_lower = lang_cell.lower()
            if lang_lower in ['total paid', 'total bonus', 'total units', 'total bonuses',
                              'total paid+bonuses', 'total units+bonuses',
                              'paid', 'bonuses',
                              'production', 'production ( talent hosting)']:
                continue
            if lang_lower.startswith('total airtime'):
                continue
            if not lang_cell and not bonus_marker:
                continue

            # Detect bonus from multiple signals
            daypart_col = col_offset + 1
            daypart = str(row[daypart_col]).strip() if daypart_col < len(row) and row[daypart_col] else ""

            is_bonus = (
                "ros bonus" in daypart.lower()
                or "bonus" in daypart.lower()
                or daypart.upper() == "ROS"
                or bonus_marker == "BONUS"
                or (has_spot_type_col and (col_offset + 2) < len(row)
                    and row[col_offset + 2] and "bonus" in str(row[col_offset + 2]).lower())
            )

            language = lang_cell
            if bonus_marker == "BONUS" and not lang_cell:
                continue  # Skip if no language info at all

            # Rate
            rate = 0.0
            if has_spot_type_col:
                rate_col = week_end_col + 1
                if rate_col < len(row) and row[rate_col]:
                    rate = parse_rate(str(row[rate_col]))
            else:
                rate_col = col_offset + 2
                if rate_col < len(row) and row[rate_col]:
                    rate = parse_rate(str(row[rate_col]))

            # Weekly spots
            weekly_spots: list[int] = []
            num_week_cols = len(week_columns) if week_columns else 0
            for i in range(week_start_col, week_start_col + num_week_cols):
                if i < len(row):
                    weekly_spots.append(parse_spots(str(row[i]) if row[i] else "0"))
                else:
                    weekly_spots.append(0)

            # Total spots (at week_end_col)
            total_spots = 0
            if week_end_col < len(row) and row[week_end_col]:
                total_spots = parse_spots(str(row[week_end_col]))

            # Total amount (after rate column)
            total_amount = 0.0
            amount_col = (week_end_col + 2) if has_spot_type_col else (week_end_col + 1)
            if amount_col < len(row) and row[amount_col]:
                total_amount = parse_amount(str(row[amount_col]))

            # Skip rows with no weekly spots (summary rows that slipped through)
            if all(s == 0 for s in weekly_spots) and total_spots == 0:
                continue

            parsed_lines.append(CharmaineLine(
                language=language,
                daypart=daypart,
                is_bonus=is_bonus,
                rate=rate,
                weekly_spots=weekly_spots,
                total_spots=total_spots,
                total_amount=total_amount,
            ))

    if not parsed_lines:
        return None

    # Derive flight dates from week columns when not in the PDF header
    if not flight_start or not flight_end:
        from datetime import datetime as _dt
        from datetime import timedelta as _td
        valid_cols = [w for w in week_columns if w.start_date]
        if valid_cols:
            if not flight_start:
                flight_start = valid_cols[0].start_date
            if not flight_end:
                last = _dt.strptime(valid_cols[-1].start_date, '%m/%d/%Y').date()
                flight_end = (last + _td(days=6)).strftime('%m/%d/%Y')

    return CharmaineOrder(
        advertiser=advertiser,
        contact=contact,
        email=email,
        campaign=campaign,
        station=station,
        languages=languages,
        market=market,
        duration_seconds=duration_seconds,
        flight_start=flight_start,
        flight_end=flight_end,
        week_columns=week_columns,
        lines=parsed_lines,
        pdf_path=pdf_path,
        year=year,
        is_single_flight=is_single_flight,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# TESTING / STANDALONE
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python charmaine_parser.py <pdf_path>")
        sys.exit(1)
    
    pdf_path = sys.argv[1]
    orders = parse_charmaine_pdf(pdf_path)
    
    for i, order in enumerate(orders):
        print(f"\n{'='*70}")
        print(f"ORDER {i+1}")
        print(f"{'='*70}")
        print(f"  Advertiser: {order.advertiser}")
        print(f"  Campaign:   {order.campaign}")
        print(f"  Contact:    {order.contact}")
        print(f"  Market:     {order.market}")
        print(f"  Duration:   :{order.duration_seconds}s")
        print(f"  Flight:     {order.flight_start} - {order.flight_end}")
        print(f"  Weeks:      {[wc.label for wc in order.week_columns]}")
        print(f"  Lines:      {len(order.lines)}")
        
        for j, line in enumerate(order.lines):
            spot_type = "BNS" if line.is_bonus else "PAID"
            print(f"\n  [{j+1}] {spot_type} {line.language}")
            print(f"      Daypart: {line.daypart}")
            print(f"      Rate: ${line.rate:.2f}")
            print(f"      Weekly: {line.weekly_spots}")
            print(f"      Total: {line.total_spots} spots, ${line.total_amount:.2f}")
