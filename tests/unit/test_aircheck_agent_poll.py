"""The agent's Etere poll follows the capture's OWN airing (Lee 2026-12-07).

An ISCI airs several times a day. The poll took the first row of the day, so a
capture booked for a later airing was moved to one that had already run and the
agent recorded at once: four SEA Toyota captures at 20:07 PT on 12/7/2026.
"""

import ast
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).resolve().parents[2]
_SRC = (_ROOT / "datamover_agent" / "agent.py").read_text(encoding="utf-8")
_CONSTS = {
    "POLL_INTERVAL_SEC",
    "POLL_FAR_INTERVAL_SEC",
    "POLL_NEAR_WINDOW_SEC",
    "POLL_STOP_BEFORE_SEC",
    "PRE_ROLL_SEC",
    "RESCHEDULE_MIN_SHIFT_SEC",
    "MATCH_MAX_DISTANCE_SEC",
    "NETWORK_TO_PT_HOURS",
}
_FUNCS = {"_air_pt", "_pick_airing", "_poll_due"}


def _agent():
    """Load the pure poll helpers without importing the agent (it is a Windows service)."""
    tree = ast.parse(_SRC)
    body = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in _FUNCS:
            body.append(n)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            if any(isinstance(t, ast.Name) and t.id in _CONSTS for t in targets):
                body.append(n)
    ns = {"datetime": datetime, "timedelta": timedelta, "Optional": Optional}
    exec(compile(ast.Module(body=body, type_ignores=[]), "agent_poll", "exec"), ns)
    assert _FUNCS | _CONSTS <= set(ns)
    return ns


def _ms(hh, mm, ss=0):
    return ((hh * 60 + mm) * 60 + ss) * 1000


D = date(2026, 12, 7)
# TYIW26TL859H in SEA on 12/7: aired 06:16, then 21:40 and a third airing.
ROWS = [
    (101, 677159, D, _ms(6, 16, 34)),
    (102, 2338457, D, _ms(21, 40, 26)),
    (103, 2462501, D, _ms(22, 49, 25)),
]


def test_a_capture_for_a_later_airing_keeps_its_own_airing_not_the_first_of_the_day():
    a = _agent()
    row = a["_pick_airing"](ROWS, None, datetime(2026, 12, 7, 21, 40, 26), "SEA")
    assert row[0] == 102


def test_the_captures_own_row_wins_even_when_it_moved_far():
    a = _agent()
    moved = [ROWS[0], (102, 2100000, D, _ms(19, 27, 0)), ROWS[2]]
    row = a["_pick_airing"](moved, 102, datetime(2026, 12, 7, 21, 40, 26), "SEA")
    assert row[0] == 102


def test_a_row_that_is_gone_falls_back_to_the_nearest_airing():
    a = _agent()
    row = a["_pick_airing"](ROWS, 999, datetime(2026, 12, 7, 21, 41, 0), "SEA")
    assert row[0] == 102


def test_an_airing_hours_away_is_not_this_capture():
    a = _agent()
    only_morning = [ROWS[0]]
    assert a["_pick_airing"](only_morning, None, datetime(2026, 12, 7, 21, 40, 26), "SEA") is None
    assert a["_pick_airing"]([], 102, datetime(2026, 12, 7, 21, 40, 26), "SEA") is None


def test_air_time_is_pacific_and_mmt_is_central():
    a = _agent()
    assert a["_air_pt"](D, _ms(21, 8), "WDC") == datetime(2026, 12, 7, 18, 8)
    assert a["_air_pt"](D, _ms(23, 59), "MMT") == datetime(2026, 12, 7, 21, 59)
    # post-midnight tail of the broadcast day stays on the same DATA
    assert a["_air_pt"](D, _ms(25, 30), "SEA") == datetime(2026, 12, 8, 1, 30)


def test_the_retime_threshold_is_below_the_pre_roll():
    a = _agent()
    assert a["RESCHEDULE_MIN_SHIFT_SEC"] < a["PRE_ROLL_SEC"]
    server = (_ROOT / "src" / "web" / "routes" / "airchecks.py").read_text(encoding="utf-8")
    assert int(re.search(r"^PRE_ROLL_SECS = (\d+)", server, re.M).group(1)) == a["PRE_ROLL_SEC"]


def _cap(start, polled=None, **kw):
    cap = {
        "isci_code": "TYIW26TL859H",
        "original_ora": 2338457,
        "status": "scheduled",
        "start_time": start.isoformat(),
        "last_polled_at": polled.isoformat() if polled else None,
    }
    cap.update(kw)
    return cap


def test_poll_cadence_every_tick_near_air_every_ten_minutes_before():
    due = _agent()["_poll_due"]
    now = datetime(2026, 12, 7, 20, 0, 0)
    just = now - timedelta(seconds=60)
    assert due(_cap(now + timedelta(minutes=10), polled=just), now)  # inside 15 min
    assert due(_cap(now + timedelta(seconds=45), polled=just), now)
    assert not due(_cap(now + timedelta(seconds=20), polled=just), now)  # too close to re-arm
    assert not due(_cap(now + timedelta(hours=5), polled=just), now)
    assert due(_cap(now + timedelta(hours=5), polled=now - timedelta(minutes=10)), now)
    assert due(_cap(now + timedelta(hours=5)), now)  # never polled
    assert due(_cap(now + timedelta(hours=5), polled=just), now, force=True)


def test_hand_timed_and_finished_captures_are_not_polled():
    due = _agent()["_poll_due"]
    now = datetime(2026, 12, 7, 20, 0, 0)
    assert not due(_cap(now + timedelta(minutes=5), original_ora=None), now)
    assert not due(_cap(now + timedelta(minutes=5), isci_code=None), now)
    assert not due(_cap(now + timedelta(minutes=5), status="complete"), now)


def test_poll_never_takes_the_first_row_or_arms_a_start_in_the_past():
    poll = _SRC[_SRC.index("async def _do_poll") : _SRC.index("async def _poll_spots")]
    assert "TOP 1" not in poll
    assert "_pick_airing(" in poll
    assert poll.index("new_air_pt <= datetime.now()") < poll.index("_tasks[cap_id] = asyncio")


def test_every_client_sends_the_airings_row_id():
    server = (_ROOT / "src" / "web" / "routes" / "airchecks.py").read_text(encoding="utf-8")
    page = (_ROOT / "src" / "web" / "templates" / "airchecks.html").read_text(encoding="utf-8")
    assert '"tpalinse_id": s["tpalinse_id"]' in server
    assert "tpalinse_id:      airing.tpalinse_id" in page


def test_post_roll_covers_a_spot_that_airs_late():
    from web.routes import airchecks

    assert airchecks.POST_ROLL_SECS >= 60
