"""The year of a traffic date that the document prints as month/day only.

Traffic instructions arrive shortly before their flight, or a few days into it.
They never arrive a year late: nobody drops January 2026 traffic in December 2026
(Lee, 2026-12-17). So a month/day is the nearest occurrence that is not more than
``GRACE_DAYS`` in the past: a "1/4" read on 12/17/2026 is 1/4/2027, and a "12/29"
read on 1/2/2027 is 12/29/2026.

A parser whose document PRINTS the year does not use this: a stated year is the
document's own value.
"""

from __future__ import annotations

import datetime
from typing import Optional

GRACE_DAYS = 31


def infer_year(month: int, day: int, today: Optional[datetime.date] = None) -> int:
    """The year in which month/day falls, by the rule above."""
    today = today or datetime.date.today()
    earliest = today - datetime.timedelta(days=GRACE_DAYS)
    for year in (today.year - 1, today.year, today.year + 1, today.year + 2):
        try:
            candidate = datetime.date(year, month, day)
        except ValueError:  # 2/29 in a year that is not a leap year
            continue
        if candidate >= earliest:
            return year
    raise ValueError(f"{month}/{day} is not a date")
