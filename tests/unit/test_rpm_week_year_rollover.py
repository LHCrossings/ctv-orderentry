"""RPM: year-less week columns take their year from position (Thunder Valley 11146, 2026-12-23).

The flight is 12/28/26 to 3/28/27 and the columns run 12/28, 1/4 ... 3/22. Every column took
the flight start's year, so contracts 3359 and 3360 were entered on January to March 2026.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

_root = Path(__file__).parent.parent.parent
for _p in (_root, _root / "src", _root / "browser_automation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from browser_automation.parsers import rpm_parser  # noqa: E402
from browser_automation.parsers.rpm_parser import (  # noqa: E402
    _parse_week_header_dates,
    parse_rpm_pdf,
)

FIXTURES = _root / "tests" / "fixtures" / "rpm"
HEADER = (
    "Line Daypart (Program) Daypart Gross C/T Dur 12/28 1/4 1/11 1/18 1/25 2/1 2/8 2/15 2/22 "
    "3/1 3/8 3/15 3/22 Total Adults 35-64"
)


def test_columns_roll_the_year_at_new_year():
    dates = _parse_week_header_dates([HEADER], date(2026, 12, 28), date(2027, 3, 28))
    assert dates[0] == date(2026, 12, 28)
    assert dates[1] == date(2027, 1, 4)
    assert dates[-1] == date(2027, 3, 22)
    assert len(dates) == 13
    assert all(b - a == timedelta(days=7) for a, b in zip(dates, dates[1:]))
    assert all(d.weekday() == 0 for d in dates)


def test_one_year_flight_is_unchanged():
    line = "Line Daypart (Program) Daypart Gross C/T Dur 1/5 1/12 1/19 3/9 3/16 3/23 Total Adults"
    dates = _parse_week_header_dates([line], date(2026, 1, 5), date(2026, 3, 29))
    assert dates == (
        date(2026, 1, 5),
        date(2026, 1, 12),
        date(2026, 1, 19),
        date(2026, 3, 9),
        date(2026, 3, 16),
        date(2026, 3, 23),
    )


@pytest.mark.parametrize(
    "name, market, n_lines, spots, cost",
    [
        ("rpm_tvc_11146_cvc_2701.pdf", "CVC", 10, 150, 7500),
        ("rpm_tvc_11146_sfo_2701.pdf", "SFO", 9, 91, 12880),
    ],
)
def test_thunder_valley_11146_weeks_are_in_2027(
    name, market, n_lines, spots, cost, real_pdfplumber, monkeypatch
):
    monkeypatch.setattr(rpm_parser, "pdfplumber", real_pdfplumber)
    order, lines = parse_rpm_pdf(str(FIXTURES / name))
    assert order is not None
    assert order.market == market
    assert (order.flight_start, order.flight_end) == (date(2026, 12, 28), date(2027, 3, 28))
    assert len(lines) == n_lines
    assert sum(ln.total_spots for ln in lines) == spots
    assert sum(ln.rate * ln.total_spots for ln in lines) == cost
    assert len(order.week_dates) == 13
    assert order.week_dates[3] == date(2027, 1, 18)
    assert all(order.flight_start <= d <= order.flight_end for d in order.week_dates)
    # the first week with spots is 1/18/27
    for ln in lines:
        first = next(i for i, n in enumerate(ln.weekly_spots) if n)
        assert order.week_dates[first] == date(2027, 1, 18)
