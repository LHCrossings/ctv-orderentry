"""SacSewer (Sacramento Area Sewer District) 3Fold media plan — real plan fixture + tampering.

The fixture is the plan Lee dropped on 2026-12-15 (revision 11/25/2026). It carries its
own totals (row totals, a Subtotal per flight, the CAMPAIGN SUMMARY), so every guard is
exercised by mutating the table cells pdfplumber hands the reader.
"""

import copy
import sys
from datetime import date
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in [str(_root), str(_root / "src")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation.parsers import sacsewer_parser as sp  # noqa: E402

FIXTURE = _root / "tests" / "fixtures" / "sacsewer" / "sacsewer_2027_v3.pdf"


@pytest.fixture(scope="module")
def raw(real_pdfplumber):
    """(text, tables) exactly as the reader gets them."""
    texts, tables = [], []
    with real_pdfplumber.open(str(FIXTURE)) as pdf:
        for page in pdf.pages:
            texts.append(page.extract_text() or "")
            tables.extend(page.extract_tables() or [])
    return "\n".join(texts), tables


@pytest.fixture(scope="module")
def plan(raw):
    return sp.build_plan(*raw)


def _flight_tables(tables):
    return [t for t in tables if any(sp._is_grid_header(r) for r in t)]


def test_header(plan):
    assert plan.advertiser == "Sacramento Area Sewer District"
    assert plan.campaign == "26-27 Awareness"
    assert plan.market == "CVC"
    assert plan.billing_cycle == "Calendar"
    assert plan.rates_are_net is True


def test_two_flights_with_the_plans_own_totals(plan):
    jan, spring = plan.flights
    assert (jan.label, jan.start, jan.end) == ("January 2027", date(2027, 1, 4), date(2027, 1, 31))
    assert (jan.paid_spots, jan.bonus_spots, jan.net_total) == (41, 17, 1700.00)
    assert len(jan.lines) == 8
    assert spring.label == "April - May 2027"
    assert (spring.start, spring.end) == (date(2027, 4, 1), date(2027, 5, 30))
    assert (spring.paid_spots, spring.bonus_spots, spring.net_total) == (50, 23, 2085.00)
    assert len(spring.lines) == 6
    assert (plan.total_spots, plan.net_total) == (131, 3785.00)


def test_paid_row(plan):
    ln = plan.flights[0].lines[0]
    assert ln.description == "Mandarin M-F 8p-11:30p"
    assert (ln.days, ln.time, ln.duration) == ("M-F", "8p-11:30p", 30)
    assert (ln.total_spots, ln.net_rate, ln.is_bonus) == (12, 45.00, False)


def test_days_typed_with_spaces_and_a_bare_hour(plan):
    jan = plan.flights[0]
    assert jan.lines[2].description == "Filipino M-F 4p-7p"  # printed "M - F (4p-7p)"
    assert jan.lines[4].description == "Hmong Sa-Su 6-8p"
    assert plan.flights[1].lines[0].time == "7p-9:30p"  # printed "(7p - 9:30p)"


def test_bonus_row_with_two_dayparts_is_one_line_over_the_union(plan):
    jan = plan.flights[0]
    mandarin, filipino = jan.lines[1], jan.lines[3]
    assert mandarin.is_bonus and mandarin.total_spots == 5
    # "M-F (8p-11:30p): Sa-\nSun (8p-12a)" — the cell wraps inside "Sa-Sun"
    assert mandarin.windows == [("M-F", "8p-11:30p"), ("Sa-Su", "8p-12a")]
    assert mandarin.days == "M-Su"
    assert mandarin.description == "BNS Mandarin M-F 8p-11:30p; Sa-Su 8p-12a"
    assert filipino.windows == [("M-F", "4p-7p"), ("Sa-Su", "4p-6p")]
    assert filipino.days == "M-Su"


def test_every_description_names_its_language(plan):
    for ln in plan.lines:
        assert ln.language in ln.description
        assert len(ln.description) <= 60


# ── The plan is its own oracle: every tamper refuses, every no-op parses ──────


def _mutate(raw, fn):
    text, tables = raw
    tables = copy.deepcopy(tables)
    fn(tables)
    return text, tables


def test_no_op_copy_parses_identically(raw, plan):
    again = sp.build_plan(*_mutate(raw, lambda t: None))
    assert [ln.description for ln in again.lines] == [ln.description for ln in plan.lines]


def test_an_inserted_column_is_a_no_op(raw, plan):
    def add_column(tables):
        for t in _flight_tables(tables):
            for row in t:
                if sp._is_grid_header(row):
                    row.insert(4, "Notes")
                else:  # a merged label / Subtotal row has no cell of its own there
                    row.insert(4, "x" if row[1] else None)

    again = sp.build_plan(*_mutate(raw, add_column))
    assert again.net_total == plan.net_total
    assert [ln.description for ln in again.lines] == [ln.description for ln in plan.lines]


def test_a_renamed_rate_column_refuses(raw):
    def rename(tables):
        hdr = next(r for r in _flight_tables(tables)[0] if sp._is_grid_header(r))
        hdr[hdr.index("Spot Cost (NET)")] = "Price"

    with pytest.raises(sp.SacSewerParseError, match="rate"):
        sp.build_plan(*_mutate(raw, rename))


def test_an_unreadable_rate_refuses_instead_of_entering_zero(raw):
    def blank(tables):
        _flight_tables(tables)[0][2][9] = ":30s"

    with pytest.raises(sp.SacSewerParseError, match="amount"):
        sp.build_plan(*_mutate(raw, blank))


def test_a_changed_spot_count_refuses(raw):
    def bump(tables):
        _flight_tables(tables)[0][2][8] = "13"

    with pytest.raises(sp.SacSewerParseError, match="the row says"):
        sp.build_plan(*_mutate(raw, bump))


def test_a_dropped_row_refuses_on_the_subtotal(raw):
    def drop(tables):
        del _flight_tables(tables)[1][3]  # a bonus row: no money, only the count moves

    with pytest.raises(sp.SacSewerParseError, match="Subtotal says 73"):
        sp.build_plan(*_mutate(raw, drop))


def test_a_dropped_flight_refuses_on_the_campaign_summary(raw):
    def drop(tables):
        tables.remove(_flight_tables(tables)[1])

    with pytest.raises(sp.SacSewerParseError, match="CAMPAIGN SUMMARY"):
        sp.build_plan(*_mutate(raw, drop))


def test_a_paid_row_with_two_dayparts_refuses(raw):
    def two(tables):
        _flight_tables(tables)[0][2][3] = "M-F (8p-11:30p); Sa-Su (8p-12a)"

    with pytest.raises(sp.SacSewerParseError, match="two dayparts"):
        sp.build_plan(*_mutate(raw, two))


def test_a_daypart_with_no_time_refuses(raw):
    def strip(tables):
        _flight_tables(tables)[0][2][3] = "M-F evenings"

    with pytest.raises(sp.SacSewerParseError, match="no day and time window"):
        sp.build_plan(*_mutate(raw, strip))


def test_a_daypart_only_half_read_refuses(raw):
    def odd(tables):
        _flight_tables(tables)[0][3][3] = "M-F (8p-11:30p) plus weekends late"

    with pytest.raises(sp.SacSewerParseError, match="cannot read all"):
        sp.build_plan(*_mutate(raw, odd))


def test_a_row_in_another_market_refuses(raw):
    def move(tables):
        _flight_tables(tables)[0][2][1] = "SFO"

    with pytest.raises(sp.SacSewerParseError, match="market"):
        sp.build_plan(*_mutate(raw, move))


# ── Detection: the client is the definer; the other 3Fold clients keep their types ──


@pytest.fixture()
def service():
    from business_logic.services.order_detection_service import OrderDetectionService

    return OrderDetectionService()


def test_detected_as_sacsewer_not_lrccd(service, raw):
    from domain.enums import OrderType

    assert service.detect_from_text(raw[0]) == OrderType.SACSEWER
    assert (
        service.extract_client_name(raw[0], None, OrderType.SACSEWER)
        == "Sacramento Area Sewer District"
    )


def test_other_3fold_clients_keep_their_types(service):
    from domain.enums import OrderType

    lrccd = "Crossings TV MEDIA PLAN\nBuyer Email: christie@3foldcomm.com\nAdvertiser: Los Rios Community College District"
    sacrt = "Crossings TV MEDIA PLAN\nBuyer Email: christie@3foldcomm.com\nAdvertiser: Sacramento Regional Transit"
    assert service.detect_from_text(lrccd) == OrderType.LRCCD
    assert service.detect_from_text(sacrt) == OrderType.SACRT


# ── Planner + bridge ──────────────────────────────────────────────────────────


def test_line_plan_grosses_up_and_caps_each_line(plan):
    from browser_automation import sacsewer_automation as sa

    jan = plan.flights[0]
    lines = sa.line_plan(jan, jan.start, 15.0)
    assert len(lines) == 8
    by = {p["description"]: p for p in lines}
    assert by["Mandarin M-F 8p-11:30p"]["rate"] == 52.94  # $45 net / 0.85
    assert by["Filipino M-F 4p-7p"]["rate"] == 47.06  # $40 net / 0.85
    assert by["Mandarin M-F 8p-11:30p"]["time_range"] == "20:00-23:30"
    union = by["BNS Mandarin M-F 8p-11:30p; Sa-Su 8p-12a"]
    assert (union["days"], union["time_range"], union["rate"]) == ("M-Su", "20:00-23:59", 0.0)
    assert by["BNS Filipino M-F 4p-7p; Sa-Su 4p-6p"]["time_range"] == "16:00-19:00"
    assert by["Hmong Sa-Su 6-8p"]["time_range"] == "18:00-20:00"
    for p in lines:  # every line can hold its spots, and none is asked for 2 in a day
        assert p["max_daily"] == 1
        assert p["max_daily"] * p["active_days"] >= p["total_spots"]


def test_defaults_for_code_and_description(plan):
    from browser_automation import sacsewer_automation as sa

    jan, spring = plan.flights
    assert sa.default_code("3Fold SacSewer", jan.start) == "3Fold SacSewer 2701"
    assert sa.default_code("3Fold SacSewer", spring.start) == "3Fold SacSewer 2704"
    name = "Sacramento Area Sewer District"
    assert sa.default_description(name, jan.start, jan.end) == f"{name} 2701"
    assert sa.default_description(name, spring.start, spring.end) == f"{name} 2704-2705"


def test_run_refuses_when_no_flight_was_selected(plan):
    from browser_automation import sacsewer_automation as sa

    with pytest.raises(ValueError, match="no flight"):
        sa.run_sacsewer_order(plan, {"customer_id": 489})


def test_bridge_detail_is_the_entered_flight_at_net(plan):
    from src.web import parser_bridge as pb

    one = pb._normalize_sacsewer(plan, {"flights": [{"label": "January 2027", "description": "x"}]})
    assert one["rates_are_net"] is True and "sub_orders" not in one
    assert (len(one["lines"]), one["total_spots"], one["total_cost"]) == (8, 58, 1700.00)
    assert (one["flight_start"], one["flight_end"]) == ("2027-01-04", "2027-01-31")

    both = pb._normalize_sacsewer(plan)  # the preview: every flight on the plan
    assert [s["total_cost"] for s in both["sub_orders"]] == [1700.00, 2085.00]
    assert both["total_spots"] == 131 and both["rates_are_net"] is True
