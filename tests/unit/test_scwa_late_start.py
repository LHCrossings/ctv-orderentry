"""SCWA late-order handling (Lee, 2026-12-07).

A late start does not reduce a monthly line's spots: the line opens on the
answered date, keeps every spot, and its max/day is recalculated over the
eligible days that remain. A line with no eligible day left is reported and
needs an explicit "y". The gather preview and the writer share `_line_plan`.
"""

import sys
from datetime import date
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation import scwa_automation as sa  # noqa: E402
from browser_automation.parsers.scwa_parser import SCWALine, SCWAOrder  # noqa: E402


def _line(block, start, end, spots, rate=25.0):
    return SCWALine(language_block=block, fix_ros="ROS", duration_seconds=30,
                    start_date=start, end_date=end, spot_type="COM",
                    total_spots=spots, rate=rate)


def _order(*lines):
    return SCWAOrder(advertiser="Sacramento County Water Agency", contact="C", email="e@x",
                     campaign="26'April", market="CVC", billing_cycle="Calendar",
                     lines=list(lines))


APRIL = _order(
    _line("Chinese (Mandarin /Cantonese, excluding Children)", "04/01/2026", "04/30/2026", 40),
    _line("Filipino", "04/01/2026", "04/30/2026", 30),
    _line("Hmong", "04/01/2026", "04/30/2026", 8),
)


def test_on_time_order_is_unchanged():
    plan, notes = sa._line_plan(APRIL, None)
    assert notes == []
    assert [(p["date_from"], p["date_to"], p["total_spots"], p["max_daily"]) for p in plan] == [
        (date(2026, 4, 1), date(2026, 4, 30), 40, 2),   # 30 days
        (date(2026, 4, 1), date(2026, 4, 30), 30, 1),
        (date(2026, 4, 1), date(2026, 4, 30), 8, 1),    # 8 Sa/Su days
    ]
    assert not any(p["moved"] for p in plan)
    same, _ = sa._line_plan(APRIL, date(2026, 4, 1))
    assert same == plan


def test_late_start_keeps_every_spot_and_raises_the_cap():
    plan, notes = sa._line_plan(APRIL, date(2026, 4, 20))   # Monday; 11 days left
    assert notes == []
    assert sum(p["total_spots"] for p in plan) == 78
    assert all(p["date_from"] == date(2026, 4, 20) and p["moved"] for p in plan)
    by = {p["label"]: p for p in plan}
    assert (by["Chinese"]["active_days"], by["Chinese"]["max_daily"]) == (11, 4)
    assert (by["Filipino"]["active_days"], by["Filipino"]["max_daily"]) == (11, 3)
    assert (by["Hmong"]["active_days"], by["Hmong"]["max_daily"]) == (2, 4)   # 4/25, 4/26


@pytest.mark.parametrize("start", [date(2026, 4, d) for d in range(1, 31)])
def test_every_planned_line_can_hold_its_spots(start):
    plan, _ = sa._line_plan(APRIL, start)
    for p in plan:
        assert p["max_daily"] * p["active_days"] >= p["total_spots"]
        assert p["date_from"] <= p["date_to"]


def test_line_with_no_day_left_is_reported_not_entered():
    plan, notes = sa._line_plan(APRIL, date(2026, 4, 27))   # Mon-Thu left: no Sa/Su
    assert [p["label"] for p in plan] == ["Chinese", "Filipino"]
    assert len(notes) == 1 and "8 spot(s) dropped: Hmong" in notes[0]


def test_start_in_the_second_month_drops_the_first_and_moves_only_the_second():
    order = _order(
        _line("Vietnamese", "08/01/2026", "08/31/2026", 20),
        _line("Vietnamese", "09/01/2026", "09/30/2026", 20),
        _line("Filipino", "09/15/2026", "09/30/2026", 10),
    )
    plan, notes = sa._line_plan(order, date(2026, 9, 10))
    assert len(notes) == 1 and "08/01/2026" in notes[0]
    assert [(p["line_idx"], p["date_from"], p["moved"]) for p in plan] == [
        (1, date(2026, 9, 10), True),
        (2, date(2026, 9, 15), False),   # opens after the new start: untouched
    ]


def test_unknown_language_block_is_a_note():
    plan, notes = sa._line_plan(_order(_line("Klingon", "04/01/2026", "04/30/2026", 5)), None)
    assert plan == [] and "unknown language block" in notes[0]


# ── gather ──────────────────────────────────────────────────────────────────


def _gather(monkeypatch, start, answers):
    monkeypatch.setattr(sa, "parse_scwa_pdf", lambda _p: APRIL)
    monkeypatch.setattr(sa, "_lookup_customer", lambda _a: 123)
    monkeypatch.setattr(sa, "confirm_start_date", lambda fs, fe: start)
    import browser_automation.line_language as ll
    monkeypatch.setattr(ll, "confirm_line_languages", lambda rows: ["x"] * len(rows))
    it = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(it))
    return sa.gather_scwa_inputs("x.pdf")


def test_gather_passes_the_answered_start_to_the_writer(monkeypatch):
    out = _gather(monkeypatch, date(2026, 4, 20), ["", "", ""])
    assert out["start_date_override"] == "04/20/2026"


def test_gather_stops_unless_undeliverable_spots_are_accepted(monkeypatch):
    assert _gather(monkeypatch, date(2026, 4, 27), ["n"]) is None
    out = _gather(monkeypatch, date(2026, 4, 27), ["y", "", "", ""])
    assert out["start_date_override"] == "04/27/2026"


def test_writer_walks_the_same_plan(monkeypatch):
    """The entry loop must take dates, spots and caps from `_line_plan`."""
    import inspect
    src = inspect.getsource(sa._create_scwa_contract_direct)
    assert "_line_plan(order" in src
    assert "max_daily_run=p['max_daily']" in src and "date_from=p['date_from']" in src
    assert "enumerate(order.lines)" not in src


def test_description_default_carries_the_end_months_own_year(monkeypatch):
    """Dec 2026 - Jan 2027 offered '2612-2601' (Lee typed 2612-2701 by hand, 12/7)."""
    order = _order(_line("Filipino", "12/05/2026", "12/31/2026", 15),
                   _line("Filipino", "01/01/2027", "01/31/2027", 15))
    monkeypatch.setattr(sa, "parse_scwa_pdf", lambda _p: order)
    monkeypatch.setattr(sa, "_lookup_customer", lambda _a: 276)
    monkeypatch.setattr(sa, "confirm_start_date", lambda fs, fe: date(2026, 12, 8))
    import browser_automation.line_language as ll
    monkeypatch.setattr(ll, "confirm_line_languages", lambda rows: ["T"] * len(rows))
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")
    out = sa.gather_scwa_inputs("x.pdf")
    assert out["contract_code"] == "SCWA 2612"
    assert out["description"] == "Sacramento County Water Agency 2612-2701"
