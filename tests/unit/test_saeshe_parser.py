"""Saeshe insertion order (Cache Creek Casino) — real IO fixtures.

Four real IOs: the 2027 Lunar New Year pair (single :15s, three known defects in the
Chinese one) and the 2026 pair (bookends), whose hand-entered contracts 2338 / 2339
are the oracle for counts, day split and spot rate.
"""

import sys
from datetime import date
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in [str(_root), str(_root / "src"), str(_root / "browser_automation")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation import saeshe_automation as sa  # noqa: E402
from browser_automation.parsers import saeshe_parser as sp  # noqa: E402

_FX = _root / "tests" / "fixtures" / "saeshe"


@pytest.fixture(scope="module")
def real(real_pdfplumber):
    sp.pdfplumber = real_pdfplumber  # the module bound conftest's mock at import
    try:
        yield real_pdfplumber
    finally:
        sp.pdfplumber = sys.modules["pdfplumber"]


@pytest.fixture(scope="module")
def chinese(real):
    return sp.parse_saeshe(str(_FX / "cache_creek_ck1020_chinese_2701.pdf"))


@pytest.fixture(scope="module")
def viet(real):
    return sp.parse_saeshe(str(_FX / "cache_creek_ck1020_viet_2701.pdf"))


@pytest.fixture(scope="module")
def chinese_2601(real):
    return sp.parse_saeshe(str(_FX / "cache_creek_ck1005_chinese_2601.pdf"))


@pytest.fixture(scope="module")
def viet_2601(real):
    return sp.parse_saeshe(str(_FX / "cache_creek_ck1005_viet_2601.pdf"))


def test_header(chinese, viet):
    assert chinese.job == "CK 1020" and chinese.customer_ref == "1020-C"
    assert viet.customer_ref == "1020-V"
    assert chinese.client == "Cache Creek Casino Resort"
    assert (chinese.market_name, chinese.market_code) == ("Sacramento", "CVC")
    assert (viet.market_name, viet.market_code) == ("Sacramento", "CVC")
    assert (chinese.language_name, viet.language_name) == ("Chinese", "Viet")
    assert chinese.length_sec == 15 and not chinese.is_bookend
    assert chinese.campaign == "Lunar New Year"
    assert chinese.net_total == 3825.00 and viet.net_total == 3825.00
    assert chinese.rates_are_net is True
    assert chinese.flight_start == date(2026, 12, 28) and chinese.flight_end == date(2027, 2, 28)
    assert viet.flight_start == date(2026, 12, 28) and viet.flight_end == date(2027, 2, 27)


def test_dayparts(chinese, viet):
    assert [(s.days, s.time) for s in chinese.segments] == [
        ((0, 1, 2, 3, 4), "7p-12a"),
        ((5, 6), "8p-12a"),
    ]
    assert [(s.days, s.time) for s in viet.segments] == [((0, 1, 2, 3, 4, 5, 6), "11a-1p")]


def test_chinese_cells_week_by_week(chinese):
    got = [(w.monday, w.day_counts("paid"), w.day_counts("bonus")) for w in chinese.weeks]
    assert got == [
        (date(2026, 12, 28), (3, 3, 2, 2, 2, 2, 2), (1, 1, 1, 0, 0, 0, 0)),
        (date(2027, 1, 4), (2, 2, 2, 2, 1, 1, 1), (1, 1, 0, 0, 1, 0, 0)),
        (date(2027, 1, 11), (2, 2, 2, 2, 2, 2, 2), (0, 0, 1, 1, 1, 0, 0)),
        (date(2027, 1, 18), (2, 2, 2, 2, 2, 2, 1), (1, 1, 1, 0, 0, 0, 0)),
        (date(2027, 1, 25), (2, 2, 2, 3, 3, 2, 2), (0, 0, 1, 2, 0, 0, 0)),
        (date(2027, 2, 1), (3, 3, 2, 4, 2, 2, 0), (0, 1, 2, 0, 0, 0, 0)),
        (date(2027, 2, 8), (2, 2, 2, 1, 1, 1, 1), (1, 0, 0, 1, 1, 0, 0)),
        (date(2027, 2, 15), (2, 2, 2, 3, 2, 2, 2), (1, 1, 1, 0, 0, 0, 0)),
        (date(2027, 2, 22), (3, 3, 2, 2, 2, 2, 2), (0, 1, 1, 1, 0, 0, 0)),
    ]
    assert (chinese.paid_spots, chinese.bonus_spots) == (127, 27)


def test_the_cells_win_over_a_wrong_printed_total_and_it_is_reported(chinese):
    """Week of 1/11: seven 2s printed as 12 (Lee 12/9: use the correct 14)."""
    wk = next(w for w in chinese.weeks if w.monday == date(2027, 1, 11))
    assert wk.total("paid") == 14
    assert any("add to 14" in x and "prints 12" in x for x in chinese.warnings)
    assert any("page 1" in x and "66" in x and "64" in x for x in chinese.warnings)


def test_a_week_printed_one_row_low_is_read_one_row_up_and_reported(chinese):
    """Week of 2/1: counts sit on the ROS, creative and web-banner rows; the printed 19
    and the week before (8 / 2 / 8 / 1) say they belong one row up."""
    wk = next(w for w in chinese.weeks if w.monday == date(2027, 2, 1))
    assert [(r.kind, sum(r.counts)) for r in wk.rows] == [
        ("paid", 8),
        ("bonus", 2),
        ("paid", 8),
        ("bonus", 1),
    ]
    assert wk.total() == wk.printed_total == 19
    assert any("one row too low" in x and "2/1/27" in x for x in chinese.warnings)


def test_a_15_15_label_without_the_word_bookend_is_a_single_spot_and_no_warning(chinese):
    """Lee 12/10/2026: ':15/:15' is not a bookend unless the row says BOOKEND."""
    assert not chinese.is_bookend
    assert not any("bookend" in x.lower() or ":15/:15" in x for x in chinese.warnings)


def test_viet_cells_and_the_job_number_typo(viet):
    assert (viet.paid_spots, viet.bonus_spots) == (96, 36)
    assert [w.total() for w in viet.weeks] == [16, 10, 9, 9, 18, 19, 19, 18, 14]
    assert all(w.total() == w.printed_total for w in viet.weeks)
    # page 2 says CK 1005 (the buyer's typo); the IO header on page 1 is the job, no warning
    assert viet.job.replace(" ", "") == "CK1020"
    assert not any("Job" in x for x in viet.warnings)


def test_last_years_ios_give_the_counts_lee_entered(chinese_2601, viet_2601):
    """Oracle: 2338 (62 + 62 paid, 56 + 56 bonus) and 2339 (54 + 56 paid, 16 + 16 bonus)."""
    assert chinese_2601.is_bookend and viet_2601.is_bookend
    assert (chinese_2601.paid_spots, chinese_2601.bonus_spots) == (124, 112)
    assert (viet_2601.paid_spots, viet_2601.bonus_spots) == (110, 32)
    assert chinese_2601.net_total == 3484.91 and viet_2601.net_total == 3560.88
    assert chinese_2601.customer_ref == "1005-C" and viet_2601.customer_ref == "1005-V"
    assert chinese_2601.campaign == ""


# ─── planner ──────────────────────────────────────────────────────────────────


def _rows(plan):
    return [
        (
            p["description"],
            p["time_range"],
            p["date_from"],
            p["date_to"],
            p["total_spots"],
            p["max_daily"],
        )
        for p in plan
    ]


def test_spot_rate_is_the_grossed_up_package_over_the_paid_spots(chinese, viet, viet_2601):
    assert sa.spot_rate(3825.00, 15.0, 127) == 35.43
    assert sa.spot_rate(3825.00, 15.0, 96) == 46.88
    # oracles: 2339 lines at $38.08, 2338 at $33.06
    assert sa.spot_rate(3560.88, 15.0, 110) == 38.08
    assert sa.spot_rate(3484.91, 15.0, 124) == 33.06


def test_chinese_plan_is_one_paid_line_per_creative_per_week(chinese):
    """Lee 12/10/2026 (3326): one M-F line of 98 at max 4/day ran dry before the end of
    the order. Thursday 2/4 is 2 + 2 over two creatives, so no line needs 4 a day."""
    plan = sa.line_plan(chinese, chinese.flight_start, 15.0)
    paid = [p for p in plan if not p["is_bonus"]]
    assert len(plan) == 32 and len(paid) == 21
    assert max(p["max_daily"] for p in plan) == 3
    assert _rows(plan)[:3] == [
        ("M-F Chinese C1", "19:00-23:59", date(2026, 12, 28), date(2027, 1, 1), 12, 3),
        ("Sa-Su Chinese C1", "20:00-23:59", date(2027, 1, 2), date(2027, 1, 3), 4, 2),
        ("M-F Chinese C1", "19:00-23:59", date(2027, 1, 4), date(2027, 1, 8), 9, 2),
    ]
    week_of_feb_1 = [r for r in _rows(paid) if date(2027, 2, 1) <= r[2] <= date(2027, 2, 7)]
    assert week_of_feb_1 == [
        ("M-F Chinese C1", "19:00-23:59", date(2027, 2, 1), date(2027, 2, 5), 7, 2),
        ("Sa Chinese C1", "20:00-23:59", date(2027, 2, 6), date(2027, 2, 6), 1, 1),
        ("M-F Chinese C2", "19:00-23:59", date(2027, 2, 1), date(2027, 2, 5), 7, 2),
        ("Sa Chinese C2", "20:00-23:59", date(2027, 2, 6), date(2027, 2, 6), 1, 1),
    ]
    # two weeks with the same day cells are one line
    assert ("M-F Chinese C1", "19:00-23:59", date(2027, 1, 11), date(2027, 1, 22), 20, 2) in _rows(
        paid
    )
    bonus = [p for p in plan if p["is_bonus"]]
    assert [(p["description"], p["date_from"], p["total_spots"]) for p in bonus][4:8] == [
        ("BNS W-Th Chinese ROS C1", date(2027, 1, 27), 2),
        ("BNS Th Chinese ROS C2", date(2027, 1, 28), 1),
        ("BNS Tu-W Chinese ROS C1", date(2027, 2, 2), 2),
        ("BNS W Chinese ROS C2", date(2027, 2, 3), 1),
    ]
    assert all(p["rate"] == 35.43 for p in paid) and all(p["rate"] == 0.0 for p in bonus)


def test_viet_plan(viet):
    plan = sa.line_plan(viet, viet.flight_start, 15.0)
    assert _rows(plan) == [
        ("M-Su Viet C1", "11:00-13:00", date(2026, 12, 28), date(2027, 1, 3), 13, 2),
        ("M-Su Viet C1", "11:00-13:00", date(2027, 1, 4), date(2027, 1, 24), 21, 1),
        ("M-Sa Viet C1", "11:00-13:00", date(2027, 1, 25), date(2027, 2, 6), 12, 1),
        ("M,Tu,W,Th,F,Su Viet C2", "11:00-13:00", date(2027, 1, 25), date(2027, 1, 31), 6, 1),
        ("M-Su Viet C2", "11:00-13:00", date(2027, 2, 1), date(2027, 2, 14), 14, 1),
        ("M-Sa Viet C3", "11:00-13:00", date(2027, 2, 8), date(2027, 2, 20), 12, 1),
        ("M-Sa Viet C2", "11:00-13:00", date(2027, 2, 15), date(2027, 2, 20), 6, 1),
        ("M-Sa Viet C4", "11:00-13:00", date(2027, 2, 22), date(2027, 2, 27), 12, 3),
        ("BNS Tu-Th Viet ROS C1", "11:00-13:00", date(2026, 12, 29), date(2027, 1, 7), 6, 1),
        ("BNS Th-F Viet ROS C1", "11:00-13:00", date(2027, 1, 14), date(2027, 1, 22), 4, 1),
        ("BNS W-F Viet ROS C1", "11:00-13:00", date(2027, 1, 27), date(2027, 2, 5), 6, 1),
        ("BNS W-F Viet ROS C2", "11:00-13:00", date(2027, 1, 27), date(2027, 2, 19), 12, 1),
        ("BNS W-F Viet ROS C3", "11:00-13:00", date(2027, 2, 10), date(2027, 2, 19), 6, 1),
        ("BNS F-Sa Viet ROS C4", "11:00-13:00", date(2027, 2, 26), date(2027, 2, 27), 2, 1),
    ]


@pytest.mark.parametrize("name", ["chinese", "viet", "chinese_2601", "viet_2601"])
def test_every_week_holds_the_spots_the_io_orders_for_it(name, request):
    """A week's spots cannot be used up early: every line's weekly count is its IO week."""
    order = request.getfixturevalue(name)
    plan = sa.line_plan(order, order.flight_start, 15.0)
    for kind in ("paid", "bonus"):
        got: dict = {}
        for p in (p for p in plan if p["kind"] == kind):
            weeks = (p["date_to"] - p["date_from"]).days // 7 + 1
            assert p["total_spots"] == p["spots_per_week"] * weeks, p["description"]
            monday = date.fromordinal(p["date_from"].toordinal() - p["date_from"].weekday())
            for k in range(weeks):
                key = date.fromordinal(monday.toordinal() + 7 * k)
                got[key] = got.get(key, 0) + p["spots_per_week"]
        assert got == {w.monday: w.total(kind) for w in order.weeks if w.total(kind)}
    assert all(p["description"].split()[-1] == p["creative"] for p in plan)


@pytest.mark.parametrize("name", ["chinese", "viet", "chinese_2601", "viet_2601"])
def test_every_ordered_spot_is_in_the_plan_and_every_line_can_place(name, request):
    order = request.getfixturevalue(name)
    plan = sa.line_plan(order, order.flight_start, 15.0)
    assert sa.plan_spots(plan, "paid") == order.paid_spots
    assert sa.plan_spots(plan, "bonus") == order.bonus_spots
    for p in plan:
        bits = list(sa.parse_day_bits(p["days"]).values())
        n, d = 0, p["date_from"]
        while d <= p["date_to"]:
            n += bool(bits[d.weekday()])
            d = date.fromordinal(d.toordinal() + 1)
        assert p["max_daily"] * n >= p["total_spots"], p["description"]
        # a bonus line holds exactly its listed days
        if p["is_bonus"]:
            assert p["max_daily"] * n == p["total_spots"], p["description"]
        assert bits[p["date_from"].weekday()] and bits[p["date_to"].weekday()]


def test_last_years_viet_order_by_week(viet_2601):
    """2339 was one M-F line of 110 by hand; by week it is eight lines, bookend, $38.08."""
    plan = sa.line_plan(viet_2601, viet_2601.flight_start, 15.0)
    assert [(p["description"], p["total_spots"], p["max_daily"]) for p in plan] == [
        ("M-F Viet C1", 10, 2),
        ("M-F Viet C1", 16, 4),
        ("M-F Viet C1", 14, 4),
        ("M-F Viet C1", 14, 4),
        ("M-F Viet C1", 10, 2),
        ("M-F Viet C1", 14, 4),
        ("M-F Viet C1", 14, 4),
        ("M-F Viet C1", 18, 4),
        ("BNS Sa-Su Viet ROS C1", 32, 2),
    ]
    assert all(p["is_bookend"] for p in plan)
    assert {p["rate"] for p in plan if not p["is_bonus"]} == {38.08}


def test_a_later_start_drops_only_the_days_before_it(viet):
    plan = sa.line_plan(viet, date(2026, 12, 31), 15.0)
    assert plan[0]["date_from"] == date(2026, 12, 31)
    assert sa.plan_spots(plan, "paid") == 96 - 6  # Mon-Wed of week 1: 2 + 2 + 2
    assert sa.plan_spots(plan, "bonus") == 36 - 2  # Tue + Wed
    assert plan[0]["rate"] == 46.88  # the rate stays the ordered package rate


def test_default_names(chinese, viet, chinese_2601):
    assert sa.default_code("Saeshe CC", chinese, chinese.flight_start) == "Saeshe CC 2701 C"
    assert sa.default_code("Saeshe CC", viet, viet.flight_start) == "Saeshe CC 2701 V"
    assert (
        sa.default_description("Cache Creek", chinese, chinese.flight_start)
        == "Cache Creek LNY 2027 Chinese"
    )
    assert (
        sa.default_description("Cache Creek", viet, viet.flight_start)
        == "Cache Creek LNY 2027 Viet"
    )
    assert (
        sa.default_code("Saeshe CC", chinese_2601, chinese_2601.flight_start) == "Saeshe CC 2601 C"
    )


def test_days_label():
    assert sa.days_label((0, 1, 2, 3, 4)) == "M-F"
    assert sa.days_label((5, 6)) == "Sa-Su"
    assert sa.days_label((0, 1, 4)) == "M,Tu,F"
    assert sa.days_label((2,)) == "W"
    assert sa.days_label(range(7)) == "M-Su"


# ─── guards on hand-built rows ────────────────────────────────────────────────


def _row(kind, counts=None, printed=None, label="x"):
    return {
        "kind": kind,
        "label": label,
        "creative": "",
        "counts": counts or [0] * 7,
        "printed": printed,
    }


def _week():
    return sp.SaesheWeek(
        monday=date(2027, 2, 1), dates=tuple(date(2027, 2, 1 + i) for i in range(7))
    )


def test_shift_repair_moves_every_count_up_one_row():
    rows = [
        _row("creative"),
        _row("paid"),
        _row("bonus", [2, 1, 1, 2, 1, 1, 0], 8),
        _row("creative", [0, 1, 1, 0, 0, 0, 0], 2),
        _row("paid"),
        _row("bonus", [1, 2, 1, 2, 1, 1, 0], 8),
        _row("web", [0, 0, 1, 0, 0, 0, 0], 1),
    ]
    warnings = []
    sp._repair_shift(rows, _week(), 2, warnings)
    assert [(r["kind"], sum(r["counts"])) for r in rows] == [
        ("creative", 0),
        ("paid", 8),
        ("bonus", 2),
        ("creative", 0),
        ("paid", 8),
        ("bonus", 1),
        ("web", 0),
    ]
    assert len(warnings) == 1


def test_a_clean_week_is_not_touched():
    rows = [
        _row("creative"),
        _row("paid", [1] * 7, 7),
        _row("bonus", [1, 0, 0, 0, 0, 0, 0], 1),
        _row("web"),
    ]
    warnings = []
    sp._repair_shift(rows, _week(), 1, warnings)
    assert [sum(r["counts"]) for r in rows] == [0, 7, 1, 0] and warnings == []


def test_a_count_on_a_web_row_that_a_shift_cannot_explain_refuses():
    # the paid row carries counts too, so "everything is one row low" is not the reading
    rows = [
        _row("creative"),
        _row("paid", [1] * 7, 7),
        _row("bonus"),
        _row("web", [1, 0, 0, 0, 0, 0, 0], 1),
    ]
    with pytest.raises(sp.SaesheParseError, match="not airtime"):
        sp._repair_shift(rows, _week(), 1, [])


def test_segments_and_row_kinds():
    seg = sp.parse_segments(":15 M-F 7p-12a (Cantonese / Mandarin News) / Sa- Su 8p-12a (Mandarin)")
    assert [(s.days, s.time) for s in seg] == [((0, 1, 2, 3, 4), "7p-12a"), ((5, 6), "8p-12a")]
    seg = sp.parse_segments(":15 M-F 7p-12a (News) / SaSu 8p-12a (Mandarin)")
    assert [s.days for s in seg] == [(0, 1, 2, 3, 4), (5, 6)]
    assert sp._classify(":15 M-Su ROS (Every other week)") == "bonus"
    assert sp._classify(":15 M-Su 11a-1p (News/Drama)") == "paid"
    assert sp._classify("Website / Static Web Banner Ads") == "web"
    assert sp._classify(":15 Chinese Concert - (Creative #2)") == "creative"
    assert sp._classify("Car Only (Creative 4)") == "creative"
    assert sp._classify("Vietnamese -- - week of 1/4/27") == "week_total"
    assert sp._classify("Total Net/Spots") == "page_total"


def test_detection_keys_on_the_form_and_the_agency():
    assert sp.is_saeshe_text("INSERTION ORDER (TV)\nEmail: ttan@saeshe.com")
    assert not sp.is_saeshe_text("INSERTION ORDER (TV)\nSome other agency")
    assert not sp.is_saeshe_text("Broadcast Order\nsaeshe")


def test_bridge_detail_is_the_entered_plan(chinese):
    from src.web import parser_bridge as pb

    detail = pb._normalize_saeshe(chinese, {"agency_pct": 15.0})
    plan = sa.line_plan(chinese, chinese.flight_start, 15.0)
    assert detail["rates_are_net"] is True
    assert len(detail["lines"]) == len(plan)
    assert detail["total_spots"] == 154 and detail["total_cost"] == 3825.00
    paid_net = sum(ln["rate"] * ln["total_spots"] for ln in detail["lines"] if not ln["is_bonus"])
    assert abs(paid_net - 3825.00) < 1e-6
    assert detail["estimate_number"] == "1020-C" and detail["markets"] == ["CVC"]


def test_queue_client_label_stops_before_the_mailing_address(real):
    """The Client: line continues with the ship-to block in the extracted text; the queue
    showed 'Cache Creek Casino Resort 901 H. Street, Suite 120 PMB 91' (Lee 12/10)."""
    from browser_automation.parsers.saeshe_parser import queue_label
    from src.business_logic.services import order_detection_service as ods

    OrderDetectionService, OrderType = (
        ods.OrderDetectionService,
        ods.OrderType,
    )  # the service's own enum

    seen = set()
    for pdf in sorted(_FX.glob("*.pdf")):
        with real.open(pdf) as doc:
            text = doc.pages[0].extract_text() or ""
        label = OrderDetectionService().extract_client_name(text, None, OrderType.SAESHE)
        assert label == queue_label(text)
        assert label in (
            "Cache Creek Casino Resort (Chinese)",
            "Cache Creek Casino Resort (Viet)",
        ), label
        seen.add(label)
    assert len(seen) == 2
