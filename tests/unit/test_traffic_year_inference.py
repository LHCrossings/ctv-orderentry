"""A traffic date printed as month/day takes the nearest year that is not more than a
month in the past (Lee, 2026-12-17: "we would never drop January 2026 traffic in
December 2026, so we can assume it's 2027").

The fixture is the real Better Sleep "week of Mon 01/04/27" Tatari sheet, dropped on
12/17/2026: the parser dated its flight 1/4/2026 - 1/10/2026, where no spot exists.
"""

import datetime
import sys
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in (_root, _root / "browser_automation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from browser_automation.parsers import rpm_traffic_parser as rpm  # noqa: E402
from browser_automation.parsers import tatari_traffic_parser as ttp  # noqa: E402
from browser_automation.parsers.traffic_dates import infer_year  # noqa: E402

FIXTURE = _root / "tests" / "fixtures" / "tatari" / "better_sleep_week_of_01-04-27.pdf"
D = datetime.date


@pytest.mark.parametrize(
    "month, day, today, year",
    [
        (1, 4, D(2026, 12, 17), 2027),  # the incident
        (12, 20, D(2026, 12, 17), 2026),  # this week
        (12, 1, D(2026, 12, 17), 2026),  # two weeks into its flight: still this year
        (11, 10, D(2026, 12, 17), 2027),  # more than a month late: the next one
        (12, 29, D(2027, 1, 2), 2026),  # dropped just after New Year
        (1, 4, D(2027, 1, 2), 2027),
        (2, 29, D(2027, 6, 1), 2028),  # only a leap year has the date
    ],
)
def test_infer_year(month, day, today, year):
    assert infer_year(month, day, today) == year


@pytest.fixture
def real_ttp(real_pdfplumber):
    ttp.pdfplumber = real_pdfplumber  # the module bound conftest's mock at import
    try:
        yield ttp
    finally:
        ttp.pdfplumber = sys.modules["pdfplumber"]


def test_the_january_sheet_dropped_in_december_is_next_january(real_ttp):
    instr = ttp.parse_tatari_traffic_pdf(FIXTURE.read_bytes(), today=D(2026, 12, 17))
    assert (instr.date_from_sql, instr.date_to_sql) == ("2027-01-04", "2027-01-10")
    assert len(instr.spots) == 11
    assert {(s.date_from_sql, s.date_to_sql) for s in instr.spots} == {("2027-01-04", "2027-01-10")}


def test_the_same_sheet_dropped_in_its_own_week_is_this_year(real_ttp):
    instr = ttp.parse_tatari_traffic_pdf(FIXTURE.read_bytes(), today=D(2027, 1, 6))
    assert (instr.date_from_sql, instr.date_to_sql) == ("2027-01-04", "2027-01-10")


def test_a_stated_year_is_not_overridden(real_ttp):
    instr = ttp.parse_tatari_traffic_pdf(FIXTURE.read_bytes(), year=2026, today=D(2026, 12, 17))
    assert instr.date_from_sql == "2026-01-04"


def test_a_new_year_week_keeps_one_flight_whichever_side_it_is_dropped_on():
    text = "Station: Crossings TV Advertiser: Woof Pet\n"
    tables = [
        [["Ad Name", "ISCI", "Duration", "Split"], ["Ad A", "WOOFA30H", "30s", "100%"]],
        [
            ["Description", "Buy Type", "Flight", "Days", "Start Time", "End Time"],
            ["N", "Everyday", "12/28 - 1/03", "Mon - Sun", "9:00 AM", "5:00 PM"],
        ],
    ]
    for today in (D(2026, 12, 17), D(2026, 12, 30), D(2027, 1, 2)):
        instr = ttp.build_instruction([(text, tables)], today=today)
        assert (instr.date_from_sql, instr.date_to_sql) == ("2026-12-28", "2027-01-03"), today


def test_rpm_end_date_uses_the_same_rule():
    assert rpm._parse_end_date("ASAP – 1/14", D(2026, 12, 17)) == "2027-01-14"
    # A sheet read a few days after its end date stays in this year.
    assert rpm._parse_end_date("ASAP – 12/14", D(2026, 12, 17)) == "2026-12-14"
    assert rpm._parse_end_date("ASAP – 6/14", D(2026, 6, 2)) == "2026-06-14"
