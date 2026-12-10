"""
TCAA Order Parser
Parses TCAA (The Asian Channel) annual buy PDFs for Seattle market.
Each estimate number represents a separate contract.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pdfplumber


@dataclass
class TCAALine:
    """Represents a single line item from TCAA order."""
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
    
    def is_bonus(self) -> bool:
        """Check if this is a bonus/value-added line."""
        return self.rate == 0.0


@dataclass
class TCAAEstimate:
    """Represents a single estimate (contract) from TCAA order."""
    estimate_number: str
    description: str  # e.g., "JAN26 Asian Cable"
    flight_start: str
    flight_end: str
    client: str
    buyer: str
    market: str
    lines: List[TCAALine]
    # First day of each week COLUMN (MM/DD/YYYY), one per weekly_spots cell. The lines are
    # booked on these dates; the flight dates are only the boundaries (Lee 12/10/2026).
    week_start_dates: List[str] = field(default_factory=list)


def parse_tcaa_pdf(pdf_path: str) -> List[TCAAEstimate]:
    """
    Parse TCAA PDF and extract all estimates.
    
    Args:
        pdf_path: Path to the TCAA PDF file
        
    Returns:
        List of TCAAEstimate objects, one per estimate number
    """
    estimates = []
    
    with pdfplumber.open(pdf_path) as pdf:
        current_estimate = None
        
        for page_num, page in enumerate(pdf.pages):
            text = page.extract_text()
            
            # Check if this is a new estimate page (not a summary page)
            if "Estimate:" in text and "# of SPOTS PER WEEK" in text:
                # Extract estimate header information
                estimate_data = _extract_estimate_header(text)
                
                if estimate_data:
                    # If we were building an estimate, save it
                    if current_estimate:
                        estimates.append(current_estimate)
                    
                    # Start new estimate
                    current_estimate = TCAAEstimate(
                        estimate_number=estimate_data['estimate'],
                        description=estimate_data['description'],
                        flight_start=estimate_data['flight_start'],
                        flight_end=estimate_data['flight_end'],
                        client=estimate_data['client'],
                        buyer=estimate_data['buyer'],
                        market=estimate_data['market'],
                        lines=[]
                    )
                    
                    # Extract lines from this page
                    try:
                        lines = _extract_lines_from_page(text)
                    except TCAAParseError as exc:
                        raise TCAAParseError(
                            f"estimate {estimate_data['estimate']} (page {page_num + 1}): {exc}"
                        ) from exc
                    current_estimate.lines.extend(lines)
                    current_estimate.week_start_dates = _extract_week_starts(
                        text, estimate_data['flight_start'], estimate_data['flight_end']
                    )
                    for ln in lines:
                        if len(ln.weekly_spots) != len(current_estimate.week_start_dates):
                            raise TCAAParseError(
                                f"estimate {estimate_data['estimate']}: a line has "
                                f"{len(ln.weekly_spots)} week cells, the grid has "
                                f"{len(current_estimate.week_start_dates)} week columns"
                            )
        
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
    desc_match = re.search(r'Description:\s*(.+?)(?:\s+Product:|$)', text)
    if desc_match:
        header['description'] = desc_match.group(1).strip()
    
    # Extract flight dates
    flight_match = re.search(r'Flight Date:\s*(\d{1,2}/\d{1,2}/\d{4})-(\d{1,2}/\d{1,2}/\d{4})', text)
    if flight_match:
        header['flight_start'] = flight_match.group(1)
        header['flight_end'] = flight_match.group(2)
    
    # Extract client
    client_match = re.search(r'Client:\s*([^\n]+)', text)
    if client_match:
        header['client'] = client_match.group(1).strip()
    
    # Extract buyer
    buyer_match = re.search(r'Buyer:\s*([^\n]+)', text)
    if buyer_match:
        header['buyer'] = buyer_match.group(1).strip()
    
    # Extract market
    market_match = re.search(r'Market:\s*([^\n]+)', text)
    if market_match:
        header['market'] = market_match.group(1).strip()
    
    return header


class TCAAParseError(ValueError):
    """The grid could not be read, or it does not add up to its own totals."""


_TIME_RE = re.compile(r'(\d+:\d+[ap])-?\s*(\d+:\d+[ap])')
_WEEK_RE = re.compile(r'^\d{1,2}/\d{1,2}$')
_NUM_RE = re.compile(r'^[\d,]+\.?\d*$')
# The Program column starts on the data row with the station's own name; the show's
# name follows it (2027: "CRTV Chinese") and/or sits on the lines below (2026: "CRTV-TV").
_STATION_WORDS = ('CRTV-TV', 'CRTV')


def _is_grid_header(line: str) -> bool:
    """The column header row, by its labels. 2026: 'Station Day DP Time Program RTG Dur …';
    2027 adds 'Affil' and names the audience column 'IMP(000)'. Any added column is a no-op."""
    words = line.split()
    return bool(words) and words[0] == 'Station' and 'Program' in words and 'Dur' in words


def _extract_week_starts(text: str, flight_start: str, flight_end: str) -> List[str]:
    """First day of every week column, as MM/DD/YYYY.

    The grid prints each week as two dates: the first day on the row ABOVE the column
    header and the last day on the header row itself:

        25-54 10/5 10/12 10/19 Total STN Gross
        Station Day DP Time Program RTG Dur 10/11 10/18 10/25 Spots Cost CPP

    The columns are the order: a flight of 9/28-10/25 with these three columns is three
    weeks from 10/5, not four from 9/28. The dates carry no year; the first column takes
    the flight start's year (the next year when that lands more than a week before the
    flight) and a column that reads earlier than the one before it is in the next year.
    Every week must be 7 days, later than the one before, and inside the flight.
    """
    from datetime import datetime, timedelta

    text_lines = text.split('\n')
    header_idx = next((i for i, ln in enumerate(text_lines) if _is_grid_header(ln)), None)
    if not header_idx:
        raise TCAAParseError("the spots grid has no column header row this parser knows")
    ends = [w for w in text_lines[header_idx].split() if _WEEK_RE.match(w)]
    starts = [w for w in text_lines[header_idx - 1].split() if _WEEK_RE.match(w)]
    if not ends or len(starts) != len(ends):
        raise TCAAParseError(
            f"the week columns have {len(starts)} first days and {len(ends)} last days"
        )

    flight_lo = datetime.strptime(flight_start, '%m/%d/%Y')
    flight_hi = datetime.strptime(flight_end, '%m/%d/%Y')

    def dated(md: str, not_before: datetime) -> datetime:
        month, day = (int(x) for x in md.split('/'))
        d = datetime(not_before.year, month, day)
        return d if d >= not_before else datetime(not_before.year + 1, month, day)

    out, previous = [], flight_lo - timedelta(days=6)
    for start_md, end_md in zip(starts, ends):
        start = dated(start_md, previous)
        end = dated(end_md, start)
        if (end - start).days != 6:
            raise TCAAParseError(f"week column {start_md}-{end_md} is not 7 days")
        if start < flight_lo or end > flight_hi:
            raise TCAAParseError(
                f"week column {start_md}-{end_md} is outside the flight {flight_start}-{flight_end}"
            )
        out.append(start.strftime('%m/%d/%Y'))
        previous = start + timedelta(days=1)
    return out


def _extract_lines_from_page(text: str) -> List[TCAALine]:
    """Extract all line items from a grid page and check them against the page's own
    'Station Total' row. Raises TCAAParseError when the grid cannot be read or does not
    add up: an estimate is never returned short or empty."""
    lines = []
    text_lines = text.split('\n')

    table_start = None
    week_columns = []
    for i, line in enumerate(text_lines):
        if _is_grid_header(line):
            table_start = i + 1
            week_columns = [part for part in line.split() if _WEEK_RE.match(part)]
            break

    if table_start is None or not week_columns:
        raise TCAAParseError("the spots grid has no column header row this parser knows")

    station_total = None
    i = table_start
    while i < len(text_lines):
        line = text_lines[i]

        if 'Station Total:' in line or 'SCHEDULE TOTALS' in line:
            m = re.search(r'Station Total:\s*[\d.,]+\s+([\d,]+)\s+\$([\d,]+\.\d{2})', line)
            if m:
                station_total = (int(m.group(1).replace(',', '')), float(m.group(2).replace(',', '')))
            break

        if line.startswith('CRTV-Cable'):
            line_obj, i = _parse_line_entry(text_lines, i, len(week_columns))
            lines.append(line_obj)
        else:
            i += 1

    if not lines:
        raise TCAAParseError("the spots grid has no line rows")
    if station_total is None:
        raise TCAAParseError("the spots grid has no 'Station Total' row to check the lines against")
    spots = sum(ln.total_spots for ln in lines)
    cost = round(sum(ln.total_cost for ln in lines), 2)
    if spots != station_total[0] or abs(cost - station_total[1]) > 0.005:
        raise TCAAParseError(
            f"the lines read {spots} spots / ${cost:,.2f}; the Station Total row says "
            f"{station_total[0]} spots / ${station_total[1]:,.2f}"
        )
    return lines


def _parse_line_entry(text_lines: List[str], start_index: int, num_weeks: int) -> Tuple[TCAALine, int]:
    """
    Parse one line entry. The row is read from the RIGHT, where the layout is fixed:

        … <program words> <audience> <dur> <week 1..n> <total spots> $<rate> [$<cpp>]

    2026: CRTV-Cable M-Su RT 6:00a- 7:00a CRTV-TV 0.0 30 14 0 14 14 42 $25.00 $0.00
    2027: CRTV-Cable M-Su PT 7:00p-12:00a CRTV Chinese 0 30 0 0 35 35 35 105 $25.00

    The program name is the words between the time and the numbers (less the station's
    own name) plus the lines below the row.

    Returns:
        Tuple of (TCAALine, next index to continue parsing). Raises TCAAParseError on a
        row that does not fit; a row is never skipped.
    """
    line = text_lines[start_index]
    parts = line.split()
    time_match = _TIME_RE.search(line)
    if len(parts) < 8 or not time_match:
        raise TCAAParseError(f"cannot read the line row: {line!r}")

    station, days, daypart_code = parts[0], parts[1], parts[2]
    time = time_match.group(0).replace(' ', '')

    tail = line[time_match.end():].split()
    money = []
    while tail and tail[-1].startswith('$'):
        money.insert(0, tail.pop())
    numbers = []
    while tail and _NUM_RE.match(tail[-1]):
        numbers.insert(0, tail.pop())
    need = num_weeks + 3  # audience, duration, the weeks, total spots
    if not money or len(numbers) < need:
        raise TCAAParseError(f"the line row does not have {num_weeks} week columns and a rate: {line!r}")
    tail += numbers[:-need]  # a number that belongs to the program name stays with it
    numbers = [float(n.replace(',', '')) for n in numbers[-need:]]

    duration = int(numbers[1])
    weekly_spots = [int(n) for n in numbers[2:2 + num_weeks]]
    total_spots = int(numbers[-1])
    rate = float(money[0].lstrip('$').replace(',', ''))
    if sum(weekly_spots) != total_spots:
        raise TCAAParseError(
            f"the week columns add to {sum(weekly_spots)}, the row total is {total_spots}: {line!r}"
        )
    total_cost = rate * total_spots

    program_lines = [w for n, w in enumerate(tail) if not (n == 0 and w in _STATION_WORDS)]
    current_index = start_index + 1
    while current_index < len(text_lines):
        next_line = text_lines[current_index].strip()

        if (next_line.startswith('CRTV-Cable') or
                next_line.startswith('Station Total') or
                not next_line):
            break

        # 'AV' line (part of the 2026 VE AV daypart)
        if next_line == 'AV' and daypart_code == 'VE':
            daypart_code = 'VE AV'
            current_index += 1
            break

        if not any(c in next_line for c in ['$', 'Total', 'Cost', 'Spots Per Week']):
            program_lines.append(next_line)
            current_index += 1
        else:
            break

    line_obj = TCAALine(
        station=station,
        days=days,
        daypart=daypart_code,
        time=time,
        program=' '.join(program_lines).strip(),
        duration=duration,
        weekly_spots=weekly_spots,
        rate=rate,
        total_spots=total_spots,
        total_cost=total_cost
    )
    return line_obj, current_index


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


def extract_language_from_program(program: str) -> str:
    """
    Extract language from program description.
    
    Args:
        program: Program text (e.g., "mandarin news", "Korean News", "South Asian")
        
    Returns:
        Language name with proper capitalization
    """
    program_lower = program.lower().strip()
    
    # Check for specific languages
    if 'mandarin' in program_lower:
        return 'Mandarin'
    elif 'korean' in program_lower:
        return 'Korean'
    elif 'japanese' in program_lower:
        return 'Japanese'
    elif 'vietnamese' in program_lower:
        return 'Vietnamese'
    elif 'south asian' in program_lower:
        return 'South Asian'
    elif 'filipino' in program_lower or 'filopino' in program_lower:  # the 2027 IO's spelling
        return 'Filipino'
    elif 'cantonese' in program_lower:
        return 'Cantonese'
    elif 'chinese' in program_lower:
        return 'Chinese'
    elif 'punjabi' in program_lower:
        return 'Punjabi'
    elif 'hindi' in program_lower:
        return 'Hindi'
    elif 'hmong' in program_lower:
        return 'Hmong'
    else:
        # Return first word capitalized as fallback
        return program.split()[0].capitalize() if program else 'Unknown'


def get_language_block_prefix(language: str) -> List[str]:
    """
    Get block prefix(es) for a given language.
    
    Args:
        language: Language name (e.g., "Mandarin", "Korean", "Chinese")
        
    Returns:
        List of block prefixes to filter by
    """
    mapping = {
        'Mandarin': ['M'],
        'Korean': ['K'],
        'South Asian': ['SA'],  # Note: May need user clarification for Hindi vs Punjabi
        'Hindi': ['SA'],
        'Punjabi': ['P'],
        'Filipino': ['T'],
        'Vietnamese': ['V'],
        'Cantonese': ['C'],
        'Chinese': ['M', 'C'],  # Both Mandarin and Cantonese
        'Japanese': ['J'],
        'Hmong': ['Hm']
    }
    
    return mapping.get(language, [])


def analyze_weekly_distribution(weekly_spots: List[int], flight_start: str, flight_end: str) -> List[Dict]:
    """
    Analyze weekly distribution and determine if lines need splitting.
    
    UNIVERSAL RULES:
    - Split on gaps (weeks with 0 spots)
    - Split when spot counts change (e.g., [5,5,7] becomes two ranges: [5,5] and [7])
    - Only combine consecutive weeks with IDENTICAL spot counts
    - Always cap calculated end dates at contract/flight end date
    
    Args:
        weekly_spots: List of spots per week (e.g., [14, 0, 14, 14])
        flight_start: Flight start date (MM/DD/YYYY)
        flight_end: Flight end date (MM/DD/YYYY)
        
    Returns:
        List of dicts with {start_date, end_date, spots, spots_per_week, num_weeks}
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
        # Use flight end date (already capped)
        ranges.append({
            'start_date': current_range_start.strftime("%m/%d/%Y"),
            'end_date': flight_end,
            'spots': current_range_spots_per_week * current_range_week_count,
            'spots_per_week': current_range_spots_per_week,
            'num_weeks': current_range_week_count
        })
    
    return ranges


if __name__ == '__main__':
    # Test the parser
    import sys
    
    if len(sys.argv) > 1:
        pdf_path = sys.argv[1]
    else:
        pdf_path = '/mnt/user-data/uploads/2026_Annual_CRTV-TV.pdf'
    
    print(f"Parsing TCAA PDF: {pdf_path}\n")
    
    try:
        estimates = parse_tcaa_pdf(pdf_path)
        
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
