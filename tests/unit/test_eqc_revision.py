"""EQC revision planner: the REV2 sheet against the season as it was entered from the proposal."""

import sys
from datetime import date
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in [str(_root), str(_root / "browser_automation")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation.eqc_automation import _quarter_groups, build_quarter_lines  # noqa: E402
from browser_automation.eqc_revision import (  # noqa: E402
    ADD,
    CHANGE,
    REMOVE,
    UNCHANGED,
    RevisionError,
    day_revenue,
    max_per_day,
    plan_revision,
    summarize,
    weeks_in_scope,
)
from browser_automation.parsers.eqc_parser import parse_eqc_xlsx  # noqa: E402

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "eqc"
_ACTIVE = {"M-Su": 7, "M-F": 5, "Sa,Su": 2}
_START = date(2026, 12, 7)


@pytest.fixture(scope="module")
def proposal():
    return parse_eqc_xlsx(str(_FIX / "TH Media_ EQC_2026-2027 Media Proposal.xlsx"))


@pytest.fixture(scope="module")
def rev2():
    return parse_eqc_xlsx(str(_FIX / "TH Media_ EQC_2026-2027 Updated schedule REV2.xlsx"))


def _as_etere(specs, first_id=1000, placed=True):
    """Etere lines as the entry wrote them from a sheet: one per spec, every spot placed."""
    return [
        {
            "id": first_id + i,
            "description": s["description"],
            "date_from": s["date_from"],
            "date_to": s["date_to"],
            "spots": s["total_spots"],
            "rate": s["rate"],
            "booking_code": s["booking_code"],
            "rowstatus": 1,
            "active_days": _ACTIVE[s["days"]],
            "placed": s["total_spots"] if placed else 0,
            "started": 0,
        }
        for i, s in enumerate(specs)
    ]


def _quarter(order, n):
    q = _quarter_groups(order.week_dates)[n]
    return build_quarter_lines(order, {"cols": q["cols"]}, 30)


def test_rev2_totals_foot(rev2):
    assert sum(ln.total_spots for ln in rev2.paid_lines) == 686
    assert sum(ln.total_spots for ln in rev2.bonus_lines) == 666
    assert sum(ln.rate * ln.total_spots for ln in rev2.lines) == 32600


def test_first_quarter_changes_only_the_december_weeks(proposal, rev2):
    items = plan_revision(_quarter(rev2, 0), _as_etere(_quarter(proposal, 0)), _START)
    assert {it.week for it in items} == {date(2026, 12, 7), date(2026, 12, 21)}
    s = summarize(items)
    assert (s[ADD], s[REMOVE]) == (0, 0)
    assert s["old_spots"] == 56 and s["new_spots"] == 124
    # Vietnamese Drama stays 3 in the week of 12/7 and drops to 2 in the week of 12/21
    drama = {it.week: it for it in items if it.description.startswith("Vietnamese Drama")}
    assert drama[date(2026, 12, 7)].action == UNCHANGED
    assert (drama[date(2026, 12, 21)].old_spots, drama[date(2026, 12, 21)].new_spots) == (3, 2)


def test_later_quarter_is_revised_in_every_week(proposal, rev2):
    items = plan_revision(_quarter(rev2, 2), _as_etere(_quarter(proposal, 2)), _START)
    s = summarize(items)
    assert len(items) == 54 and s[CHANGE] == 51 and s[UNCHANGED] == 3
    assert (s["old_spots"], s["new_spots"]) == (168, 372)
    assert (s["old_gross"], s["new_gross"]) == (3900, 9000)
    assert s["to_unschedule"] == 159


def test_weeks_before_the_revision_date_are_never_planned(proposal, rev2):
    late = date(2027, 5, 10)
    items = plan_revision(_quarter(rev2, 2), _as_etere(_quarter(proposal, 2)), late)
    assert min(it.week for it in items) == late
    assert weeks_in_scope(rev2.week_dates, late)[0] == late


def test_etere_that_already_matches_is_a_no_op(rev2):
    items = plan_revision(_quarter(rev2, 1), _as_etere(_quarter(rev2, 1)), _START)
    assert {it.action for it in items} == {UNCHANGED}


def test_a_missing_line_is_an_add_and_an_extra_line_is_a_remove(proposal, rev2):
    etere = _as_etere(_quarter(proposal, 1))
    dropped = etere.pop(0)
    extra = dict(etere[0], id=9999, description="Hmong News M-F 6p-7p")
    items = plan_revision(_quarter(rev2, 1), etere + [extra], _START)
    adds = [it for it in items if it.action == ADD]
    removes = [it for it in items if it.action == REMOVE]
    assert [(it.description, it.week) for it in adds] == [
        (dropped["description"], dropped["date_from"])
    ]
    assert [it.line_id for it in removes] == [9999]
    assert summarize(items)["new_spots"] == sum(s["total_spots"] for s in _quarter(rev2, 1))


def test_a_week_that_started_to_air_refuses(proposal, rev2):
    etere = _as_etere(_quarter(proposal, 1))
    etere[0]["started"] = 1
    with pytest.raises(RevisionError, match="started"):
        plan_revision(_quarter(rev2, 1), etere, _START)


def test_two_etere_lines_for_one_program_week_refuse(proposal, rev2):
    etere = _as_etere(_quarter(proposal, 1))
    etere.append(dict(etere[0], id=9999))
    with pytest.raises(RevisionError, match="cannot tell"):
        plan_revision(_quarter(rev2, 1), etere, _START)


def test_whitespace_in_a_description_does_not_break_the_match(proposal, rev2):
    etere = _as_etere(_quarter(proposal, 1))
    for ln in etere:
        ln["description"] = " ".join(ln["description"].split()).upper()
    items = plan_revision(_quarter(rev2, 1), etere, _START)
    assert not [it for it in items if it.action in (ADD, REMOVE)]


def test_max_per_day_matches_the_lines_edited_in_the_app():
    # 3135 lines 84772 (10 over M-Su), 84802 (7 over M-F), 84778 (5 over M-F), 84814 (10 over M-Su)
    assert [max_per_day(10, 7), max_per_day(7, 5), max_per_day(5, 5), max_per_day(11, 7)] == [
        2,
        2,
        1,
        2,
    ]
    assert max_per_day(2, 2) == 1


def test_day_revenue_holds_the_whole_amount_on_the_active_days():
    rev = day_revenue("M-F", date(2026, 12, 7), date(2026, 12, 13), 350.0)
    assert [d.weekday() for d, _ in rev] == [0, 1, 2, 3, 4]
    assert round(sum(a for _, a in rev), 4) == 350.0
    rev = day_revenue("M-Su", date(2026, 12, 7), date(2026, 12, 13), 500.0)
    assert len(rev) == 7 and round(sum(a for _, a in rev), 4) == 500.0
    assert day_revenue("M-Su", date(2026, 12, 7), date(2026, 12, 13), 0.0) == []
