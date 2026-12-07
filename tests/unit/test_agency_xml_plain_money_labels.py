"""A proposal grid without the template's money labels still exports.

Charmaine's H&L / NCDA sample avails (2026-12-07) was built from the Crispin
template with the labels cut down: the rate column reads 'GROSS', the line
amount reads 'GROSS', the market is a 'Market' header cell, and the January
2027 week columns were typed as 1/4/2026 (Sundays, before the sheet's date).
The page answered "Crispin parser: missing 'disc' column in header row".
"""

from __future__ import annotations

import shutil
import sys
from datetime import date
from pathlib import Path

import openpyxl
import pytest

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from browser_automation.generators import agency_xml_export as ax
from browser_automation.parsers.crispin_parser import _repair_week_years, parse_crispin_xlsx

FIX = Path(__file__).resolve().parents[1] / "fixtures"
SHEET = FIX / "charmaine_proposal" / "sample_avails_hl_ncda.xlsx"
BAAQMD = FIX / "crispin" / "proposal_baaqmd_2026_rev1.xlsm"


def test_sheet_reads_with_rate_and_amount_named_by_position():
    o = parse_crispin_xlsx(str(SHEET))
    assert [ln.rate for ln in o.lines] == [65, 65, 65, 65, 50, 0]
    assert sum(ln.total_spots for ln in o.paid_lines) == 100
    assert sum(ln.total_spots for ln in o.bonus_lines) == 55
    assert round(sum(ln.rate * ln.total_spots for ln in o.lines), 2) == 6275.00
    assert o.market_code == "CVC" and o.market_label == "Sacramento"
    assert o.agency == "H&L Partners" and o.order_date == date(2026, 12, 4)


def test_week_years_are_corrected_and_said():
    o = parse_crispin_xlsx(str(SHEET))
    assert o.week_dates == [date(2027, 1, 4 + 7 * i) for i in range(4)] + [date(2027, 2, 1)]
    pv = ax.build_preview(o, ax.default_header(o))
    assert (pv.flight_start, pv.flight_end) == (date(2027, 1, 4), date(2027, 2, 7))
    assert any("1/4/2026" in n and "1/4/2027" in n for n in pv.notes)


def test_export_is_schema_valid():
    o = parse_crispin_xlsx(str(SHEET))
    h = ax.default_header(o)
    h.call_letters = "KBTV"
    xml = ax.export_proposal(o, h)
    assert ax.validate_proposal_xml(xml) == []
    assert xml.count(b"<AvailLineWithDetailedPeriods>") == 6


def test_repair_is_a_no_op_on_monday_columns_and_on_the_template():
    mondays = [date(2027, 1, 4), date(2027, 1, 11)]
    assert _repair_week_years(mondays, date(2026, 12, 4)) == (mondays, [])
    assert parse_crispin_xlsx(str(BAAQMD)).notes == []


def test_non_monday_columns_that_no_year_shift_explains_are_kept_with_a_note():
    tues = [date(2027, 1, 5), date(2027, 1, 12)]
    out, notes = _repair_week_years(tues, date(2026, 12, 4))
    assert out == tues and "not a Monday" in notes[0]


def _copy_with(tmp_path, edits):
    dst = tmp_path / "t.xlsx"
    shutil.copy(SHEET, dst)
    wb = openpyxl.load_workbook(dst)
    ws = wb.active
    for cell, value in edits.items():
        ws[cell] = value
    wb.save(dst)
    return str(dst)


def test_no_rate_column_refuses_in_words_the_ae_can_act_on(tmp_path):
    with pytest.raises(ValueError, match="no rate column"):
        parse_crispin_xlsx(_copy_with(tmp_path, {"E15": "Price each"}))


def test_a_wrong_column_read_as_the_rate_fails_the_amount_check(tmp_path):
    with pytest.raises(ValueError, match="refusing"):
        parse_crispin_xlsx(_copy_with(tmp_path, {"E16": 60}))
