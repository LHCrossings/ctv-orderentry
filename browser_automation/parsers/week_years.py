"""The year of week columns and flight dates that an order prints as month/day only.

Two rules, used by every order parser whose document carries no year on the grid:

* ``roll_years`` - the columns of a grid ascend, so the year comes from position. A column
  whose month falls back by half a year or more from the column before it is after New
  Year (12/28 -> 1/4). A flight of 12/28/26 - 3/28/27 whose columns all took 2026 put
  contracts 3359/3360 (RPM, 2026-12-23) and 3296-3299 (Daviselen, 2026-12-10) in the
  wrong year. On a list that stays inside one year this changes nothing.

* ``guess_year`` - when the document prints no year at all, the first date is the
  occurrence nearest to today. For a week column, an occurrence that is a Monday and
  within half a year of today wins over a nearer one that is not (week columns are
  Mondays). Never a hard-coded year and never "the current year": a 1/4 order entered
  on 12/23 is next year's.

A parser whose document PRINTS the year uses that year for the date it is printed on.
"""

from __future__ import annotations

import datetime
from typing import Optional, Sequence, TypeVar

D = TypeVar("D", datetime.date, datetime.datetime)

FALL_BACK_MONTHS = 6
MONDAY_WITHIN_DAYS = 183


def roll_years(dates: Sequence[D]) -> list[D]:
    """Ascending month/day columns that were all given one year -> the year by position."""
    out: list[D] = []
    add = 0
    for d in dates:
        cand = _shift(d, add)
        # Roll only a column that is not already after the one before it, so a list whose
        # years are right (each date guessed on its own) is left as it is.
        if out and out[-1].month - d.month >= FALL_BACK_MONTHS and cand <= out[-1]:
            add += 1
            cand = _shift(d, add)
        out.append(cand)
    return out


def roll_years_back(dates: Sequence[D]) -> list[D]:
    """Columns that were all given the year of the flight END (or of a quarter): the
    columns ahead of New Year are in the year before (Dec 14, Dec 21, Jan 4 with an end in
    2027 -> 12/14/2026, 12/21/2026, 1/4/2027)."""
    out = list(dates)
    for k in range(len(out) - 1, 0, -1):
        if out[k - 1].month - out[k].month >= FALL_BACK_MONTHS and out[k - 1] >= out[k]:
            out[:k] = [_shift(d, -1) for d in out[:k]]
    return out


def roll_year_strings_back(dates: Sequence[str], fmt: str = "%m/%d/%Y") -> list[str]:
    """``roll_years_back`` for a list of date strings."""
    return _on_strings(roll_years_back, dates, fmt)


def roll_year_strings(dates: Sequence[str], fmt: str = "%m/%d/%Y") -> list[str]:
    """``roll_years`` for a list of date strings. A string that is not a date stays as it is."""
    return _on_strings(roll_years, dates, fmt)


def _on_strings(fn, dates: Sequence[str], fmt: str) -> list[str]:
    parsed: list[Optional[datetime.datetime]] = []
    for s in dates:
        try:
            parsed.append(datetime.datetime.strptime(s, fmt))
        except (ValueError, TypeError):
            parsed.append(None)
    rolled = iter(fn([p for p in parsed if p is not None]))
    return [s if p is None else next(rolled).strftime(fmt) for s, p in zip(dates, parsed)]


def end_not_before_start(start: D, end: D) -> D:
    """A flight end printed without a year: it is not before the start (11/15 - 1/31)."""
    return _shift(end, 1) if end < start else end


def guess_year(
    month: int,
    day: int,
    today: Optional[datetime.date] = None,
    prefer_monday: bool = True,
) -> int:
    """The year of a month/day when the document prints no year anywhere."""
    today = today or datetime.date.today()
    candidates = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            d = datetime.date(year, month, day)
        except ValueError:  # 2/29 in a year that is not a leap year
            continue
        away = abs((d - today).days)
        monday = prefer_monday and d.weekday() == 0 and away <= MONDAY_WITHIN_DAYS
        candidates.append((not monday, away, year))
    if not candidates:
        raise ValueError(f"{month}/{day} is not a date")
    return min(candidates)[2]


def _shift(d: D, years: int) -> D:
    if not years:
        return d
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 2/29
        return d.replace(year=d.year + years, day=28)
