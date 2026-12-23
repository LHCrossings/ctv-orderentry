"""
H&L Partners Order Parser
Parses H&L Partners agency insertion order PDFs using Strata IO system.
Each estimate number represents a separate contract.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple



@dataclass
class HLLine:
    """Represents a single line item from H&L Partners order."""
    station: str
    days: str
    daypart: str  # RT or VE AV
    time: str
    program: str
    duration: int
    weekly_spots: List[int]  # Spots per week across the flight
    rate: float
    total_spots: int
    total_cost: float
    line_number: Optional[int] = None
    
    def is_bonus(self) -> bool:
        """Check if this is a bonus/value-added line."""
        return self.rate == 0.0


@dataclass
class HLEstimate:
    """Represents a single estimate (contract) from H&L Partners order."""
    estimate_number: str
    description: str  # e.g., "JAN26 Asian Cable"
    flight_start: str
    flight_end: str
    client: str
    buyer: str
    market: str
    lines: List[HLLine]
    rates_are_net: bool = False  # True when column header says "Net" instead of "Rate"/"Gross"
    # Brand Time Schedule orders only: the Monday of each week column, MM/DD/YYYY,
    # one per entry of every line's weekly_spots. The Strata reader leaves it None
    # (its weeks are counted from flight_start).
    week_start_dates: Optional[List[str]] = None
    order_number: str = ""
    revision: str = ""
    # Brand Time Schedule header codes, as printed (CLIENT TOYT Toyota / PRODUCT NCTD ...)
    client_code: str = ""
    advertiser: str = ""
    product_code: str = ""
    product: str = ""


def _ocr_page_hl(pdf_path: str, page_num: int) -> str:
    """
    OCR fallback for H&L PDFs that use custom font encoding.
    Renders at 2× zoom with 180° rotation correction, then OCRs.
    Returns empty string if OCR dependencies are unavailable.
    """
    try:
        import os
        import sys

        import fitz
        import pytesseract
        from PIL import Image
        if sys.platform == "win32":
            default = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
            if os.path.exists(default):
                pytesseract.pytesseract.tesseract_cmd = default
        doc = fitz.open(pdf_path)
        page = doc[page_num]
        mat = fitz.Matrix(2.0, 2.0).prerotate(90)
        pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()
        return pytesseract.image_to_string(img, config="--psm 6")
    except Exception:
        return ""


def parse_hl_pdf(pdf_path: str) -> List[HLEstimate]:
    """
    Parse H&L Partners PDF and extract all estimates.
    
    Args:
        pdf_path: Path to the H&L Partners PDF file
        
    Returns:
        List of HLEstimate objects, one per estimate number
    """
    import pdfplumber  # local: the test suite swaps the module in sys.modules

    estimates = []

    with pdfplumber.open(pdf_path) as pdf:
        # One order type, two documents: the Strata IO (below) and the Mediaocean
        # "Brand Time Schedule" H/L sends since the 2027 annual buy.
        if any(is_brand_time_schedule(pg.extract_text() or "") for pg in pdf.pages):
            return [parse_hl_brand_time_schedule(pdf_path)]

        current_estimate = None
        
        for page_num, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            # Some H&L PDFs use custom font encoding — pdfplumber returns (cid:...) garbage.
            # Fall back to OCR (PyMuPDF + tesseract) with 180° rotation correction.
            if "(cid:" in text or "Estimate:" not in text:
                ocr_text = _ocr_page_hl(pdf_path, page_num)
                if ocr_text and "Estimate:" in ocr_text:
                    text = ocr_text
            
            # Check if this is a new estimate page (has estimate number and table headers)
            # H&L uses "Estimate:" and "Line No" or "Daypart Program" headers
            if "Estimate:" in text and ("Daypart" in text and "Program" in text):
                # Skip summary pages (they have "Summary by Week" or "Summary by Market")
                if "Summary by" in text:
                    continue
                    
                # Extract estimate header information
                estimate_data = _extract_estimate_header(text)
                
                if estimate_data:
                    est_num = estimate_data['estimate']

                    # Check if this is a continuation page for an estimate we already started
                    # (header repeats on every page of a multi-page estimate)
                    existing = next(
                        (e for e in estimates if e.estimate_number == est_num),
                        current_estimate if current_estimate and current_estimate.estimate_number == est_num else None
                    )

                    if existing:
                        # Continuation page — just append new lines to the existing estimate
                        lines = _extract_lines_from_page(text)
                        if lines:
                            existing.lines.extend(lines)
                    else:
                        # Genuinely new estimate number
                        if current_estimate:
                            estimates.append(current_estimate)

                        current_estimate = HLEstimate(
                            estimate_number=est_num,
                            description=estimate_data['description'],
                            flight_start=estimate_data['flight_start'],
                            flight_end=estimate_data['flight_end'],
                            client=estimate_data['client'],
                            buyer=estimate_data['buyer'],
                            market=estimate_data['market'],
                            lines=[],
                            rates_are_net=estimate_data.get('rates_are_net', False),
                        )

                        lines = _extract_lines_from_page(text)
                        if lines:
                            current_estimate.lines.extend(lines)
                        elif not current_estimate.lines:
                            current_estimate = None
        
        # Don't forget the last estimate
        if current_estimate:
            estimates.append(current_estimate)
    
    return estimates


def _extract_estimate_header(text: str) -> Optional[Dict[str, str]]:
    """Extract header information from an estimate page."""
    header = {}
    
    # Extract estimate number
    estimate_match = re.search(r'Estimate:\s*(\d+)', text)
    if estimate_match:
        header['estimate'] = estimate_match.group(1)
    else:
        return None
    
    # Extract description
    desc_match = re.search(r'Description:\s*([^\n]+?)(?:\s+100\s+Webster|\s+Flight Start Date:|\n)', text)
    if desc_match:
        header['description'] = desc_match.group(1).strip()
    else:
        header['description'] = ''
    
    # Extract flight dates
    # H&L format: "Flight Start Date: 1/5/2026 03:00 AM"
    flight_start_match = re.search(r'Flight Start Date:\s*(\d{1,2}/\d{1,2}/\d{4})', text)
    flight_end_match = re.search(r'Flight End Date:\s*(\d{1,2}/\d{1,2}/\d{4})', text)
    
    if flight_start_match and flight_end_match:
        header['flight_start'] = flight_start_match.group(1)
        header['flight_end'] = flight_end_match.group(1)
    else:
        header['flight_start'] = 'Unknown'
        header['flight_end'] = 'Unknown'
    
    # Extract client
    client_match = re.search(r'Client:\s*([^\n]+?)(?:\s+Estimate:|\s+Vendor:)', text)
    if client_match:
        header['client'] = client_match.group(1).strip()
    else:
        header['client'] = 'Unknown'
    
    # Extract buyer
    buyer_match = re.search(r'Buyer:\s*([^\n]+?)(?:\s+Fax:|\n)', text)
    if buyer_match:
        header['buyer'] = buyer_match.group(1).strip()
    else:
        header['buyer'] = 'Unknown'
    
    # Extract market
    market_match = re.search(r'Market:\s*([^\n]+?)(?:\s+Flight End Date:|\n)', text)
    if market_match:
        header['market'] = market_match.group(1).strip()
    else:
        header['market'] = 'Unknown'

    # Detect net vs gross rates from column header
    # Gross orders say "Rate" or "Gross"; net orders say "Net" in the column header row
    # e.g. "No Program Code STN Net Wks Spots"
    header['rates_are_net'] = bool(re.search(r'\bNet\b', text) and not re.search(r'\bGross\b', text))

    return header


def _extract_lines_from_page(text: str) -> List[HLLine]:
    """Extract all line items from a page."""
    lines = []
    
    # Split text into lines
    text_lines = text.split('\n')
    
    # Find the start of the table - look for "CRTV-TV" as station marker
    table_start = None
    
    for i, line in enumerate(text_lines):
        # Look for standalone "CRTV-TV" line which marks table start
        if line.strip() == "CRTV-TV":
            table_start = i + 1  # Data starts on next line
            break
    
    if table_start is None:
        return lines
    
    # Parse each line entry
    i = table_start
    while i < len(text_lines):
        line = text_lines[i]
        
        # Stop at summary lines
        if 'Total Spots:' in line or 'Total GRP' in line or 'Disclaimer:' in line or 'Signature:' in line:
            break
        
        # Check if this is a data line (starts with line number followed by day pattern)
        if re.match(r'^\d+\s+[A-Z]', line):
            line_obj, next_idx = _parse_line_entry(text_lines, i)
            if line_obj:
                lines.append(line_obj)
                i = next_idx
            else:
                i += 1
        else:
            i += 1
    
    return lines


def _parse_line_entry(text_lines: List[str], start_index: int) -> Tuple[Optional[HLLine], int]:
    """
    Parse a single line entry from the text.
    H&L format: Line# Days Time Daypart $Rate Dur Week1 Week2... Total Rating
    Program name on next line.
    
    Example:
    "1 MTuWThF 1:00p- 2:00p EF $50.00 30 0 0 3 3 6 0.0"
    "HINDI NEWS/TALK $0.00"
    
    Args:
        text_lines: All text lines from the page
        start_index: Index of the line with data
        
    Returns:
        Tuple of (HLLine object or None, next index to continue parsing)
    """
    line = text_lines[start_index]
    
    try:
        parts = line.split()
        
        if len(parts) < 5:
            return None, start_index + 1
        
        # First part is line number
        line_number = parts[0]
        
        # Days: MTuWThF, SaSu, MTuWThFSaSu, etc.
        days = parts[1]
        
        # Time can be in parts[2] alone or split across parts[2] and parts[3]
        # Examples: "1:00p-" "2:00p" or "7:00p-" or "7:00p-8:00p"
        time_parts = []
        idx = 2
        
        # Collect time parts until we hit the daypart code (2 letters like EF, EN, PA, PT)
        while idx < len(parts) and not (len(parts[idx]) == 2 and parts[idx].isupper() and parts[idx].isalpha()):
            time_parts.append(parts[idx])
            idx += 1
        
        # Build time string from collected parts
        # The parts might be: ['7:00p-', 'Asian', '8:00p'] where we want '7:00p-8:00p'
        # Strategy: Find all time patterns and connect them
        time_patterns = []
        for part in time_parts:
            if re.match(r'\d+:\d+[ap]', part):
                time_patterns.append(part)
            elif part.endswith('-') and re.match(r'\d+:\d+[ap]-$', part):
                # Part is like "7:00p-"
                time_patterns.append(part)
        
        # Join time patterns
        if len(time_patterns) >= 2:
            # We have start and end
            start = time_patterns[0].rstrip('-')
            end = time_patterns[1]
            time_str = f"{start}-{end}"
        elif len(time_patterns) == 1:
            time_str = time_patterns[0]
        else:
            time_str = ''.join(time_parts)
        
        # Handle case where time wraps to next text line entirely
        if time_str.endswith('-'):
            # Check if the NEXT TEXT LINE starts with a time pattern
            next_line_idx = start_index + 1
            if next_line_idx < len(text_lines):
                next_line = text_lines[next_line_idx].strip()
                # Check if next line starts with a time (e.g., "9:00p EN $65.00..." or just "9:00p")
                time_continuation = re.match(r'^(\d+:\d+[ap])', next_line)
                if time_continuation:
                    # Complete the time
                    time_str += time_continuation.group(1)
                    print(f"        [DEBUG] Time wrapped to next line, completed: {time_str}")
        
        # Normalize time (ensure it has a dash)
        time_match = re.match(r'(\d+:\d+[ap])[-\s]*(\d+:\d+[ap])', time_str)
        if time_match:
            time = f"{time_match.group(1)}-{time_match.group(2)}"
        else:
            time = time_str
        
        # Daypart code (idx should now point to it)
        if idx >= len(parts):
            return None, start_index + 1
        daypart_code = parts[idx]
        idx += 1
        
        # Rate: $50.00
        if idx >= len(parts):
            return None, start_index + 1
        rate_str = parts[idx].replace('$', '').replace(',', '')
        rate = float(rate_str)
        idx += 1
        
        # Duration: 30
        if idx >= len(parts):
            return None, start_index + 1
        duration = int(parts[idx])
        idx += 1
        
        # Now comes weekly spots followed by total spots and rating
        # Weekly spots are integers, then total spots (integer), then rating (float with decimal)
        # Example: 0 0 3 3 6 0.0
        # The last value with decimal is the rating, second to last is total spots
        
        remaining_numbers = []
        while idx < len(parts):
            try:
                # Try to parse as number
                num_str = parts[idx].replace(',', '')
                num = float(num_str)
                remaining_numbers.append(num)
                idx += 1
            except ValueError:
                break
        
        if len(remaining_numbers) < 2:
            return None, start_index + 1
        
        # Last number is rating (has decimal), second to last is total spots
        rating = remaining_numbers[-1]
        total_spots = int(remaining_numbers[-2])
        
        # Everything else is weekly spots
        weekly_spots = [int(n) for n in remaining_numbers[:-2]]
        
        # Program name is on the NEXT line (or line after that if time wrapped)
        next_idx = start_index + 1
        program = "Unknown Program"
        
        if next_idx < len(text_lines):
            next_line = text_lines[next_idx].strip()
            
            # Check if this line is just a time fragment (e.g., "9:00p")
            # If so, skip it and get the program from the line after
            if re.match(r'^\d+:\d+[ap]$', next_line):
                # This is a time fragment, skip it
                next_idx += 1
                if next_idx < len(text_lines):
                    next_line = text_lines[next_idx].strip()
            
            # Remove trailing cost info (like "$0.00")
            clean_line = re.sub(r'\$[\d,]+\.?\d*$', '', next_line).strip()
            if clean_line and not re.match(r'^\d+\s+[A-Z]', clean_line):
                program = clean_line
                next_idx += 1
        
        # Calculate total cost
        total_cost = rate * total_spots
        
        # Station is always CRTV-TV for H&L
        station = "CRTV-TV"
        
        line_obj = HLLine(
            station=station,
            days=days,
            daypart=daypart_code,
            time=time,
            program=program,
            duration=duration,
            weekly_spots=weekly_spots,
            rate=rate,
            total_spots=total_spots,
            total_cost=total_cost,
            line_number=int(line_number) if line_number.isdigit() else None,
        )
        
        return line_obj, next_idx
        
    except (IndexError, ValueError) as e:
        print(f"Error parsing line at index {start_index}: {e}")
        print(f"Line content: {line}")
        return None, start_index + 1


def format_time_for_description(time: str) -> str:
    """
    Format time for line description.
    Input: "6:00a- 7:00a" or "8:00a-10:00a"
    Output: "6-7a" or "8-10a"
    """
    # Remove spaces
    time = time.replace(' ', '')
    
    # Extract start and end
    match = re.match(r'(\d+):00([ap])-(\d+):00([ap])', time)
    if match:
        start_hour = match.group(1)
        start_period = match.group(2)
        end_hour = match.group(3)
        end_period = match.group(4)
        
        # Format: 6-7a or 7p-12a
        if start_period == end_period:
            return f"{start_hour}-{end_hour}{start_period}"
        else:
            return f"{start_hour}{start_period}-{end_hour}{end_period}"
    
    return time


def convert_hl_days_to_etere(hl_days: str) -> str:
    """
    Convert H&L day format to Etere format.

    Delegates to day_utils.to_etere which tokenizes greedily and
    handles any combination without a hardcoded lookup table.

    Examples:
        "MTuWThF"    → "M-F"
        "WThF"       → "W-F"
        "SaSu"       → "Sa-Su"
        "MTuWThFSaSu" → "M-Su"
    """
    from browser_automation.day_utils import to_etere
    return to_etere(hl_days)


# ═══════════════════════════════════════════════════════════════════════════════
# LANGUAGE UTILITIES - imported from universal language_utils
# ═══════════════════════════════════════════════════════════════════════════════
#
# extract_language_from_program() → use language_utils.extract_language_from_program()
# get_language_block_prefix()     → use language_utils.get_language_block_prefixes()
#
# These were removed from this file to avoid duplication.
# Import from browser_automation.language_utils instead.
# ═══════════════════════════════════════════════════════════════════════════════

from browser_automation.language_utils import (
    extract_language_from_program,
)


def analyze_weekly_distribution(weekly_spots: List[int], flight_start: str, flight_end: str) -> List[Dict]:
    """
    Analyze weekly distribution and determine if lines need splitting.
    
    UNIVERSAL RULES:
    - **SKIP weeks with 0 spots entirely** - do not create lines for them
    - Split on gaps (weeks with 0 spots)
    - Split when spot counts change (e.g., [5,5,7] becomes two ranges: [5,5] and [7])
    - Only combine consecutive weeks with IDENTICAL spot counts
    - Always cap calculated end dates at contract/flight end date
    
    Args:
        weekly_spots: List of spots per week (e.g., [0, 0, 3, 3])
        flight_start: Flight start date (MM/DD/YYYY)
        flight_end: Flight end date (MM/DD/YYYY)
        
    Returns:
        List of dicts with {start_date, end_date, spots, spots_per_week, num_weeks}
        Empty list if all weeks have 0 spots
        
    Example:
        weekly_spots = [0, 0, 3, 3]
        flight_start = "1/5/2026"
        flight_end = "2/1/2026"
        
        Returns: [{'start_date': '1/19/2026', 'end_date': '2/1/2026', 
                   'spots': 6, 'spots_per_week': 3, 'num_weeks': 2}]
        
        Result: Only ONE line created in Etere (weeks 1/5 and 1/12 skipped)
    """
    from datetime import datetime, timedelta
    
    # Parse dates
    start_date = datetime.strptime(flight_start, "%m/%d/%Y")
    flight_end_dt = datetime.strptime(flight_end, "%m/%d/%Y")
    
    # Find consecutive week ranges with IDENTICAL spot counts
    ranges = []
    current_range_start = None
    current_range_spots_per_week = None
    current_range_week_count = 0
    current_week_date = start_date
    
    for week_idx, spots in enumerate(weekly_spots):
        if spots > 0:
            if current_range_start is None:
                # Start new range
                current_range_start = current_week_date
                current_range_spots_per_week = spots
                current_range_week_count = 1
            elif spots == current_range_spots_per_week:
                # Same spot count - continue range
                current_range_week_count += 1
            else:
                # Different spot count - end current range and start new one
                range_end = current_week_date - timedelta(days=1)
                
                # Cap at flight end date
                if range_end > flight_end_dt:
                    range_end = flight_end_dt
                
                ranges.append({
                    'start_date': current_range_start.strftime("%m/%d/%Y"),
                    'end_date': range_end.strftime("%m/%d/%Y"),
                    'spots': current_range_spots_per_week * current_range_week_count,
                    'spots_per_week': current_range_spots_per_week,
                    'num_weeks': current_range_week_count
                })
                
                # Start new range with different spot count
                current_range_start = current_week_date
                current_range_spots_per_week = spots
                current_range_week_count = 1
        else:
            # Gap (0 spots)
            if current_range_start is not None:
                # End current range
                range_end = current_week_date - timedelta(days=1)
                
                # Cap at flight end date
                if range_end > flight_end_dt:
                    range_end = flight_end_dt
                
                ranges.append({
                    'start_date': current_range_start.strftime("%m/%d/%Y"),
                    'end_date': range_end.strftime("%m/%d/%Y"),
                    'spots': current_range_spots_per_week * current_range_week_count,
                    'spots_per_week': current_range_spots_per_week,
                    'num_weeks': current_range_week_count
                })
                
                current_range_start = None
                current_range_spots_per_week = None
                current_range_week_count = 0
        
        # Move to next week
        current_week_date += timedelta(days=7)
    
    # Don't forget the last range
    if current_range_start is not None:
        # The range ends with its last counted WEEK, capped at the flight end. A flight
        # header can run a week past the last week column (H/L 13938: columns end 11/23,
        # flight ends 12/6), and that tail week carries no spots (Lee 11/30).
        range_end = min(current_week_date - timedelta(days=1), flight_end_dt)
        ranges.append({
            'start_date': current_range_start.strftime("%m/%d/%Y"),
            'end_date': range_end.strftime("%m/%d/%Y"),
            'spots': current_range_spots_per_week * current_range_week_count,
            'spots_per_week': current_range_spots_per_week,
            'num_weeks': current_range_week_count
        })
    
    return ranges


# ─── Brand Time Schedule (Mediaocean) reader ─────────────────────────────────
#
# Read by word position and mapped by HEADER LABEL. A week with no spots prints
# nothing, so a "5" belongs to a week only by its x position under the day-number
# header. The sheet is its own oracle: every line's week cells must add up to its
# TOT, and the lines must add up to the "<station> TOT" row, or the reader refuses.

_BTS_LABELS = ["LINE#", "DAY(S)", "TIME", "PROGRAM", "SIZE", "DP"]
_BTS_DAY_TOKENS = {
    "M": 0, "MO": 0, "MON": 0,
    "TU": 1, "TUE": 1, "TUES": 1,
    "W": 2, "WE": 2, "WED": 2,
    "TH": 3, "THU": 3, "THUR": 3, "THURS": 3,
    "F": 4, "FR": 4, "FRI": 4,
    "SA": 5, "SAT": 5,
    "SU": 6, "SUN": 6,
}
_BTS_DAY_OUT = ["M", "Tu", "W", "Th", "F", "Sa", "Su"]
# Market label on the sheet -> the name hl_automation's market table knows.
_BTS_MARKETS = [("SACRAMENTO", "SACRAMENTO"), ("SAN FRANCISCO", "SAN FRANCISCO")]


def is_brand_time_schedule(text: str) -> bool:
    """True for a page of the Mediaocean 'Brand Time Schedule' layout."""
    return "Brand Time Schedule" in text and "PERIOD FROM" in text


def _bts_days(raw: str, where: str) -> str:
    """'M-F' -> 'MTuWThF', 'TU-SU' -> 'TuWThFSaSu', 'SAT' -> 'Sa', 'M,W,F' -> 'MWF'.

    The result is the Strata reader's spelling, which convert_hl_days_to_etere
    reads. The sheet's own 'TU-F' must not reach it: uppercase 'TU' reads as T+Su.
    """
    picked = set()
    for part in re.split(r"[,/]", (raw or "").strip().upper()):
        ends = part.split("-")
        if len(ends) > 2 or any(e not in _BTS_DAY_TOKENS for e in ends):
            raise ValueError(f"H/L Brand Time Schedule {where}: cannot read day pattern {raw!r}.")
        a, b = _BTS_DAY_TOKENS[ends[0]], _BTS_DAY_TOKENS[ends[-1]]
        d = a
        while True:
            picked.add(d)
            if d == b:
                break
            d = (d + 1) % 7
    return "".join(_BTS_DAY_OUT[d] for d in sorted(picked))


def _bts_time(raw: str, where: str) -> str:
    """'1-2P' -> '1:00p-2:00p', '630-7P' -> '6:30p-7:00p', '9P-12A' -> '9:00p-12:00a'.

    A start with no A/P takes the end's, unless that would run backwards
    ('11-1P' is 11a-1p, '9-12A' is 9p-12a). An unreadable window raises: the
    time decides where the spots air, so it is never defaulted.
    """
    m = re.fullmatch(
        r"(\d{1,2}?)(\d{2})?([APNM])?-(\d{1,2}?)(\d{2})?([APNM])", (raw or "").strip().upper()
    )
    if not m:
        raise ValueError(f"H/L Brand Time Schedule {where}: cannot read time {raw!r}.")
    sh, sm, smer, eh, em, emer = m.groups()
    sh, eh = int(sh), int(eh)
    if not (1 <= sh <= 12 and 1 <= eh <= 12 and int(sm or 0) < 60 and int(em or 0) < 60):
        raise ValueError(f"H/L Brand Time Schedule {where}: cannot read time {raw!r}.")
    mer = {"A": "a", "P": "p", "N": "p", "M": "a"}  # N = noon, M = midnight
    end = mer[emer]
    if smer:
        start = mer[smer]
    else:
        other = "a" if end == "p" else "p"
        s12, e12 = sh % 12, eh % 12
        em_i, sm_i = int(em or 0), int(sm or 0)
        backwards = (s12, sm_i) >= (e12, em_i)
        start = other if backwards else end
    return f"{sh}:{sm or '00'}{start}-{eh}:{em or '00'}{end}"


def parse_hl_brand_time_schedule(pdf_path: str) -> HLEstimate:
    """Parse an H/L 'Brand Time Schedule' insertion order into one HLEstimate."""
    from datetime import date, timedelta
    from decimal import Decimal

    import pdfplumber

    from browser_automation.parsers.crispin_parser import (
        _CHARGE_RE,
        _COL_TOL,
        _MONTHS,
        _centre,
        _cluster_rows,
        _pdf_money,
        _pdf_num,
    )

    tag = "H/L Brand Time Schedule"
    pad = 3.0  # a value sits at, or a hair right of, its header label's x0

    with pdfplumber.open(pdf_path) as pdf:
        pages = [(_cluster_rows(pg.extract_words()), pg.extract_text() or "") for pg in pdf.pages]
    all_text = "\n".join(t for _, t in pages)

    # ── Header: one labelled field at a time ─────────────────────────────────
    def period(label: str) -> date:
        m = re.search(label + r"\s+([A-Z]{3})(\d{1,2})/(\d{2})", all_text)
        if not m or m.group(1) not in _MONTHS:
            raise ValueError(f"{tag}: no readable PERIOD FROM ... TO ... line.")
        return date(2000 + int(m.group(3)), _MONTHS[m.group(1)], int(m.group(2)))

    flight_start = period(r"PERIOD FROM")
    flight_end = period(r"PERIOD FROM\s+\S+\s+TO")
    if flight_end < flight_start:
        raise ValueError(f"{tag}: period ends {flight_end} before it starts {flight_start}.")

    m = re.search(r"Brand Time Schedule\s*-\s*(\S+)", all_text)
    station_code = m.group(1).strip() if m else ""

    m = re.search(r"^ESTIMATE\s+(\S+)[ \t]*(.*)$", all_text, re.MULTILINE)
    if not m:
        raise ValueError(f"{tag}: no ESTIMATE line.")
    # Leading zeros dropped, as the Daviselen reader does ('0040' -> '40', Lee 12/23).
    estimate_number = m.group(1).strip().lstrip("0") or "0"
    estimate_detail = m.group(2).strip()

    m = re.search(r"^PRODUCT\s+(\S+)[ \t]+(.+?)\s*$", all_text, re.MULTILINE)
    product_code, product_name = (m.group(1).strip(), m.group(2).strip()) if m else ("", "")
    m = re.search(r"^CLIENT\s+(\S+)[ \t]+(.+?)\s*(?:Market\b|$)", all_text, re.MULTILINE)
    client_code, client_name = (m.group(1).strip(), m.group(2).strip()) if m else ("", "")

    m = re.search(r"\bMarket\s+(.+?)(?:\s+RTG\b|$)", all_text, re.MULTILINE)
    market_label = m.group(1).strip() if m else ""
    market = next((out for key, out in _BTS_MARKETS if key in market_label.upper()), "")
    if not market:
        raise ValueError(
            f"{tag}: unrecognised market {market_label!r}. Add it to _BTS_MARKETS; "
            f"the market is never defaulted."
        )

    m = re.search(r"REVISION:\s*(\S+)", all_text)
    revision = m.group(1).strip() if m else ""
    m = re.search(r"Order#?\s*(\d+)", all_text)
    order_number = (m.group(1).lstrip("0") or "0") if m else ""

    # ── Column bands, from the first 'LINE# DAY(S) ...' header row ───────────
    bands: Dict[str, Tuple[float, float]] = {}
    tot_x0 = grid_x_min = 0.0
    for rows, _ in pages:
        for _top, words in rows:
            xs = {}
            for w in words:
                if w["text"] in _BTS_LABELS + ["TOT"]:
                    xs.setdefault(w["text"], w)
            if "LINE#" not in xs or "DAY(S)" not in xs:
                continue
            missing = [lb for lb in _BTS_LABELS + ["TOT"] if lb not in xs]
            if missing:
                raise ValueError(
                    f"{tag}: schedule header is missing column(s) {missing}. The layout "
                    f"changed; refusing to guess by position."
                )
            tot_x0 = xs["TOT"]["x0"]
            grid_x_min = xs["DP"]["x1"] + 1.0
            edges = [(lb, xs[lb]["x0"]) for lb in _BTS_LABELS]
            for i, (lb, x) in enumerate(edges):
                nxt = edges[i + 1][1] if i + 1 < len(edges) else grid_x_min + pad
                bands[lb] = (x - pad, nxt - pad)
            break
        if bands:
            break
    if not bands:
        raise ValueError(f"{tag}: no 'LINE# DAY(S) ...' schedule header found.")

    def band(words: List[dict], label: str) -> str:
        lo, hi = bands[label]
        return " ".join(w["text"] for w in words if lo <= w["x0"] < hi).strip()

    def in_grid(w: dict) -> bool:
        return w["x0"] >= grid_x_min and w["x0"] < tot_x0 - _COL_TOL

    def week_date(month: int, day: int, where: str) -> date:
        """The year comes from the order's period, not from the cell."""
        for year in (flight_start.year - 1, flight_start.year, flight_end.year):
            try:
                d = date(year, month, day)
            except ValueError:
                continue
            if flight_start - timedelta(days=6) <= d <= flight_end:
                return d
        raise ValueError(
            f"{tag} {where}: week column {month}/{day} is outside the period "
            f"{flight_start} to {flight_end}."
        )

    def cells(words: List[dict], weeks: List[Tuple[float, date]]) -> Dict[date, int]:
        out = {d: 0 for _, d in weeks}
        for w in words:
            if not in_grid(w):
                continue
            val = _pdf_num(w["text"])
            if val is None or val != val.to_integral_value():
                continue
            near = min(weeks, key=lambda c: abs(_centre(w) - c[0]))
            if abs(_centre(w) - near[0]) > _COL_TOL:
                raise ValueError(
                    f"{tag}: the number {w['text']!r} at x={w['x0']:.0f} sits under no "
                    f"week column."
                )
            out[near[1]] = int(val)
        return out

    def tail(words: List[dict]):
        """(TOT, money, net?) from the two right-hand columns."""
        spots = money = None
        is_net = False
        for w in words:
            if w["x0"] < tot_x0 - _COL_TOL:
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

    # ── Walk every page: week-column headers, lines, station totals ──────────
    weeks: Optional[List[Tuple[float, date]]] = None  # the header in force
    grid: Dict[int, dict] = {}
    totals: List[dict] = []

    for pi, (rows, _) in enumerate(pages):
        pending_months: Optional[List[dict]] = None
        for top, words in rows:
            where = f"p{pi + 1}"
            gridw = [w for w in words if in_grid(w)]

            # month row of a week-column header ('JAN JAN JAN JAN FEB')
            if gridw and all(w["text"].upper() in _MONTHS for w in gridw):
                pending_months = gridw
                continue

            # day-number row: pairs 1:1 with the month row above it
            if pending_months is not None:
                nums = [w for w in gridw if re.fullmatch(r"\d{1,2}", w["text"])]
                months, pending_months = pending_months, None
                if len(nums) != len(months):
                    raise ValueError(
                        f"{tag} {where}: {len(months)} month headers but {len(nums)} day "
                        f"numbers; cannot align the week grid."
                    )
                weeks = []
                for mo_w, dy_w in zip(months, nums):
                    if abs(_centre(mo_w) - _centre(dy_w)) > _COL_TOL:
                        raise ValueError(f"{tag} {where}: month and day headers do not line up.")
                    weeks.append(
                        (
                            _centre(dy_w),
                            week_date(_MONTHS[mo_w["text"].upper()], int(dy_w["text"]), where),
                        )
                    )
                for a, b in zip(weeks, weeks[1:]):
                    if (b[1] - a[1]).days != 7:
                        raise ValueError(
                            f"{tag} {where}: week columns {a[1]} and {b[1]} are not 7 days apart."
                        )
                continue

            prog = band(words, "PROGRAM")

            # '<station> TOT' row: the sheet's own totals
            if station_code and prog.split()[:2] == [station_code, "TOT"]:
                if weeks is None:
                    raise ValueError(f"{tag} {where}: a totals row has no week header above it.")
                spots, money, _net = tail(words)
                totals.append({"cells": cells(words, weeks), "spots": spots, "money": money})
                continue

            line_no = band(words, "LINE#")
            if not re.fullmatch(r"\d{1,4}", line_no):
                continue
            where = f"line {line_no}"
            if weeks is None:
                raise ValueError(f"{tag} {where}: no week-column header above this line.")
            spots, money, is_net = tail(words)
            if spots is None or money is None:
                raise ValueError(
                    f"{tag} {where}: cannot read the TOT / COST columns "
                    f"(spots={spots}, cost={money})."
                )
            size = band(words, "SIZE")
            sm = re.fullmatch(r"(\d*):(\d{2})", size)
            if not sm:
                raise ValueError(f"{tag} {where}: cannot read the spot length {size!r}.")
            rec = {
                "days": _bts_days(band(words, "DAY(S)"), where),
                "time": _bts_time(band(words, "TIME"), where),
                "program": prog,
                "duration": int(sm.group(1) or 0) * 60 + int(sm.group(2)),
                "dp": band(words, "DP"),
                "rate": money,
                "is_net": is_net,
                "tot": spots,
                "cells": cells(words, weeks),
            }
            got = sum(rec["cells"].values())
            if got != spots:
                raise ValueError(
                    f"{tag} {where} ({prog}): the week columns add up to {got} but the "
                    f"line's TOT says {spots}. A cell was misread; refusing to enter."
                )
            n = int(line_no)
            if n not in grid:
                grid[n] = rec
                continue
            # the same line under a later block of week columns (a long flight)
            prev = grid[n]
            for key in ("days", "time", "program", "duration", "rate", "is_net"):
                if prev[key] != rec[key]:
                    raise ValueError(
                        f"{tag} {where}: {key} differs between week-column blocks "
                        f"({prev[key]!r} / {rec[key]!r})."
                    )
            for d, v in rec["cells"].items():
                if prev["cells"].get(d) and v and prev["cells"][d] != v:
                    raise ValueError(f"{tag} {where}: week {d} read twice with different counts.")
                prev["cells"][d] = max(prev["cells"].get(d, 0), v)
            prev["tot"] += spots

    if not grid:
        raise ValueError(f"{tag}: no schedule lines found.")

    # ── Net or gross: Mediaocean marks net money 'N120.00' ───────────────────
    net = {n for n, r in grid.items() if r["is_net"]}
    if net and len(net) != len(grid):
        raise ValueError(f"{tag}: lines {sorted(net)} print NET money and the others gross.")
    rates_are_net = bool(net)

    # ── Reconcile against the sheet's own totals ─────────────────────────────
    if not totals:
        raise ValueError(f"{tag}: no '{station_code} TOT' row to reconcile against.")
    for t in totals:
        for d, want in t["cells"].items():
            got = sum(r["cells"].get(d, 0) for r in grid.values())
            if got != want:
                raise ValueError(
                    f"{tag}: week of {d} adds up to {got} across the lines but the "
                    f"'{station_code} TOT' row says {want}."
                )
    got_spots = sum(r["tot"] for r in grid.values())
    got_money = sum(r["rate"] * r["tot"] for r in grid.values())
    want_spots = {sum(t["spots"] or 0 for t in totals), totals[-1]["spots"]}
    if got_spots not in want_spots:
        raise ValueError(
            f"{tag}: {got_spots} spots read but '{station_code} TOT' says "
            f"{totals[-1]['spots']}. A line was dropped; refusing to enter."
        )
    if not rates_are_net:  # a net sheet totals in gross; the spot check covers it
        want_money = {sum(t["money"] or Decimal(0) for t in totals), totals[-1]["money"]}
        if not any(w is not None and abs(got_money - w) <= Decimal("0.01") for w in want_money):
            raise ValueError(
                f"{tag}: the lines total ${got_money} but '{station_code} TOT' says "
                f"${totals[-1]['money']}; refusing to enter."
            )

    # ── One contiguous run of weeks for every line ───────────────────────────
    all_weeks = sorted({d for r in grid.values() for d in r["cells"]})
    for a, b in zip(all_weeks, all_weeks[1:]):
        if (b - a).days != 7:
            raise ValueError(f"{tag}: week columns {a} and {b} are not 7 days apart.")

    def us(d: date) -> str:
        return f"{d.month}/{d.day}/{d.year}"

    lines: List[HLLine] = []
    for n in sorted(grid):
        r = grid[n]
        language = extract_language_from_program(r["program"])
        if language == "Unknown" and _CHARGE_RE.search(r["program"]):
            raise ValueError(
                f"{tag} line {n}: {r['program']!r} names a cost, not a program. A "
                f"non-airtime charge is not entered as an airtime line; enter it by hand."
            )
        lines.append(
            HLLine(
                station=station_code or "CRTV",
                days=r["days"],
                daypart=r["dp"],
                time=r["time"],
                program=r["program"],
                duration=r["duration"],
                weekly_spots=[r["cells"].get(d, 0) for d in all_weeks],
                rate=float(r["rate"]),
                total_spots=r["tot"],
                total_cost=float(r["rate"] * r["tot"]),
                line_number=n,
            )
        )

    description = estimate_detail
    if revision and revision.upper() != "ORIGINAL":
        description = f"{estimate_detail} Revision {revision}".strip()

    return HLEstimate(
        estimate_number=estimate_number,
        description=description,
        flight_start=us(flight_start),
        flight_end=us(flight_end),
        client=product_name or client_name or "Unknown",
        buyer="Unknown",
        market=market,
        lines=lines,
        rates_are_net=rates_are_net,
        week_start_dates=[us(d) for d in all_weeks],
        order_number=order_number,
        revision=revision,
        client_code=client_code,
        advertiser=client_name,
        product_code=product_code,
        product=product_name,
    )


def default_customer_ref(est: HLEstimate) -> str:
    """Customer Order Ref. A Mediaocean order reads 'Est 40, Order 545', the
    same as Daviselen and Intertrend; a Strata order keeps the estimate number."""
    if est.order_number:
        return f"Est {est.estimate_number}, Order {est.order_number}"
    return est.estimate_number


def default_notes(est: HLEstimate) -> str:
    """Contract note. A Mediaocean order carries the Daviselen block:

        Order 545
        CLIENT TOYT Toyota
        PRODUCT NCTD Nor Cal Toyota Dealers Ad Assn
        ESTIMATE 40 27_TOY_JAN_TRAF_AM_T
        CPE: TOYT/NCTD/40

    A Strata order keeps its description (empty when it has none).
    """
    if not est.order_number:
        return est.description
    out = [f"Order {est.order_number}"]
    out.append(" ".join(x for x in ("CLIENT", est.client_code, est.advertiser) if x))
    out.append(" ".join(x for x in ("PRODUCT", est.product_code, est.product) if x))
    out.append(" ".join(x for x in ("ESTIMATE", est.estimate_number, est.description) if x))
    if est.client_code and est.product_code and est.estimate_number:
        out.append(f"CPE: {est.client_code}/{est.product_code}/{est.estimate_number}")
    return "\n".join(out)


if __name__ == '__main__':
    # Test the parser
    import sys
    
    if len(sys.argv) > 1:
        pdf_path = sys.argv[1]
    else:
        pdf_path = '/mnt/user-data/uploads/hl_sample.pdf'
    
    print(f"Parsing H&L Partners PDF: {pdf_path}\n")
    
    try:
        estimates = parse_hl_pdf(pdf_path)
        
        print(f"Found {len(estimates)} estimates:\n")
        
        for est in estimates:
            print(f"Estimate {est.estimate_number}: {est.description}")
            print(f"  Flight: {est.flight_start} - {est.flight_end}")
            print(f"  Market: {est.market}")
            print(f"  Client: {est.client}")
            print(f"  Buyer: {est.buyer}")
            print(f"  Lines: {len(est.lines)}")
            
            for i, line in enumerate(est.lines, 1):
                bonus = " [BONUS]" if line.is_bonus() else ""
                lang = extract_language_from_program(line.program)
                time_fmt = format_time_for_description(line.time)
                print(f"    {i}. {line.days} {time_fmt} {lang} - {line.program}{bonus}")
                print(f"       Rate: ${line.rate}, Total: {line.total_spots} spots")
                print(f"       Weekly: {line.weekly_spots}")
            
            print()
    
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
