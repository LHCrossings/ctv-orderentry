"""A Daviselen flight that crosses New Year: the PERIOD line dates only the FIRST week column.

Toyota 1776-1779 (DEC28/26 - JAN31/27) entered every January week as January 2026, so lines
ended before they began and nothing could place (Lee 12/10/2026).
"""

import sys
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in [str(_root), str(_root / "src"), str(_root / "browser_automation")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation.parsers import daviselen_parser as dp  # noqa: E402

_PDF = _root / "tests" / "fixtures" / "daviselen" / "toyota_1776_dec28_jan31.pdf"

_HEADER = (
    "PERIOD FROM {period}\nAD {months}\nLINE# DAY(S) TIME PROGRAM SIZE DP {days} TOT COST/TAX\n"
)


@pytest.fixture(scope="module")
def real(real_pdfplumber):
    dp.pdfplumber = real_pdfplumber  # the module bound conftest's mock at import
    try:
        yield real_pdfplumber
    finally:
        dp.pdfplumber = sys.modules["pdfplumber"]


def test_january_columns_after_december_are_next_year():
    text = _HEADER.format(
        period="DEC28/26 TO JAN31/27", months="DEC JAN JAN JAN JAN", days="28 04 11 18 25"
    )
    assert dp._extract_week_dates(text) == [
        "12/28/2026",
        "01/04/2027",
        "01/11/2027",
        "01/18/2027",
        "01/25/2027",
    ]


def test_a_flight_inside_one_year_is_unchanged():
    text = _HEADER.format(
        period="JAN26/26 TO FEB22/26", months="JAN FEB FEB FEB", days="26 02 09 16"
    )
    assert dp._extract_week_dates(text) == ["01/26/2026", "02/02/2026", "02/09/2026", "02/16/2026"]


def test_a_week_outside_the_period_refuses():
    with pytest.raises(ValueError, match="outside the order period"):
        dp._check_week_dates(["12/28/2026", "01/04/2026"], "12/28/2026", "01/31/2027")
    dp._check_week_dates(["12/28/2026", "01/04/2027"], "12/28/2026", "01/31/2027")


def test_toyota_1776_every_range_is_inside_the_flight_and_ends_after_it_starts(real):
    from datetime import datetime

    order = dp.parse_daviselen_pdf(str(_PDF))
    assert (order.flight_start, order.flight_end) == ("12/28/2026", "01/31/2027")
    assert order.week_start_dates[1:] == ["01/04/2027", "01/11/2027", "01/18/2027", "01/25/2027"]
    lo, hi = (datetime.strptime(d, "%m/%d/%Y") for d in (order.flight_start, order.flight_end))
    spots = 0
    for line in order.lines:
        for g in dp.analyze_weekly_distribution(
            line.weekly_spots, order.week_start_dates, order.flight_end
        ):
            start, end = (datetime.strptime(g[k], "%m/%d/%Y") for k in ("start_date", "end_date"))
            assert lo <= start <= end <= hi, (line.line_number, g)
            spots += g["spots"]
    assert spots == 42  # the IO's CLAN TOT


def test_shared_consolidate_weeks_dates_a_year_less_december_week_before_a_january_end():
    """The shared helper gave year-less weeks the flight END's year: 'Dec 28' on a flight
    ending 1/31/2027 became 12/28/2027 (Intertrend, SAGENT, GaleForce and RPM pass this shape)."""
    from browser_automation.etere_client import EtereClient

    ranges = EtereClient.consolidate_weeks([1, 1, 1], ["Dec 28", "Jan 4", "Jan 11"], "01/31/2027")
    assert [(r["start_date"], r["end_date"]) for r in ranges] == [("12/28/2026", "01/17/2027")]
    same_year = EtereClient.consolidate_weeks([2, 2], ["Apr 27", "May 4"], "05/10/2026")
    assert [(r["start_date"], r["end_date"]) for r in same_year] == [("04/27/2026", "05/10/2026")]
