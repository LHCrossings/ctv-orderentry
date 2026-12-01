"""
Backwrite transformer: Etere placement confirmation CSV → three-tab Excel

Tabs produced:
  Sales Confirmation  — one row per contract line (grouped)
  Run Sheet           — one row per spot that aired
  Sheet1              — monthly pivot (Gross Rate / Station Net)

CSV format expected (Etere export):
  Row 1:  column metadata labels (ignored)
  Row 2:  header values (agency, contract_code, date, description, address, client, city)
  Row 3:  blank
  Row 4:  data column headers (COD_CONTRATTO1, committente, ...)
  Row 5+: one row per spot
"""

import calendar
import copy
import csv
import io
import re
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import openpyxl

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

REVENUE_TYPES = [
    "Branded Content",
    "Direct Response Sales",
    "Internal Ad Sales",
    "Paid Programming",
    "Trade",
]

_LANG_KEYWORDS: List[Tuple[str, str]] = [
    ("cantonese", "C"),
    ("mandarin", "M"),
    ("chinese", "M"),
    ("south asian", "SA"),
    ("hindi", "SA"),
    ("punjabi", "SA"),
    ("filipino", "T"),
    ("tagalog", "T"),
    ("vietnamese", "V"),
    ("hmong", "Hm"),
    ("korean", "K"),
    ("japanese", "J"),
]

# Etere placement CSVs may use full market names in nome2; normalise to codes.
_MARKET_NORMALISE: List[Tuple[str, str]] = [
    ("san francisco", "SFO"),
    ("sacramento", "CVC"),
    ("central valley", "CVC"),
    ("los angeles", "LAX"),
    ("seattle", "SEA"),
    ("houston", "HOU"),
    ("chicago", "CMP"),
    ("minneapolis", "CMP"),
    ("chi msp", "CMP"),  # Etere's own station name for market 2 (never renamed — it costs money)
    ("chi-msp", "CMP"),
    ("chi/msp", "CMP"),
    ("washington", "WDC"),
    ("new york", "NYC"),
    ("new jersey", "NYC"),
    ("dallas", "DAL"),
    ("multimarket", "MMT"),
]


def _normalise_market(raw: str) -> str:
    """Convert Etere market name variants to standard codes (e.g. 'San Francisco' → 'SFO').
    Passes through values that already look like codes or have no match."""
    lower = raw.lower()
    for keyword, code in _MARKET_NORMALISE:
        if keyword in lower:
            return code
    return raw  # already a code, or unknown — pass through as-is


# ─────────────────────────────────────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class CsvHeader:
    agency: str
    client: str
    contract_code: str
    description: str
    order_date: str
    address: str
    city: str
    ae: str = ""  # account executive (Etere AGENTE1), DB path only
    notes: str = ""  # contract notes (Etere CONTRATTITESTATA.NOTE), DB path only


@dataclass
class SpotRow:
    contract_code: str
    client: str
    line_id: int
    priority: int
    duration_s: int
    flight_start: date
    time_from: str  # "HH:MM"
    time_to: str  # "HH:MM"
    gross_rate: float
    days_pattern: str
    market: str
    air_date: date
    air_time: str  # "HH:MM:SS"
    copy_code: str
    row_description: str


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────


def strip_redundant_code(name: str) -> str:
    """Drop a trailing " (CODE)" when the title already starts with "CODE:".

    Etere's own report export always writes "TITLE (CODE)", which doubles the
    code when the library title is "CODE: name". Our DB placement generator
    (_format_copy) never does this, but uploaded report CSVs and legacy
    backwrite Excels can — normalize them on the way in so the commercial log
    never shows "CODE: name (CODE)".
    """
    name = (name or "").strip()
    m = re.match(r"^(.*\S)\s*\(([^()]+)\)$", name)
    if not m:
        return name
    title, code = m.group(1).strip(), m.group(2).strip()
    prefix = title.split(":")[0].strip() if ":" in title else ""
    return title if prefix == code else name


def detect_language(text: str) -> str:
    t = text.lower()
    for keyword, code in _LANG_KEYWORDS:
        if keyword in t:
            return code
    return "E"


def _strip_line_prefix(desc: str) -> str:
    """Remove '(Line N) ' prefix from rowdescription."""
    return re.sub(r"^\(Line \d+\)\s*", "", desc)


def _parse_date(s: str) -> date:
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Cannot parse date: {s!r}")


def _hhmm_to_timedelta(s: str) -> timedelta:
    """Convert 'HH:MM' or 'HH:MM:SS' string to timedelta for Excel time serial."""
    try:
        parts = s.strip().split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        sec = int(parts[2]) if len(parts) > 2 else 0
        return timedelta(hours=h, minutes=m, seconds=sec)
    except (ValueError, IndexError):
        return timedelta(0)


def compute_broadcast_month(d: date) -> date:
    """Return the first of the broadcast month containing date d.

    Broadcast month = month of the Sunday that ends the week containing d.
    Broadcast weeks run Monday–Sunday.
    """
    days_until_sunday = (6 - d.weekday()) % 7
    next_sunday = d + timedelta(days=days_until_sunday)
    year = d.year
    if d.month == 12 and next_sunday.month == 1:
        year += 1
    return date(year, next_sunday.month, 1)


# ─────────────────────────────────────────────────────────────────────────────
# CSV PARSING
# ─────────────────────────────────────────────────────────────────────────────


def parse_csv(data: bytes) -> Tuple[CsvHeader, List[SpotRow]]:
    """Parse an Etere placement confirmation CSV.

    Returns (CsvHeader, list of SpotRow).
    Raises ValueError if the data header row cannot be found.
    """
    text = data.decode("utf-8-sig")
    lines = text.splitlines()

    # ── Header values from record 2 ───────────────────────────────────────
    # Parsed as CSV RECORDS, not physical lines: the notes column is a quoted
    # field that keeps Etere's line breaks (one item per line in the workbook).
    h_parts: List[str] = []
    _rec = csv.reader(io.StringIO(text))
    next(_rec, None)
    h_parts = next(_rec, []) or []

    csv_header = CsvHeader(
        agency=h_parts[0].strip() if len(h_parts) > 0 else "",
        contract_code=h_parts[1].strip() if len(h_parts) > 1 else "",
        order_date=h_parts[2].strip() if len(h_parts) > 2 else "",
        description=h_parts[3].strip() if len(h_parts) > 3 else "",
        address=h_parts[4].strip() if len(h_parts) > 4 else "",
        client=h_parts[5].strip() if len(h_parts) > 5 else "",
        city=h_parts[6].strip() if len(h_parts) > 6 else "",
        ae=h_parts[7].strip() if len(h_parts) > 7 else "",
        notes=h_parts[8].strip() if len(h_parts) > 8 else "",
    )

    # ── Find data column header row ───────────────────────────────────────
    data_start: Optional[int] = None
    for i, line in enumerate(lines):
        if "COD_CONTRATTO1" in line or "dateschedule" in line.lower():
            data_start = i
            break

    if data_start is None:
        return csv_header, []

    # ── Parse data rows ───────────────────────────────────────────────────
    data_text = "\n".join(lines[data_start:])
    reader = csv.DictReader(data_text.splitlines())

    spots: List[SpotRow] = []
    for row in reader:
        air_date_str = (row.get("dateschedule") or "").strip()
        if not air_date_str:
            continue

        try:
            air_date = _parse_date(air_date_str)
        except ValueError:
            continue

        datestart = row.get("DATESTART2", "").strip()
        try:
            flight_start = _parse_date(datestart) if datestart else air_date
        except ValueError:
            flight_start = air_date

        # Time range "13:00-14:00"
        timerange = row.get("timerange2", "").strip()
        time_parts = timerange.split("-", 1)
        time_from = time_parts[0].strip() if time_parts else ""
        time_to = time_parts[1].strip() if len(time_parts) > 1 else ""

        try:
            gross_rate = float(row.get("IMPORTO2", 0) or 0)
        except (ValueError, TypeError):
            gross_rate = 0.0

        try:
            duration_s = int(row.get("duration3", 30) or 30)
            if duration_s % 5 == 4:  # snap 1-frame-short: :14→:15, :29→:30, :59→:60
                duration_s += 1
        except (ValueError, TypeError):
            duration_s = 30

        try:
            line_id = int(row.get("id_contrattirighe", 0) or 0)
        except (ValueError, TypeError):
            line_id = 0

        try:
            priority = int(row.get("Textbox14", 4) or 4)
        except (ValueError, TypeError):
            priority = 4

        spots.append(
            SpotRow(
                contract_code=row.get("COD_CONTRATTO1", "").strip(),
                client=row.get("committente", "").strip(),
                line_id=line_id,
                priority=priority,
                duration_s=duration_s,
                flight_start=flight_start,
                time_from=time_from,
                time_to=time_to,
                gross_rate=gross_rate,
                days_pattern=row.get("Textbox25", "").strip(),
                market=_normalise_market(row.get("nome2", "").strip()),
                air_date=air_date,
                air_time=row.get("airtimep", "").strip(),
                copy_code=strip_redundant_code(row.get("bookingcode2", "")),
                row_description=row.get("rowdescription", "").strip(),
            )
        )

    return csv_header, spots


# ─────────────────────────────────────────────────────────────────────────────
# EXCEL GENERATION
# ─────────────────────────────────────────────────────────────────────────────

TEMPLATE_PATH = Path(__file__).parent / "template.xlsx"


# ─────────────────────────────────────────────────────────────────────────────
# PLACEHOLDER HELPERS
# ─────────────────────────────────────────────────────────────────────────────


def _phone_to_int(val: str) -> object:
    """Strip non-digits and return int so Excel phone-number formats apply."""
    if not val:
        return ""
    digits = re.sub(r"\D", "", str(val))
    if len(digits) >= 7:
        try:
            return int(digits)
        except ValueError:
            pass
    return val


def _replace_placeholder(cell, ctx: dict) -> bool:
    """Replace <field> in a single cell using ctx. Returns True if modified.

    If cell value is exactly '<field>' → replace with the typed Python value.
    If '<field>' is embedded in a larger string → replace with str(value).
    """
    if not isinstance(cell.value, str):
        return False
    text = cell.value
    keys = re.findall(r"<([^>]+)>", text)
    if not keys:
        return False
    stripped = text.strip()
    if len(keys) == 1 and stripped == f"<{keys[0]}>" and keys[0] in ctx:
        cell.value = ctx[keys[0]]
        return True
    changed = False
    for k in keys:
        if k in ctx:
            v = ctx[k]
            if isinstance(v, (date, datetime)):
                v = v.strftime("%m/%d/%Y")
            elif v is None:
                v = ""
            text = text.replace(f"<{k}>", str(v))
            changed = True
    if changed:
        cell.value = text.strip()
    return changed


def _copy_row_format(ws, src_row: int, dst_row: int) -> None:
    """Copy cell styles from src_row to dst_row."""
    src = list(ws.iter_rows(min_row=src_row, max_row=src_row))[0]
    dst = list(ws.iter_rows(min_row=dst_row, max_row=dst_row))[0]
    for s, d in zip(src, dst):
        if s.has_style:
            d.font = copy.copy(s.font)
            d.border = copy.copy(s.border)
            d.fill = copy.copy(s.fill)
            d.number_format = s.number_format
            d.alignment = copy.copy(s.alignment)


# ─────────────────────────────────────────────────────────────────────────────
# SHEET FILLERS
# ─────────────────────────────────────────────────────────────────────────────


def _snapshot_row(ws, row_num: int) -> List[dict]:
    """Capture all cells in a row into a list of dicts before any insertions."""
    max_col = ws.max_column
    snaps = []
    for col_idx in range(1, max_col + 1):
        cell = ws.cell(row=row_num, column=col_idx)
        snaps.append(
            {
                "col": col_idx,
                "value": cell.value,
                "has_style": cell.has_style,
                "font": copy.copy(cell.font) if cell.has_style else None,
                "border": copy.copy(cell.border) if cell.has_style else None,
                "fill": copy.copy(cell.fill) if cell.has_style else None,
                "number_format": cell.number_format if cell.has_style else None,
                "alignment": copy.copy(cell.alignment) if cell.has_style else None,
            }
        )

    # Capture intra-row merged ranges (e.g. B16:G16) so inserted rows stay consistent
    row_merges = []
    for mr in ws.merged_cells.ranges:
        if mr.min_row == mr.max_row == row_num:
            row_merges.append((mr.min_col, mr.max_col))

    # Capture row height so cloned rows match the template row exactly
    row_height = ws.row_dimensions[row_num].height

    return snaps, row_merges, row_height


def _apply_snapshot(ws, snapshot_pair, new_row: int, ref_row: int) -> None:
    """Write a row snapshot to new_row, updating formula row references."""
    snapshot, row_merges, row_height = snapshot_pair
    for snap in snapshot:
        col_idx = snap["col"]
        val = snap["value"]
        dst_cell = ws.cell(row=new_row, column=col_idx)
        if isinstance(val, str) and val.startswith("="):
            val = re.sub(
                r"([A-Z]+)" + str(ref_row),
                lambda m, nr=new_row: f"{m.group(1)}{nr}",
                val,
            )
        dst_cell.value = val
        if snap["has_style"]:
            dst_cell.font = copy.copy(snap["font"])
            dst_cell.border = copy.copy(snap["border"])
            dst_cell.fill = copy.copy(snap["fill"])
            dst_cell.number_format = snap["number_format"]
            dst_cell.alignment = copy.copy(snap["alignment"])
        else:
            # Explicitly clear any formatting insert_rows may have inherited
            # from the row that was pushed down (e.g. thick right borders).
            from openpyxl.styles import Border

            dst_cell.border = Border()

    # Restore row height so cloned rows match the template row exactly
    if row_height is not None:
        ws.row_dimensions[new_row].height = row_height

    # Re-apply same intra-row merges to the new row
    for col_start, col_end in row_merges:
        ws.merge_cells(
            start_row=new_row,
            start_column=col_start,
            end_row=new_row,
            end_column=col_end,
        )


def _month_sort_key(key) -> tuple:
    """Chronological sort key for a monthly-total key.

    Keys are broadcast-month dates; a bare month name (legacy callers) sorts by
    calendar position inside one notional year.
    """
    if isinstance(key, (date, datetime)):
        return (key.year, key.month)
    month_order = {m: i for i, m in enumerate(calendar.month_name) if m}
    return (0, month_order.get(str(key), 99))


def _month_key(m) -> date:
    """Monthly-total key for a run row's ``month`` value: the FIRST of its month.

    EtereBridge's Month column is the broadcast-month date (already the 1st) for
    Broadcast contracts but the raw AIR DATE for Calendar contracts (its own
    workbook only formats it mmm-yy). Keying on the value as-is gave a Calendar
    contract one breakdown row per air date (RWNY 10/24/2026).
    """
    return date(m.year, m.month, 1)


def _month_label(key) -> str:
    """Month name shown in the Sales Confirmation breakdown ('December')."""
    if isinstance(key, (date, datetime)):
        return key.strftime("%B")
    return str(key)


def _fill_monthly_breakdown(
    ws,
    monthly_gross: dict,
    monthly_net: dict,
    last_line_row: int,
    agency_fee: float = 0.0,
) -> None:
    """Replace the hardcoded monthly breakdown table with actual monthly totals.

    Gross per month is written full-precision (no rounding); Net per month and
    both Total cells are live Excel formulas (``=Gross*(1-fee)`` and ``=SUM(...)``)
    so the breakdown totals reconcile exactly with the Gross Rate figures and
    never drift from Python-side rounding.
    """
    from openpyxl.utils import get_column_letter

    # Find "Month" header row below the data lines
    month_hdr_row: Optional[int] = None
    for row in ws.iter_rows(min_row=last_line_row + 1):
        for cell in row:
            if isinstance(cell.value, str) and cell.value.strip().lower() == "month":
                month_hdr_row = row[0].row
                break
        if month_hdr_row:
            break
    if month_hdr_row is None:
        return

    # Determine column positions from header row
    month_col = gross_col = net_col = None
    for cell in ws[month_hdr_row]:
        v = str(cell.value or "").strip().lower()
        if v == "month":
            month_col = cell.column
        elif v == "gross" and month_col is not None and gross_col is None:
            gross_col = cell.column
        elif v == "net" and gross_col is not None and net_col is None:
            net_col = cell.column

    if month_col is None:
        return

    # Find existing data rows and the Total row
    data_rows: List[int] = []
    total_row: Optional[int] = None
    for row in ws.iter_rows(min_row=month_hdr_row + 1):
        cell = ws.cell(row=row[0].row, column=month_col)
        if isinstance(cell.value, str) and "total" in cell.value.lower():
            total_row = row[0].row
            break
        data_rows.append(row[0].row)

    if not data_rows:
        return

    # Chronological order: keys are broadcast-month dates, so an order that
    # crosses a calendar year lists December before January. (Month-NAME keys
    # sorted by calendar position put January first — Lee, 10/12/2026.)
    sorted_months = sorted(monthly_gross.keys(), key=_month_sort_key)
    n_needed = len(sorted_months)
    n_existing = len(data_rows)
    ref_snap = _snapshot_row(ws, data_rows[0])

    # Expand rows if needed
    if n_needed > n_existing:
        for _ in range(n_needed - n_existing):
            new_r = data_rows[-1] + 1
            ws.insert_rows(new_r)
            _apply_snapshot(ws, ref_snap, new_r, data_rows[0])
            data_rows.append(new_r)
            if total_row:
                total_row += 1

    # Fill month rows
    for i, month_name_str in enumerate(sorted_months):
        rn = data_rows[i]
        if month_col:
            ws.cell(row=rn, column=month_col).value = _month_label(month_name_str)
        if gross_col:
            # Full precision — no rounding (rounding here drifts from the run sheet)
            ws.cell(row=rn, column=gross_col).value = monthly_gross[month_name_str]
        if net_col:
            # Net as a live formula off the gross cell → can't drift from rounding
            gcl = get_column_letter(gross_col)
            ws.cell(row=rn, column=net_col).value = f"={gcl}{rn}*{(1 - agency_fee):g}"

    # Delete extra template rows (shrink to exactly n_needed data rows)
    extra_rows = data_rows[n_needed:]
    for rn in reversed(extra_rows):
        ws.delete_rows(rn)
        if total_row and total_row > rn:
            total_row -= 1

    # Add double-bottom border to the last data row (separates months from Total)
    if n_needed > 0:
        from openpyxl.styles import Border, Side

        double = Side(border_style="double")
        last_data_row = data_rows[n_needed - 1]
        for col in (month_col, gross_col, net_col):
            if col is not None:
                cell = ws.cell(row=last_data_row, column=col)
                b = cell.border
                cell.border = Border(left=b.left, right=b.right, top=b.top, bottom=double)

    # Update Total row — SUM formulas over the month rows (no Python rounding)
    if total_row and n_needed > 0:
        first_dr = data_rows[0]
        last_dr = data_rows[n_needed - 1]
        if gross_col:
            gcl = get_column_letter(gross_col)
            ws.cell(row=total_row, column=gross_col).value = f"=SUM({gcl}{first_dr}:{gcl}{last_dr})"
        if net_col:
            ncl = get_column_letter(net_col)
            ws.cell(row=total_row, column=net_col).value = f"=SUM({ncl}{first_dr}:{ncl}{last_dr})"


def _apply_direct_mode(ws) -> None:
    """
    Strip agency-specific cells from the Sales Confirmation sheet for
    Direct (non-agency) billing.  Finds rows by content, not fixed numbers,
    so it works correctly after extra line rows are inserted.

    Changes:
      - Agency Discount row: cleared entirely
      - Net Amount row: P column set to reference gross total directly
      - Monthly breakdown: "Gross" header renamed "Net", Net column cleared
    """
    from openpyxl.cell.cell import MergedCell as _MergedCell

    def _safe_set(ws, row, col, val):
        """Write val only if the cell is not part of a merge."""
        c = ws.cell(row=row, column=col)
        if not isinstance(c, _MergedCell):
            c.value = val

    max_col = ws.max_column
    gross_p_row: Optional[int] = None
    disc_row: Optional[int] = None
    net_p_row: Optional[int] = None

    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell, _MergedCell) or not isinstance(cell.value, str):
                continue
            v = cell.value.strip()
            if v == "Gross Amount":
                gross_p_row = cell.row
            elif v == "Agency Discount":
                disc_row = cell.row
                for col in range(1, max_col + 1):
                    _safe_set(ws, disc_row, col, None)
            elif v == "Net Amount of Contract":
                net_p_row = cell.row
                if gross_p_row:
                    _safe_set(ws, net_p_row, 16, f"=P{gross_p_row}")

    # Monthly breakdown: rename "Gross" → "Net", clear the Net column
    for row in ws.iter_rows():
        row_has_month = any(
            not isinstance(c, _MergedCell)
            and isinstance(c.value, str)
            and c.value.strip().lower() == "month"
            for c in row
        )
        if not row_has_month:
            continue
        month_hdr_row = row[0].row
        gross_col = net_col = None
        for cell in row:
            if isinstance(cell, _MergedCell):
                continue
            v = str(cell.value or "").strip().lower()
            if v == "gross":
                gross_col = cell.column
                cell.value = "Net"
            elif v == "net" and gross_col is not None:
                net_col = cell.column
        if net_col:
            for r in range(month_hdr_row, ws.max_row + 1):
                _safe_set(ws, r, net_col, None)
        break


def _fill_sales_confirmation(
    ws,
    ctx: dict,
    sc_lines: List[dict],
    monthly_gross: dict,
    monthly_net: dict,
    agency_fee: float = 0.15,
) -> None:
    """Fill the Sales Confirmation sheet using placeholder replacement."""
    # Detect line template rows: any row that contains '<date_range_start>'
    line_rows: List[int] = []
    for row in ws.iter_rows():
        if any(isinstance(c.value, str) and "<date_range_start>" in c.value for c in row):
            line_rows.append(row[0].row)

    n_tmpl = len(line_rows)
    n_lines = len(sc_lines)
    max_col = ws.max_column

    # Detect weeks column from header row above the first line row
    weeks_col: Optional[int] = None
    if line_rows:
        hdr_row_num = line_rows[0] - 1
        for cell in ws[hdr_row_num]:
            if isinstance(cell.value, str) and "days" in cell.value.lower():
                weeks_col = cell.column
                break

    # Snapshot first template row BEFORE any insertions (avoids read-after-insert issues)
    ref_row = line_rows[0] if line_rows else None
    snapshot = _snapshot_row(ws, ref_row) if ref_row else ([], [])

    # Shrink: delete surplus template rows when we have fewer lines than the template.
    # Use the same save/unmerge/delete/remerge pattern as the expand branch;
    # openpyxl's auto-shift of merged cells on delete is unreliable.
    if n_lines < n_tmpl and n_lines > 0:
        first_delete = line_rows[n_lines]  # first row to remove
        n_deletes = n_tmpl - n_lines  # number of rows to remove

        saved_merges = [
            (mr.min_row, mr.max_row, mr.min_col, mr.max_col)
            for mr in list(ws.merged_cells.ranges)
            if mr.min_row >= first_delete
        ]
        for min_r, max_r, min_c, max_c in saved_merges:
            ws.unmerge_cells(start_row=min_r, start_column=min_c, end_row=max_r, end_column=max_c)

        ws.delete_rows(first_delete, n_deletes)

        # Re-merge only ranges that lived below the deleted zone (now shifted up)
        for min_r, max_r, min_c, max_c in saved_merges:
            if min_r >= first_delete + n_deletes:
                ws.merge_cells(
                    start_row=min_r - n_deletes,
                    start_column=min_c,
                    end_row=max_r - n_deletes,
                    end_column=max_c,
                )

        line_rows = line_rows[:n_lines]
        n_tmpl = n_lines

    # Expand: insert rows when we need more lines than template provides
    if n_lines > n_tmpl and n_tmpl > 0:
        insert_start = line_rows[-1] + 1
        n_inserts = n_lines - n_tmpl

        # Explicitly manage merges that sit at or after the insertion zone.
        # openpyxl's auto-shift is unreliable near merged areas, so we
        # unmerge them first, insert rows, then re-merge at the correct rows.
        saved_merges = [
            (mr.min_row, mr.max_row, mr.min_col, mr.max_col)
            for mr in list(ws.merged_cells.ranges)
            if mr.min_row >= insert_start
        ]
        for min_r, max_r, min_c, max_c in saved_merges:
            ws.unmerge_cells(start_row=min_r, start_column=min_c, end_row=max_r, end_column=max_c)

        for _ in range(n_inserts):
            new_row = line_rows[-1] + 1
            ws.insert_rows(new_row)
            _apply_snapshot(ws, snapshot, new_row, ref_row)
            line_rows.append(new_row)

        # Re-merge at shifted positions
        for min_r, max_r, min_c, max_c in saved_merges:
            ws.merge_cells(
                start_row=min_r + n_inserts,
                start_column=min_c,
                end_row=max_r + n_inserts,
                end_column=max_c,
            )

    # Update SUM formulas that span the line range
    if line_rows:
        first_line = line_rows[0]
        last_line = line_rows[-1]
        line_row_set = set(line_rows)
        for row in ws.iter_rows():
            if row[0].row in line_row_set:
                continue
            for cell in row:
                if isinstance(cell.value, str) and "=SUM(" in cell.value:
                    cell.value = re.sub(
                        r"([A-Z]+)\d+:([A-Z]+)\d+",
                        lambda m: f"{m.group(1)}{first_line}:{m.group(2)}{last_line}",
                        cell.value,
                    )

    line_row_set = set(line_rows)

    # Fix P-column dollar-total formulas in the totals section.
    # P20 is empty in the template (missing SUM), and P21's agency-discount formula
    # references fixed row numbers that shift when extra lines are inserted.
    # Rebuild all three formulas using the actual post-insertion row positions.
    if line_rows:
        gross_row = last_line + 1  # Gross Amount row
        disc_row = last_line + 2  # Agency Discount row
        net_row = last_line + 3  # Net Amount of Contract row
        # P(gross_row): sum of per-line dollar amounts (=L*O per line)
        ws.cell(row=gross_row, column=16).value = f"=SUM(P{first_line}:P{last_line})"
        # L(disc_row): stamp actual agency fee (replaces hardcoded 0.15 in template)
        ws.cell(row=disc_row, column=12).value = round(agency_fee, 4)
        # P(disc_row): agency discount dollar amount (negative)
        ws.cell(row=disc_row, column=16).value = f"=-1*(L{disc_row}*P{gross_row})"
        # P(net_row): net amount = gross + discount (discount is negative)
        ws.cell(row=net_row, column=16).value = f"=P{gross_row}+P{disc_row}"

    # Fill line rows — use explicit ws.cell() to avoid row-iteration truncation
    for i, row_num in enumerate(line_rows):
        if i < n_lines:
            line_ctx = {**ctx, **sc_lines[i]}
            for col_idx in range(1, max_col + 1):
                cell = ws.cell(row=row_num, column=col_idx)
                _replace_placeholder(cell, line_ctx)
                if weeks_col is not None and col_idx == weeks_col:
                    cell.value = sc_lines[i].get("weeks", 1)
            # Sequential line number in column B (handles hardcoded "1" in template)
            ws.cell(row=row_num, column=2).value = i + 1

    # Fill all non-line rows with single-value context
    for row in ws.iter_rows():
        if row[0].row in line_row_set:
            continue
        for cell in row:
            _replace_placeholder(cell, ctx)

    # Revision is hardcoded 0 in template (not a placeholder) — overwrite directly
    rev = ctx.get("revision")
    try:
        ws.cell(row=10, column=12).value = int(rev) if rev else 0
    except (ValueError, TypeError):
        ws.cell(row=10, column=12).value = rev or 0

    # Fill the monthly breakdown section
    last_line_row = line_rows[-1] if line_rows else 20
    _fill_monthly_breakdown(ws, monthly_gross, monthly_net, last_line_row, agency_fee)

    # Auto-size column H (line description) based on content
    max_len = max(
        (len(str(ws.cell(row=r, column=8).value or "")) for r in range(1, ws.max_row + 1)),
        default=10,
    )
    ws.column_dimensions["H"].width = min(max_len + 2, 80)


def _fill_run_sheet(
    ws, run_rows: List[dict], agency_fee: float = 0.0, is_agency: bool = False
) -> None:
    """Fill the Run Sheet with one row per spot using the template.

    Broker Fees (col T) is written as a live formula ``=P{row}*{fee}`` for agency
    orders rather than a pre-rounded value, so Spot Value (``=P``) and Station Net
    (``=P-T``) reconcile to the Gross Rate cell with no rounding drift and stay
    traceable in Excel. Direct orders keep broker fees at 0.
    """
    # Find template rows (rows 2+ that contain any <placeholder>)
    tmpl_rows: List[int] = []
    for row in ws.iter_rows(min_row=2):
        if any(isinstance(c.value, str) and "<" in c.value for c in row):
            tmpl_rows.append(row[0].row)

    if not tmpl_rows:
        return

    ref_row = tmpl_rows[0]
    max_col = ws.max_column
    snapshot = _snapshot_row(ws, ref_row)
    snaps, *_ = snapshot

    # Build col → field map from the first template row
    col_map: dict = {}
    for snap in snaps:
        val = snap["value"]
        if isinstance(val, str):
            m = re.search(r"<([^>]+)>", val)
            if m:
                col_map[snap["col"]] = m.group(1)
            elif re.match(r"=([A-Z]+)\d+$", val.strip()):
                col_map[snap["col"]] = ("formula", val)

    n_tmpl = len(tmpl_rows)
    n_spots = len(run_rows)

    # Expand using snapshot
    if n_spots > n_tmpl:
        for _ in range(n_spots - n_tmpl):
            new_row = tmpl_rows[-1] + 1
            ws.insert_rows(new_row)
            _apply_snapshot(ws, snapshot, new_row, ref_row)
            tmpl_rows.append(new_row)

    # Fill data rows
    for spot_idx, rr in enumerate(run_rows):
        if spot_idx >= len(tmpl_rows):
            break
        row_num = tmpl_rows[spot_idx]
        for col_idx, spec in col_map.items():
            cell = ws.cell(row=row_num, column=col_idx)
            if isinstance(spec, tuple) and spec[0] == "formula":
                cell.value = re.sub(
                    r"([A-Z]+)\d+",
                    lambda m, nr=row_num: f"{m.group(1)}{nr}",
                    spec[1],
                )
            elif spec == "broker_fees" and is_agency and agency_fee > 0:
                # Live formula so gross/broker/net reconcile inside Excel (no drift).
                cell.value = f"=P{row_num}*{agency_fee:g}"
            elif spec == "agency_flag":
                # Last gate before the log: only 'Agency' / 'Non-Agency' is ever written.
                cell.value = _canon_agency(rr.get(spec))
            elif spec in rr:
                cell.value = rr[spec]

    # Clear unused template rows
    for row_num in tmpl_rows[n_spots:]:
        for col_idx in range(1, max_col + 1):
            ws.cell(row=row_num, column=col_idx).value = None


def _fill_pivot(ws, run_rows: List[dict]) -> None:
    """Fill the Sheet1 pivot with monthly gross/net totals."""
    from collections import defaultdict

    monthly_gross: dict = defaultdict(float)
    monthly_net: dict = defaultdict(float)
    for rr in run_rows:
        m = rr.get("month")
        if isinstance(m, datetime):
            key = _month_key(m)
            monthly_gross[key] += rr.get("gross_rate", 0) or 0
            monthly_net[key] += rr.get("station_net", 0) or 0

    # Chronological, not alphabetical ("August 2026" must not precede "July 2026")
    months = sorted(monthly_gross)
    if not months:
        return

    # Find the <month> placeholder row
    month_row: Optional[int] = None
    for row in ws.iter_rows():
        if any(isinstance(c.value, str) and "<month>" in c.value for c in row):
            month_row = row[0].row
            break
    if month_row is None:
        return

    # Determine column positions from the placeholder row
    ph_cells = list(ws.iter_rows(min_row=month_row, max_row=month_row))[0]
    month_col = gross_col = net_col = None
    for cell in ph_cells:
        if cell.value is None:
            continue
        if isinstance(cell.value, str) and "<month>" in cell.value:
            month_col = cell.column - 1
        elif month_col is not None and gross_col is None:
            gross_col = cell.column - 1
        elif gross_col is not None and net_col is None:
            net_col = cell.column - 1

    # Find the Grand Total row (first row after month_row with 'Grand' in month_col)
    grand_row: Optional[int] = None
    for row in ws.iter_rows(min_row=month_row + 1):
        cell = row[month_col] if month_col is not None else row[0]
        if isinstance(cell.value, str) and "Grand" in cell.value:
            grand_row = cell.row
            break

    # Insert extra rows for additional months (copy format from month_row)
    extra = len(months) - 1
    for i in range(extra):
        ws.insert_rows(month_row + i + 1)
        _copy_row_format(ws, month_row, month_row + i + 1)

    # Fill month rows
    for i, month_name in enumerate(months):
        rn = month_row + i
        cells = list(ws.iter_rows(min_row=rn, max_row=rn))[0]
        for cell in cells:
            col = cell.column - 1
            if col == month_col:
                cell.value = month_name.strftime("%B %Y")
            elif col == gross_col:
                cell.value = round(monthly_gross[month_name], 2)
            elif col == net_col:
                cell.value = round(monthly_net[month_name], 2)

    # Update Grand Total row
    if grand_row is not None:
        grand_row += extra
        for cell in list(ws.iter_rows(min_row=grand_row, max_row=grand_row))[0]:
            col = cell.column - 1
            if col == gross_col:
                cell.value = round(sum(monthly_gross.values()), 2)
            elif col == net_col:
                cell.value = round(sum(monthly_net.values()), 2)


# ─────────────────────────────────────────────────────────────────────────────
# EXISTING ORDER READER
# ─────────────────────────────────────────────────────────────────────────────


def read_existing_order_fields(data: bytes) -> dict:
    """Extract header field values from an existing Sales Confirmation Excel.

    Returns a dict of field names → string values.  Unknown fields are "".
    Raises ValueError if no 'Sales Confirmation' tab is found.
    """
    wb = openpyxl.load_workbook(BytesIO(data))
    if "Sales Confirmation" not in wb.sheetnames:
        raise ValueError("No 'Sales Confirmation' tab found in uploaded file.")
    ws = wb["Sales Confirmation"]

    def cv(row: int, col: int) -> str:
        v = ws.cell(row=row, column=col).value
        return str(v).strip() if v is not None else ""

    # Header section rows 3–13 at fixed column positions (these rows never expand)
    # D=4, F=6, G=7, K=11, L=12
    fields = {
        "agency": cv(3, 4),
        "client": cv(3, 12),
        "contact_person": cv(4, 4),
        "estimate": cv(4, 12),
        "address": cv(5, 4),
        "billing_type": cv(5, 12),
        "city": cv(6, 4),
        "state": cv(6, 6),
        "zip": cv(6, 7),
        "market": cv(6, 12),
        "phone": cv(8, 4),
        "order_date": cv(8, 12),
        "fax": cv(9, 4),
        "contract": cv(9, 12),
        "email_1": cv(10, 4),
        "revision": cv(10, 12),
        "email_2": cv(11, 4),
        "sales_person": cv(11, 11),
        "email_3": cv(12, 4),
        "email_4": cv(13, 4),
        "notes": "",
    }

    # Read estimate_run from Run Sheet tab (col 15 = "Estimate", row 2 = first data row)
    fields["estimate_run"] = ""
    if "Run Sheet" in wb.sheetnames:
        rs = wb["Run Sheet"]
        v = rs.cell(row=2, column=15).value
        fields["estimate_run"] = str(v).strip() if v is not None else ""

    # Content-search rows for fields that shift position after line insertion
    from openpyxl.cell.cell import MergedCell as _MC

    fields["agency_flag"] = "Non-Agency"
    fields["agency_fee"] = ""
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell, _MC) or not isinstance(cell.value, str):
                continue
            label = cell.value.strip()
            if label == "Additional Notes":
                notes_val = ws.cell(row=cell.row + 1, column=cell.column).value
                fields["notes"] = str(notes_val).strip() if notes_val is not None else ""
            elif label == "Agency Discount":
                fields["agency_flag"] = "Agency"
                fee_val = ws.cell(row=cell.row, column=12).value
                if fee_val is not None:
                    try:
                        pct = float(fee_val) * 100
                        fields["agency_fee"] = (
                            str(int(pct)) if pct == int(pct) else str(round(pct, 1))
                        )
                    except (ValueError, TypeError):
                        pass

    return fields


# ─────────────────────────────────────────────────────────────────────────────
# ETEREBRIDGE INTEGRATION
# ─────────────────────────────────────────────────────────────────────────────


def _canon_agency(flag) -> str:
    """Commercial-log column Z ('Agency') only ever holds 'Agency' or
    'Non-Agency'. Map any input — including the legacy/invalid 'Direct',
    'client', or a blank — onto one of those two. Agency-vs-not is about whether
    an agency is ATTACHED, not whether a commission exists (a 0%-commission
    agency is still 'Agency')."""
    return "Agency" if str(flag or "").strip().lower() in ("agency", "a") else "Non-Agency"


def _eb_df_to_run_rows(df, agency_fee: float, is_agency: bool) -> List[dict]:
    """Convert an EtereBridge output DataFrame into the run_rows format
    expected by _fill_run_sheet().  Computes broker_fees/station_net/spot_value
    directly since EtereBridge leaves those as None (formula-driven in its own Excel)."""
    import math

    import pandas as pd

    def _clean(val):
        """Return None for pandas NA / float NaN, otherwise the value as-is."""
        if val is None:
            return None
        try:
            if isinstance(val, float) and math.isnan(val):
                return None
        except TypeError:
            pass
        if isinstance(val, float) and pd.isna(val):
            return None
        return val

    rows: List[dict] = []
    for _, row in df.iterrows():
        gross = float(_clean(row.get("Gross Rate")) or 0)
        broker = round(gross * agency_fee, 2) if is_agency else 0.0
        net = round(gross - broker, 2)

        air_dt = row.get("Air Date")
        if isinstance(air_dt, pd.Timestamp):
            air_date = air_dt.date()
        elif isinstance(air_dt, datetime):
            air_date = air_dt.date()
        elif isinstance(air_dt, date):
            air_date = air_dt
        else:
            air_date = None

        month_val = row.get("Month")
        if isinstance(month_val, pd.Timestamp):
            month_dt = datetime(month_val.year, month_val.month, month_val.day)
        elif isinstance(month_val, datetime):
            month_dt = month_val
        elif isinstance(month_val, date):
            month_dt = datetime(month_val.year, month_val.month, month_val.day)
        else:
            month_dt = None

        media_val = _clean(row.get("Media"))
        if isinstance(media_val, str):
            media_val = strip_redundant_code(media_val)
        rows.append(
            {
                "bill_code": _clean(row.get("Bill Code")),
                "air_date": air_date,
                "day": air_date.strftime("%A") if air_date else "",
                "time_in": _hhmm_to_timedelta(str(_clean(row.get("Time In")) or "")),
                "time_out": _hhmm_to_timedelta(str(_clean(row.get("Time Out")) or "")),
                "length": timedelta(seconds=int(_clean(row.get("Length")) or 0)),
                "media": media_val,
                "program": _clean(row.get("Program")),
                "lang": _clean(row.get("Lang.")),
                "line": _clean(row.get("Line")),
                "type": _clean(row.get("Type")),
                "estimate": _clean(row.get("Estimate")),
                "gross_rate": gross,
                "spot_value": gross,
                "month": month_dt,
                "broker_fees": broker,
                "priority": 4,
                "station_net": net,
                "sales_person": _clean(row.get("Sales Person")),
                "revenue_type": _clean(row.get("Revenue Type")),
                "billing_type": _clean(row.get("Billing Type")),
                "agency_flag": _canon_agency(_clean(row.get("Agency?"))),
                "affidavit": _clean(row.get("Affidavit?")),
                "contract": _clean(row.get("Contract")),
                "market": _normalise_market(str(_clean(row.get("Market")) or "")),
            }
        )
    return rows


# ─────────────────────────────────────────────────────────────────────────────
# IO-SOURCED SALES CONFIRMATION LINES
# ─────────────────────────────────────────────────────────────────────────────


def _sc_lines_from_io(io_detail: dict) -> List[dict]:
    """
    Build Sales Confirmation sc_lines from a parser_bridge io_detail dict.

    One SC row per IO line, preserving per-line flight dates when available
    (e.g. SCWA May and June appear as separate rows with their own date ranges).
    """
    lines = io_detail.get("lines") or []
    flight_start = io_detail.get("flight_start") or ""
    flight_end = io_detail.get("flight_end") or ""

    sc: List[dict] = []
    for idx, ln in enumerate(lines):
        total_spots = int(ln.get("total_spots") or 0)
        weekly_spots = ln.get("weekly_spots") or []
        is_bonus = bool(ln.get("is_bonus"))
        rate = float(ln.get("rate") or 0)

        # Duration: "30" / ":30" / "30 seconds" → ":30"
        dur_raw = str(ln.get("duration") or "30")
        dur_m = re.search(r"\d+", dur_raw)
        length = f":{dur_m.group()}" if dur_m else ":30"

        # If weekly_spots is a per-day schedule (one entry per calendar day,
        # values 0/1), it's not a weekly cadence — treat as order-basis.
        if isinstance(weekly_spots, list) and len(weekly_spots) > 7:
            weekly_spots = []

        # Always order-basis: total spots × 1 order
        spw = total_spots
        per = "Order"
        weeks = 1

        # Per-line dates when available (e.g. SCWA per-month); fall back to order flight
        line_start = ln.get("start_date") or flight_start
        line_end = ln.get("end_date") or flight_end

        # Description: prefix with days + time when they're not already embedded
        description = ln.get("description") or f"Line {idx + 1}"
        days = (ln.get("days") or "").strip()
        time_ = (ln.get("time") or "").strip()
        # Normalize 3-digit minutes: "10:300p" → "10:30p" (PDF OCR artifact)
        time_ = re.sub(r"(\d+):(\d{2})\d+([aApPnN])", r"\1:\2\3", time_)
        description = re.sub(r"(\d+):(\d{2})\d+([aApPnN])", r"\1:\2\3", description)
        if days and time_ and days not in description and time_ not in description:
            line_desc = f"{days} {time_}  {description}".strip()
        else:
            line_desc = description
        # Prefix with IO line number when available so same-daypart lines are distinguishable
        io_line_num = ln.get("line_number")
        if io_line_num:
            line_desc = f"(Line {io_line_num}) {line_desc}"

        sc.append(
            {
                "line_number": idx + 1,
                "date_range_start": line_start,
                "date_range_end": line_end,
                "spot_count": spw,
                "per": per,
                "weeks": weeks,
                "line_description": line_desc,
                "type": "BNS" if is_bonus else "COM",
                "length": length,
                # A bonus confirmation line always bills $0 — some IOs (e.g. RWNY)
                # print a nominal "value" rate on bonus rows that must not reach
                # the SC totals.
                "gross_rate": 0.0 if is_bonus else rate,
            }
        )

    return sc


# ─────────────────────────────────────────────────────────────────────────────
# PHASE 3 — IO-vs-Etere reconciliation (tasks/backwrite-pipeline.md §2.4)
# ─────────────────────────────────────────────────────────────────────────────


def _rates_match(a: float, b: float) -> bool:
    """Two dollar rates are the same buy. Half-a-cent-per-dollar plus a 2¢ floor
    absorbs legitimate rounding; the gross-up ratio 1/(1-.15)=1.176 (a 17.6%
    gap) blows straight past it, so a real gross-up error never reads as a match."""
    return abs(a - b) <= max(0.02, 0.005 * max(abs(a), abs(b)))


def reconcile_io_vs_etere(
    io_detail: Optional[dict],
    spots: List[SpotRow],
    agency_fee: float,
    rates_are_net: bool,
    is_agency: bool,
) -> dict:
    """Compare what the IO ordered (manifest io_detail) against what Etere
    actually scheduled (the placement CSV spots).

    generate_excel's ``validation_out`` proves the Excel is internally
    self-consistent (run sheet == SC lines == monthly). It CANNOT catch a wrong
    INPUT that yields a consistent-but-wrong Excel — which is exactly the July
    2026 booked-business error class. This is that missing check:

      * Gross-up direction error (Daviselen, $1,164 net): Etere's gross rate
        differs from the IO's expected gross by a factor of ~1/(1-fee) (grossed
        one time too many) or ~(1-fee) (never grossed).
      * Spot-count gap (revision / partial entry): paid-spot totals differ.
      * Missing market: a market the IO ordered has no Etere spots at all.

    Etere's rate (CONTRATTIRIGHE.IMPORTO / CSV gross_rate) is ALWAYS gross (spec
    invariant §1). The IO's expected gross is io_rate/(1-fee) for a net-rate
    agency order, else io_rate itself.

    Returns {ok, messages: [str], detail: {...}}. ok=True with an empty messages
    list when there's nothing reliable to compare (no io_detail, or the IO
    carries no rates/counts) — the internal-totals check still runs regardless.
    """
    rec = {"ok": True, "messages": [], "detail": {}}
    lines = (io_detail or {}).get("lines") or []
    if not lines or not spots:
        return rec

    factor = (1 - agency_fee) if (rates_are_net and is_agency and agency_fee > 0) else 1.0

    # ── Rate check: every distinct non-zero IO rate should appear (grossed to
    #    the same amount Etere stores) in the Etere rate set. Bonus lines are
    #    excluded — they schedule at $0 regardless of any nominal "value" rate
    #    the IO prints on them (RWNY prints the standard rate there). ─────────
    io_rates = sorted(
        {
            round(float(ln.get("rate") or 0), 4)
            for ln in lines
            if not ln.get("is_bonus") and (ln.get("rate") or 0) > 0
        }
    )
    etere_rates = sorted({round(s.gross_rate, 4) for s in spots if s.gross_rate > 0})
    rate_findings = []
    for io_rate in io_rates:
        expected = io_rate / factor if factor else io_rate
        if any(_rates_match(expected, g) for g in etere_rates):
            continue  # ordered exactly as scheduled
        # Not found at the expected gross — diagnose the gross-up direction.
        if (
            is_agency
            and agency_fee > 0
            and any(_rates_match(expected / (1 - agency_fee), g) for g in etere_rates)
        ):
            rec["ok"] = False
            rate_findings.append(
                f"rate ${io_rate:,.2f} → Etere has ${expected / (1 - agency_fee):,.2f}, "
                f"~1/(1-{agency_fee:.0%}) too high (grossed up one time too many)"
            )
        elif (
            is_agency
            and agency_fee > 0
            and any(_rates_match(expected * (1 - agency_fee), g) for g in etere_rates)
        ):
            rec["ok"] = False
            rate_findings.append(
                f"rate ${io_rate:,.2f} → Etere has ${expected * (1 - agency_fee):,.2f}, "
                f"~(1-{agency_fee:.0%}) too low (net rate never grossed up)"
            )
        else:
            rec["ok"] = False
            rate_findings.append(
                f"rate ${io_rate:,.2f} (expected gross ${expected:,.2f}) not scheduled in Etere"
            )
    if rate_findings:
        rec["messages"].append("Rate mismatch: " + "; ".join(rate_findings))
    rec["detail"]["io_rates"] = io_rates
    rec["detail"]["etere_rates"] = etere_rates

    # ── Paid-spot-count check: revision or partial entry. Bonus counts are
    #    unreliable on many IOs, so paid is the hard check, bonus a soft note. ─
    io_paid = sum(
        int(ln.get("total_spots") or 0)
        for ln in lines
        if not ln.get("is_bonus") and (ln.get("rate") or 0) > 0
    )
    etere_paid = sum(1 for s in spots if s.gross_rate > 0)
    rec["detail"]["io_paid_spots"] = io_paid
    rec["detail"]["etere_paid_spots"] = etere_paid
    if io_paid > 0 and io_paid != etere_paid:
        rec["ok"] = False
        rec["messages"].append(
            f"Spot-count gap: IO ordered {io_paid} paid spot(s), Etere scheduled "
            f"{etere_paid} (revision or partial entry — confirm which is right)"
        )

    # ── Missing-market check ─────────────────────────────────────────────────
    io_markets = {
        (ln.get("market") or "").strip().upper() for ln in lines if (ln.get("market") or "").strip()
    }
    etere_markets = {(s.market or "").strip().upper() for s in spots if (s.market or "").strip()}
    if io_markets:
        missing = sorted(io_markets - etere_markets)
        if missing:
            rec["ok"] = False
            rec["messages"].append(
                f"Missing market(s): IO ordered {', '.join(missing)} but Etere "
                f"scheduled none (has: {', '.join(sorted(etere_markets)) or 'none'})"
            )

    return rec


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────


def generate_excel(
    header: CsvHeader,
    spots: List[SpotRow],
    user_inputs: dict,
    raw_csv: bytes = b"",
    io_detail: dict = None,
    validation_out: Optional[dict] = None,
    production: bool = False,
) -> bytes:
    """Generate backwrite Excel from template and return raw bytes.

    ``production=True`` writes a PRODUCTION backwrite (Lee 2026-11-25): each
    ``SpotRow`` is one charge, not an airing (see ``backwrite.production``). The
    bill code gets `` PRODUCTION``, every Run Sheet row is a ``PRD`` /
    ``BILLING LINE`` row with no times and no length, and each charge is one
    1 x amount line on the Sales Confirmation.

    If ``validation_out`` (a dict) is provided, it is populated with a totals
    reconciliation: gross & net computed three ways (run sheet / SC lines /
    monthly breakdown). ``validation_out["ok"]`` is False when they disagree,
    with human-readable ``messages`` describing each mismatch and by how much.
    """
    billing_type = user_inputs.get("billing_type", "Broadcast")
    agency_flag = _canon_agency(user_inputs.get("agency_flag", "Agency"))
    agency_fee = float(user_inputs.get("agency_fee", 0.15) or 0)
    sales_person = user_inputs.get("sales_person", "")
    revenue_type = user_inputs.get("revenue_type", "Internal Ad Sales")
    affidavit = user_inputs.get("affidavit", "Y")
    estimate = user_inputs.get("estimate", "")
    estimate_run = user_inputs.get("estimate_run", "")
    contract = user_inputs.get("contract", "")
    revision = user_inputs.get("revision", "")

    is_agency = agency_flag == "Agency"
    bill_code = f"{header.agency}:{header.client}" if header.agency else header.client
    if production:
        bill_code = f"{bill_code} PRODUCTION"

    # Build a gross-up lookup so SC lines and totals match the run sheet.
    # gross_up_rates maps {csv_gross_rate_str: net_rate_str}; full gross = net / (1 - fee).
    _gross_up_map: dict = {}
    _gross_up_dict = user_inputs.get("gross_up_rates") or {}
    if _gross_up_dict and is_agency and (1 - agency_fee) > 0:
        _gross_up_map = {
            round(float(k), 4): float(v) / (1 - agency_fee) for k, v in _gross_up_dict.items()
        }
        # Also index by net rate so IO-sourced SC lines (which carry net rates,
        # not the CSV gross rates used as keys above) can resolve correctly.
        for _v in _gross_up_dict.values():
            _net = round(float(_v), 4)
            if _net not in _gross_up_map:
                _gross_up_map[_net] = float(_v) / (1 - agency_fee)

    def _grossed_up(rate: float) -> float:
        if not _gross_up_map:
            return rate
        return _gross_up_map.get(round(rate, 4), _gross_up_map.get(round(rate, 2), rate))

    # ── Per-spot run rows: try EtereBridge pipeline first ────────────────────
    run_rows: List[dict] = []
    if raw_csv:
        try:
            from .eterebridge_runner import run_eterebridge_pipeline

            eb_df = run_eterebridge_pipeline(raw_csv, user_inputs)
            if eb_df is not None and not eb_df.empty:
                run_rows = _eb_df_to_run_rows(eb_df, agency_fee, is_agency)
        except Exception as _eb_exc:
            print(f"[EtereBridge] Falling back to built-in pipeline: {_eb_exc}")

    if not run_rows:
        for s in spots:
            if billing_type == "Broadcast":
                month_date = compute_broadcast_month(s.air_date)
            else:
                month_date = date(s.air_date.year, s.air_date.month, 1)
            month_dt = datetime(month_date.year, month_date.month, month_date.day)
            broker_fees = round(s.gross_rate * agency_fee, 2) if is_agency else 0.0
            station_net = round(s.gross_rate - broker_fees, 2)
            run_rows.append(
                {
                    "bill_code": bill_code,
                    "air_date": s.air_date,
                    "day": s.air_date.strftime("%A"),
                    "time_in": _hhmm_to_timedelta(s.time_from),
                    "time_out": _hhmm_to_timedelta(s.time_to),
                    "length": timedelta(seconds=s.duration_s),
                    "media": s.copy_code,
                    "program": s.air_time,
                    "lang": detect_language(s.row_description),
                    "line": s.line_id,
                    "type": "BNS" if s.gross_rate == 0 else "COM",
                    "estimate": estimate,
                    "estimate_run": estimate_run,
                    "gross_rate": s.gross_rate,
                    "spot_value": s.gross_rate,
                    "month": month_dt,
                    "broker_fees": broker_fees,
                    "priority": 4,
                    "station_net": station_net,
                    "sales_person": sales_person,
                    "revenue_type": revenue_type,
                    "billing_type": billing_type,
                    "agency_flag": agency_flag,
                    "affidavit": affidavit,
                    "contract": contract,
                    "market": s.market,
                }
            )

    if production:
        # One row per charge, in the order given: no clock times, no length, the
        # charge description as the media, and the PRD type billing keys on.
        _zero = timedelta(0)
        for rr, s in zip(run_rows, spots):
            rr.update(
                time_in=_zero,
                time_out=_zero,
                length=_zero,
                media=s.row_description,
                program="BILLING LINE",
                # A Calendar row carries its own date as the month, as the airtime
                # rows do; a Broadcast row keeps the broadcast-month date.
                month=(
                    datetime(s.air_date.year, s.air_date.month, s.air_date.day)
                    if billing_type == "Calendar"
                    else rr["month"]
                ),
                lang=user_inputs.get("lang", ""),
                type="PRD",
            )

    # Apply gross-up to all run rows regardless of which path built them
    if _gross_up_map:
        for r in run_rows:
            grossed = _grossed_up(r["gross_rate"])
            if grossed != r["gross_rate"]:
                broker = round(grossed * agency_fee, 2) if is_agency else 0.0
                r["gross_rate"] = grossed
                r["spot_value"] = grossed
                r["broker_fees"] = broker
                r["station_net"] = round(grossed - broker, 2)

    # Ensure estimate_run is present on every run row (EtereBridge rows lack it)
    for rr in run_rows:
        rr.setdefault("estimate_run", estimate_run)

    # ── Sales Confirmation lines ──────────────────────────────────────────────
    if production:
        sc_lines = [
            {
                "line_number": i + 1,
                "date_range_start": s.air_date.strftime("%m/%d/%Y"),
                "date_range_end": s.air_date.strftime("%m/%d/%Y"),
                "spot_count": 1,
                "per": "Order",
                "weeks": 1,
                "line_description": s.row_description,
                "type": "PRD",
                "length": "",
                "gross_rate": s.gross_rate,
            }
            for i, s in enumerate(spots)
        ]
    elif io_detail and io_detail.get("lines"):
        sc_lines = _sc_lines_from_io(io_detail)
        for _ln in sc_lines:
            _ln["gross_rate"] = _grossed_up(_ln["gross_rate"])
        # Etere is authoritative for spot duration. If all spots share one duration,
        # override the IO-sourced length (which may reflect the original buy, not
        # the actual aired duration, e.g. :30 IO → :25 billboard spots in Etere).
        if spots:
            _spot_durations = {s.duration_s for s in spots}
            if len(_spot_durations) == 1:
                _d = next(iter(_spot_durations))
                _d = _d + 1 if _d % 5 == 4 else _d  # snap :14→:15, :29→:30, etc.
                for _ln in sc_lines:
                    _ln["length"] = f":{_d}"
        print(f"[backwrite] IO-sourced SC lines: {len(sc_lines)}")
    else:
        # Group by (description, rate): Etere splits one IO line across months/weeks
        # into separate contract lines with the same description — merge them back.
        # Rate is included so that two IO lines with identical daypart text but
        # different rates (e.g. two Vietnamese slots at $140 and $120) stay separate.
        _io_line_re = re.compile(r"^\(Line (\d+)\)")
        groups: Dict[tuple, List[SpotRow]] = OrderedDict()
        group_io_num: Dict[tuple, int] = {}
        for s in spots:
            stripped = _strip_line_prefix(s.row_description)
            key = (stripped, round(s.gross_rate, 4))
            groups.setdefault(key, []).append(s)
            if key not in group_io_num:
                m = _io_line_re.match(s.row_description)
                group_io_num[key] = int(m.group(1)) if m else 9999

        # Sort by extracted IO line number (integer).  Groups without a (Line N)
        # prefix get 9999 and sort to the end.  Python's stable sort preserves
        # relative run-sheet order within the 9999 bucket.
        groups_items = sorted(groups.items(), key=lambda kv: group_io_num[kv[0]])

        sc_lines: List[dict] = []
        for idx, ((desc, _rate), group) in enumerate(groups_items):
            d_start = min(s.air_date for s in group)
            d_end = max(s.air_date for s in group)
            total_spots = len(group)
            spw = total_spots
            weeks = 1
            per = "Order"
            first = group[0]
            sc_lines.append(
                {
                    "line_number": idx + 1,
                    "date_range_start": d_start.strftime("%m/%d/%Y"),
                    "date_range_end": d_end.strftime("%m/%d/%Y"),
                    "spot_count": spw,
                    "per": per,
                    "weeks": weeks,
                    "line_description": desc,
                    "type": "BNS" if first.gross_rate == 0 else "COM",
                    "length": f":{first.duration_s}",
                    "gross_rate": _grossed_up(first.gross_rate),
                }
            )

    # ── Single-value context ──────────────────────────────────────────────────
    total_gross = sum(_grossed_up(s.gross_rate) for s in spots) if spots else 0.0
    total_net = total_gross * (1 - agency_fee) if is_agency else total_gross
    markets = sorted(set(s.market for s in spots))
    d_start_all = min(s.air_date for s in spots) if spots else date.today()
    d_end_all = max(s.air_date for s in spots) if spots else date.today()

    ctx: dict = {
        "agency": header.agency if agency_flag == "Agency" else header.client,
        "client": header.client,
        "contract_code": header.contract_code,
        "description": header.description,
        "estimate": estimate,
        "address": user_inputs.get("address") or header.address,
        "billing_type": billing_type,
        "city": user_inputs.get("city") or header.city,
        "order_date": user_inputs.get("order_date")
        or f"{date.today().month}/{date.today().day}/{date.today().year}",
        "contract": contract,
        "sales_person": sales_person,
        "revenue_type": revenue_type,
        "agency_flag": agency_flag,
        "affidavit": affidavit,
        "date_range_start": d_start_all.strftime("%m/%d/%Y"),
        "date_range_end": d_end_all.strftime("%m/%d/%Y"),
        "spot_count": len(spots),
        "total_gross": total_gross,
        "total_net": total_net,
        "market": ", ".join(markets),
        "bill_code": bill_code,
        # Contact / address fields supplied by user (or pre-filled from existing order)
        "contact_person": user_inputs.get("contact_person", ""),
        "phone": _phone_to_int(user_inputs.get("phone", "")),
        "fax": _phone_to_int(user_inputs.get("fax", "")),
        "email_1": user_inputs.get("email_1", ""),
        "email_2": user_inputs.get("email_2", ""),
        "email_3": user_inputs.get("email_3", ""),
        "email_4": user_inputs.get("email_4", ""),
        "state": user_inputs.get("state", ""),
        "zip": user_inputs.get("zip", ""),
        "notes": user_inputs.get("notes", "").replace("\r\n", "\n").replace("\r", "\n"),
        "revision": revision,
        "per": "Wk",
    }

    # ── Load template and fill ────────────────────────────────────────────────
    wb = openpyxl.load_workbook(str(TEMPLATE_PATH))
    # Clear hyperlinks (e.g. mailto: links in email cells) so placeholders are visible
    for ws_name in wb.sheetnames:
        for row in wb[ws_name].iter_rows():
            for cell in row:
                if cell.hyperlink:
                    cell.hyperlink = None
                if isinstance(cell.value, str) and cell.value.lower().startswith("mailto:"):
                    cell.value = ""
    # Monthly totals for Sales Confirmation breakdown
    _mg: dict = defaultdict(float)
    for rr in run_rows:
        m = rr.get("month")
        if isinstance(m, datetime):
            # Key on the first of the month so Dec-26 and Jan-27 sort and
            # label correctly; the label is derived at write time. Calendar
            # rows carry the air date here, so never key on the value as-is.
            _mg[_month_key(m)] += rr.get("gross_rate", 0) or 0
    # Full precision — the Sales Confirmation breakdown writes gross as-is and
    # derives net + totals with Excel formulas, so nothing rounds until display.
    monthly_gross = {k: v for k, v in _mg.items()}
    monthly_net = {k: v * (1 - agency_fee) for k, v in monthly_gross.items()}

    _fill_sales_confirmation(
        wb["Sales Confirmation"], ctx, sc_lines, monthly_gross, monthly_net, agency_fee
    )
    if not is_agency:
        _apply_direct_mode(wb["Sales Confirmation"])
    _fill_run_sheet(wb["Run Sheet"], run_rows, agency_fee=agency_fee, is_agency=is_agency)
    _fill_pivot(wb["Sheet1"], run_rows)

    # ── Totals reconciliation ─────────────────────────────────────────────────
    # Gross computed three ways; they must all agree. Divergence means either a
    # residual rounding issue or a structural one (e.g. a line whose
    # spots/week × weeks ≠ its actual spot count).
    if validation_out is not None:
        factor = (1 - agency_fee) if is_agency else 1.0
        g_run = sum(_grossed_up(s.gross_rate) for s in spots)
        g_sc = sum(
            ln.get("spot_count", 0) * ln.get("weeks", 1) * ln.get("gross_rate", 0)
            for ln in sc_lines
        )
        g_month = sum(monthly_gross.values())
        rec = {
            "ok": True,
            "gross": {
                "run_sheet": round(g_run, 2),
                "sc_lines": round(g_sc, 2),
                "monthly": round(g_month, 2),
            },
            "net": {
                "run_sheet": round(g_run * factor, 2),
                "sc_lines": round(g_sc * factor, 2),
                "monthly": round(g_month * factor, 2),
            },
            "messages": [],
        }
        eps = 0.01
        checks = [
            ("Gross", "run sheet", g_run, "SC lines", g_sc),
            ("Gross", "run sheet", g_run, "monthly breakdown", g_month),
            ("Net", "run sheet", g_run * factor, "SC lines", g_sc * factor),
            ("Net", "run sheet", g_run * factor, "monthly breakdown", g_month * factor),
        ]
        for label, a_name, a_val, b_name, b_val in checks:
            if abs(a_val - b_val) > eps:
                rec["ok"] = False
                rec["messages"].append(
                    f"{label}: {a_name} ${a_val:,.2f} vs {b_name} ${b_val:,.2f} "
                    f"(off ${abs(a_val - b_val):,.2f})"
                )
        validation_out.update(rec)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
