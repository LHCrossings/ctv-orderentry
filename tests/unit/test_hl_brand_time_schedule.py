"""H/L 'Brand Time Schedule' IO (Mediaocean), first seen on the 2027 annual buy.

Fixture: order 545, Toyota NCTD estimate 0040, Sacramento, 1/4/27 to 2/7/27.
The sheet's own totals are the oracle: 147 units, $7,985.00, weeks 33/38/38/38/0.
"""

import sys
from pathlib import Path

import pytest

_root = Path(__file__).parent.parent.parent
for _p in (_root, _root / "browser_automation", _root / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from browser_automation.parsers import crispin_parser as cp  # noqa: E402
from browser_automation.parsers import hl_parser as hp  # noqa: E402

FIXTURE = str(_root / "tests" / "fixtures" / "hl" / "hl_bts_545_toyota_0040.pdf")


@pytest.fixture(scope="module", autouse=True)
def _use_real_pdfplumber(real_pdfplumber):
    return real_pdfplumber


@pytest.fixture(scope="module")
def est():
    estimates = hp.parse_hl_pdf(FIXTURE)  # through the dispatcher, as entry does
    assert len(estimates) == 1
    return estimates[0]


def test_header(est):
    assert est.estimate_number == "40"  # as Daviselen: no leading zeros
    assert est.order_number == "545"
    assert est.description == "27_TOY_JAN_TRAF_AM_T"
    assert est.client == "Nor Cal Toyota Dealers Ad Assn"
    assert est.market == "SACRAMENTO"
    assert (est.flight_start, est.flight_end) == ("1/4/2027", "2/7/2027")
    assert est.week_start_dates == ["1/4/2027", "1/11/2027", "1/18/2027", "1/25/2027", "2/1/2027"]
    assert est.rates_are_net is False


def test_lines_match_the_sheet_totals(est):
    assert len(est.lines) == 14
    assert sum(ln.total_spots for ln in est.lines) == 147
    assert round(sum(ln.rate * ln.total_spots for ln in est.lines), 2) == 7985.00
    by_week = [sum(ln.weekly_spots[i] for ln in est.lines) for i in range(5)]
    assert by_week == [33, 38, 38, 38, 0]


def test_blank_cells_land_in_the_right_week(est):
    by_no = {ln.line_number: ln for ln in est.lines}
    assert by_no[1].weekly_spots == [0, 5, 5, 5, 0]  # nothing printed under JAN 04
    assert by_no[8].weekly_spots == [3, 0, 0, 0, 0]  # the short first week
    assert (by_no[8].days, by_no[8].time) == ("TuWThF", "1:00p-2:00p")
    assert (by_no[10].days, by_no[5].days, by_no[6].days) == ("TuWThFSaSu", "MTuWThFSaSu", "Sa")
    assert by_no[4].time == "9:00p-11:30p"
    assert by_no[6].time == "9:00p-12:00a"
    assert by_no[7].is_bonus() and by_no[7].program == "ASIAN ROTATOR"
    assert all(ln.duration == 30 for ln in est.lines)


def test_entry_plan_is_dated_from_the_week_columns(est):
    import hl_automation as h

    market = h._normalize_hl_market(est.market)
    assert market == "CVC"
    plan = [x for ln in est.lines for x in h._build_etere_lines(ln, est, market)]
    assert len(plan) == 14
    assert sum(x["total_spots"] for x in plan) == 147
    by_desc = {x["description"]: x for x in plan}
    first = by_desc["(Line 8) T-F 1-2p South Asian"]
    assert (first["start_date"], first["end_date"], first["days"]) == (
        "01/04/2027",
        "01/10/2027",
        "T-F",
    )
    # The period runs to 2/7 but the grid has no spots in the week of 2/1.
    body = by_desc["(Line 1) M-F 1-2p South Asian"]
    assert (body["start_date"], body["end_date"]) == ("01/11/2027", "01/31/2027")
    assert by_desc["(Line 14) T-Su 7p-12a BNS ROS"]["spot_code"] == h.SPOT_CODE_BONUS


def test_customer_ref_and_notes_follow_the_mediaocean_pattern(est):
    assert hp.default_customer_ref(est) == "Est 40, Order 545"
    assert hp.default_notes(est).split("\n") == [
        "Order 545",
        "CLIENT TOYT Toyota",
        "PRODUCT NCTD Nor Cal Toyota Dealers Ad Assn",
        "ESTIMATE 40 27_TOY_JAN_TRAF_AM_T",
        "CPE: TOYT/NCTD/40",
    ]


def test_strata_order_keeps_its_old_ref_and_note():
    strata = hp.HLEstimate("13933", "JAN26 Asian Cable", "1/5/2026", "2/1/2026", "c", "b", "m", [])
    assert hp.default_customer_ref(strata) == "13933"
    assert hp.default_notes(strata) == "JAN26 Asian Cable"


def test_automation_maps_the_product_name_to_the_stored_customer():
    import hl_automation as h

    est = h._parse_estimates(FIXTURE)[0]
    assert est.client == "Northern California Dealers Association"


@pytest.mark.parametrize(
    "raw, want",
    [
        ("M-F", "MTuWThF"),
        ("TU-F", "TuWThF"),
        ("TU-SU", "TuWThFSaSu"),
        ("SAT", "Sa"),
        ("SA-SU", "SaSu"),
        ("M,W,F", "MWF"),
        ("TH-F", "ThF"),
    ],
)
def test_days(raw, want):
    assert hp._bts_days(raw, "t") == want


@pytest.mark.parametrize(
    "raw, want",
    [
        ("1-2P", "1:00p-2:00p"),
        ("630-7P", "6:30p-7:00p"),
        ("9-1130P", "9:00p-11:30p"),
        ("9P-12A", "9:00p-12:00a"),
        ("9-12A", "9:00p-12:00a"),
        ("11-1P", "11:00a-1:00p"),
        ("12-1P", "12:00p-1:00p"),
        ("10-12N", "10:00a-12:00p"),
        ("6-7A", "6:00a-7:00a"),
    ],
)
def test_time(raw, want):
    assert hp._bts_time(raw, "t") == want


@pytest.mark.parametrize("bad", ["", "PRIME", "13-2P", "1-2", "670-7P"])
def test_unreadable_time_refuses(bad):
    with pytest.raises(ValueError):
        hp._bts_time(bad, "line 1")


def test_unreadable_days_refuse():
    with pytest.raises(ValueError):
        hp._bts_days("WKND", "line 1")


# ── Guards, proven by tampering with the word stream ─────────────────────────


def _tamper(monkeypatch, fn):
    real = cp._cluster_rows

    def fake(words):
        return real(fn([dict(w) for w in words]))

    monkeypatch.setattr(cp, "_cluster_rows", fake)


def _line1_cells(words):
    """The three '5' week cells of line 001 (same row as the '001' word)."""
    top = next((w["top"] for w in words if w["text"] == "001"), None)  # cover page: none
    return [w for w in words if top is not None and abs(w["top"] - top) < 2 and w["text"] == "5"]


def test_untouched_words_still_parse(monkeypatch):
    _tamper(monkeypatch, lambda ws: ws)
    assert len(hp.parse_hl_pdf(FIXTURE)[0].lines) == 14


def test_dropped_cell_refuses(monkeypatch):
    def drop(ws):
        gone = _line1_cells(ws)[:1]
        return [w for w in ws if w not in gone] if gone else ws

    _tamper(monkeypatch, drop)
    with pytest.raises(ValueError, match="TOT says 15"):
        hp.parse_hl_pdf(FIXTURE)


def test_cell_slid_one_column_refuses(monkeypatch):
    def slide(ws):
        for w in _line1_cells(ws)[2:]:  # JAN 25 -> FEB 01
            w["x0"] += 19.3
            w["x1"] += 19.3
        return ws

    _tamper(monkeypatch, slide)
    with pytest.raises(ValueError, match="TOT' row says"):
        hp.parse_hl_pdf(FIXTURE)


def test_renamed_column_refuses(monkeypatch):
    def rename(ws):
        for w in ws:
            if w["text"] == "SIZE":
                w["text"] = "LEN"
        return ws

    _tamper(monkeypatch, rename)
    with pytest.raises(ValueError, match="missing column"):
        hp.parse_hl_pdf(FIXTURE)


def test_changed_rate_refuses(monkeypatch):
    def rate(ws):
        top = next((w["top"] for w in ws if w["text"] == "001"), None)
        for w in ws:
            if top is not None and abs(w["top"] - top) < 2 and w["text"] == "50.00":
                w["text"] = "5.00"
        return ws

    _tamper(monkeypatch, rate)
    with pytest.raises(ValueError, match="lines total"):
        hp.parse_hl_pdf(FIXTURE)


# ── Detection ────────────────────────────────────────────────────────────────


def test_detected_as_hl_from_the_schedule_page():
    from business_logic.services.order_detection_service import OrderDetectionService
    from domain.enums import OrderType

    cover = "Order# 00000545\nClient Toyota\nProduct Nor Cal Toyota Dealers Ad Assn\nEstimate 0040"
    sched = "Brand Time Schedule - CRTV H/L AGENCY\nPERIOD FROM JAN04/27 TO FEB07/27\nLOCAL TV"
    svc = OrderDetectionService()
    assert svc.detect_from_text(cover, sched) == OrderType.HL
    crispin = "Brand Time Schedule - 3131CA CRISPIN AGENCY\nPERIOD FROM AUG10/26 TO NOV01/26"
    assert svc.detect_from_text(cover, crispin) == OrderType.CRISPIN
