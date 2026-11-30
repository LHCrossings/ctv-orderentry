"""The last range of an H/L line ends with its last counted week, not with the flight header.

H/L estimate 13938 (contract 3138): week columns 11/2, 11/9, 11/16, 11/23 and a flight end of
12/6. The last range took the flight end, so 16 M-F spots ordered for two weeks were spread
over three and 6 of them, plus 7 added-value spots, sat in a week with no order (Lee 11/30).
"""

from browser_automation.parsers.hl_parser import analyze_weekly_distribution


def test_flight_end_past_the_last_week_column_does_not_stretch_the_range():
    ranges = analyze_weekly_distribution([0, 6, 8, 8], "11/02/2026", "12/06/2026")
    assert [(r["start_date"], r["end_date"], r["spots"]) for r in ranges] == [
        ("11/09/2026", "11/15/2026", 6),
        ("11/16/2026", "11/29/2026", 16),
    ]


def test_flight_end_inside_the_last_week_still_caps_the_range():
    ranges = analyze_weekly_distribution([3, 3], "01/05/2026", "01/16/2026")
    assert ranges[-1]["end_date"] == "01/16/2026"


def test_flight_end_on_the_last_week_boundary_is_unchanged():
    ranges = analyze_weekly_distribution([0, 0, 3, 3], "01/05/2026", "02/01/2026")
    assert [(r["start_date"], r["end_date"]) for r in ranges] == [("01/19/2026", "02/01/2026")]
