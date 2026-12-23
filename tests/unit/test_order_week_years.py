"""Order parsers: a month/day with no year takes its year from position, never one year for
the whole grid (RPM 3359/3360 on 2026-12-23, Daviselen 3296-3299 on 2026-12-10).

Every parser here gave each week column, or both ends of a flight, the same year.
"""

import sys
from datetime import date, datetime
from pathlib import Path

import pytest

_root = Path(__file__).parent.parent.parent
for _p in (_root, _root / "src", _root / "browser_automation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from browser_automation.parsers import week_years as wy  # noqa: E402


# ── the shared rules ──────────────────────────────────────────────────────────
def test_roll_years_crosses_new_year():
    got = wy.roll_years(
        [date(2026, 12, 21), date(2026, 12, 28), date(2026, 1, 4), date(2026, 3, 22)]
    )
    assert got == [date(2026, 12, 21), date(2026, 12, 28), date(2027, 1, 4), date(2027, 3, 22)]


def test_roll_years_leaves_one_year_alone():
    one_year = [date(2026, 1, 5), date(2026, 1, 12), date(2026, 3, 9), date(2026, 12, 28)]
    assert wy.roll_years(one_year) == one_year
    # a column misread as slightly earlier is not a New Year
    noisy = [date(2026, 4, 13), date(2026, 4, 2), date(2026, 4, 27)]
    assert wy.roll_years(noisy) == noisy


def test_roll_years_leaves_right_years_alone():
    right = [date(2026, 12, 28), date(2027, 1, 4)]
    assert wy.roll_years(right) == right


def test_roll_years_back_from_the_end_year():
    got = wy.roll_years_back([date(2027, 12, 14), date(2027, 12, 21), date(2027, 1, 4)])
    assert got == [date(2026, 12, 14), date(2026, 12, 21), date(2027, 1, 4)]
    one_year = [date(2027, 1, 4), date(2027, 1, 11)]
    assert wy.roll_years_back(one_year) == one_year


def test_roll_year_strings_keeps_what_is_not_a_date():
    assert wy.roll_year_strings(["12/28/2026", "", "01/04/2026"]) == [
        "12/28/2026",
        "",
        "01/04/2027",
    ]


@pytest.mark.parametrize(
    "month, day, today, monday, expected",
    [
        (1, 4, date(2026, 12, 23), True, 2027),  # next year's order entered in December
        (12, 28, date(2027, 1, 3), True, 2026),  # last week's column read after New Year
        (3, 16, date(2027, 3, 20), True, 2027),  # a Monday a year back does not win from afar
        (1, 5, date(2026, 2, 1), True, 2026),
        (6, 8, date(2027, 5, 1), True, 2027),
        (5, 1, date(2026, 12, 23), False, 2027),
    ],
)
def test_guess_year(month, day, today, monday, expected):
    assert wy.guess_year(month, day, today, prefer_monday=monday) == expected


# ── each parser ───────────────────────────────────────────────────────────────
def test_opad_week_columns_roll():
    from browser_automation.parsers.opad_parser import _extract_week_dates

    text = "Flight Date: 12/14/2026 - 1/10/2027\n# of SPOTS PER WEEK 12/14 12/21 12/28 1/4 Total STN Gross"
    assert _extract_week_dates(text) == ["12/14/2026", "12/21/2026", "12/28/2026", "01/04/2027"]


def test_charmaine_columns_and_flight_roll():
    from browser_automation.parsers.charmaine_parser import (
        parse_flight_dates,
        parse_week_column_dates,
    )

    cols = parse_week_column_dates(["21-Dec", "28-Dec", "4-Jan", "11-Jan"], 2026)
    assert [c.start_date for c in cols] == ["12/21/2026", "12/28/2026", "01/04/2027", "01/11/2027"]
    assert parse_flight_dates("Week of 12/21 through January 17", 2026) == (
        "12/21/2026",
        "01/17/2027",
    )
    assert parse_flight_dates("Flight Dates 3/4 through 3/17", 2026) == ("03/04/2026", "03/17/2026")


def test_charmaine_year_when_the_document_prints_none(monkeypatch):
    from browser_automation.parsers import charmaine_parser as cp

    monkeypatch.setattr(cp, "guess_year", lambda m, d: wy.guess_year(m, d, date(2026, 12, 23)))
    assert cp._year_for_columns(["4-Jan", "11-Jan"], 2026, year_printed=False) == 2027
    assert cp._year_for_columns(["4-Jan", "11-Jan"], 2026, year_printed=True) == 2026


def test_hl_bdr_week_columns_roll():
    from browser_automation.parsers.hl_bdr_parser import _week_col_to_date

    full = wy.roll_year_strings([_week_col_to_date(d, 2026) for d in ("12/21", "12/28", "1/4")])
    assert full == ["12/21/2026", "12/28/2026", "01/04/2027"]


def test_impact_q1_december_column_is_the_year_before():
    from browser_automation.parsers.impact_parser import (
        _week_dates_full,
        analyze_weekly_distribution,
    )

    assert _week_dates_full(["28-Dec", "4-Jan", "11-Jan"], 2027) == [
        "12/28/2026", "01/04/2027", "01/11/2027",
    ]  # fmt: skip
    assert _week_dates_full(["12-Jan", "19-Jan", "2-Feb"], 2026) == [
        "01/12/2026", "01/19/2026", "02/02/2026",
    ]  # fmt: skip
    ranges = analyze_weekly_distribution([2, 2, 2], ["28-Dec", "4-Jan", "11-Jan"], year=2027)
    assert ranges[0]["start_date"] == "12/28/2026"
    assert ranges[-1]["end_date"] == "01/17/2027"


def test_misfit_weeks_from_the_order_date():
    from browser_automation.parsers.misfit_parser import week_dates_full

    assert week_dates_full(["21-Dec", "28-Dec", "4-Jan"], "12/10/2026") == [
        "12/21/2026", "12/28/2026", "01/04/2027",
    ]  # fmt: skip
    assert week_dates_full(["4-Jan", "11-Jan"], "12/20/2026") == ["01/04/2027", "01/11/2027"]
    assert week_dates_full(["26-Jan", "2-Feb"], "1/7/2026") == ["01/26/2026", "02/02/2026"]


def test_sagent_columns_ahead_of_new_year_are_the_year_before():
    from browser_automation.parsers.sagent_parser import analyze_weekly_distribution

    ranges = analyze_weekly_distribution(
        [3, 3, 3, 2], ["Dec 14", "Dec 21", "Dec 28", "Jan 4"], "01/10/2027"
    )
    assert ranges[0]["start_date"] == "12/14/2026"
    assert ranges[0]["end_date"] == "01/03/2027"
    assert ranges[1]["start_date"] == "01/04/2027"
    assert ranges[1]["end_date"] == "01/10/2027"


def test_tcaa_av_flight_end_rolls_and_no_year_is_guessed(monkeypatch):
    from browser_automation.parsers import tcaa_av_parser as tp

    assert tp._parse_flight_dates("Dec 15th through Jan 10", 2026) == ("12/15/2026", "01/10/2027")
    assert tp._parse_flight_dates("May 1st through May 31", 2026) == ("05/01/2026", "05/31/2026")
    monkeypatch.setattr(
        tp,
        "guess_year",
        lambda m, d, prefer_monday=True: wy.guess_year(m, d, date(2027, 4, 20), prefer_monday),
    )
    assert tp._parse_flight_dates("May 1st through May 31", None) == ("05/01/2027", "05/31/2027")


def test_polaris_flight_end_is_not_before_the_start():
    from browser_automation.parsers.polaris_parser import _parse_flight_dates

    assert _parse_flight_dates("12/28-1/3", 2026) == ("12/28/2026", "1/3/2027")
    assert _parse_flight_dates("4/16 THROUGH 4/20", 2026) == ("4/16/2026", "4/20/2026")


def test_rwny_months_roll():
    from browser_automation.parsers.rwny_parser import _build_month_columns, _parse_flight_range

    assert _parse_flight_range("November 15 through January 31", 2026) == (
        "11/15/2026",
        "01/31/2027",
    )
    assert _parse_flight_range("November through January", 2026) == ("11/01/2026", "01/31/2027")
    assert _parse_flight_range("May 15 through June 30", 2026) == ("05/15/2026", "06/30/2026")
    cols = _build_month_columns(["November", "December", "January"], "11/15/2026", 2026)
    assert [(c.start_date, c.end_date) for c in cols] == [
        ("11/15/2026", "11/30/2026"),
        ("12/01/2026", "12/31/2026"),
        ("01/01/2027", "01/31/2027"),
    ]


def test_imprenta_columns_roll(monkeypatch):
    from browser_automation.parsers import imprenta_parser as ip

    monkeypatch.setattr(ip, "guess_year", lambda m, d: wy.guess_year(m, d, date(2026, 12, 23)))
    seq = wy.roll_years([ip._parse_pdf_date(t) for t in ("21-Dec", "28-Dec", "4-Jan")])
    assert seq == [date(2026, 12, 21), date(2026, 12, 28), date(2027, 1, 4)]
    assert all((b - a).days == 7 for a, b in zip(seq, seq[1:]))


def test_fightthebite_has_no_fixed_year():
    import inspect

    from browser_automation.parsers import fightthebite_parser as fp

    src = inspect.getsource(fp._parse_pdf)
    assert "guess_year" in src and "roll_years" in src
    weeks = wy.roll_years([fp._parse_pdf_date(t, 2027) for t in ("7-Jun", "14-Jun")])
    assert weeks == [datetime(2027, 6, 7), datetime(2027, 6, 14)]


def test_lexus_december_header_in_a_january_month():
    from browser_automation.parsers.lexus_parser import resolve_week_dates

    got = resolve_week_dates("Jan-27", ["12/28", "1/4"])
    assert got[0][0] == date(2026, 12, 28)
    assert got[1][0] == date(2027, 1, 4)
