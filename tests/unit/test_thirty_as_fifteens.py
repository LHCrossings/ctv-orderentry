"""':15 traffic on a :30 order' (Lee, 2026-12-07): one ordered :30 is two :15
spots at half the rate, asked once per order and applied by the line writer."""

import inspect
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_ROOT / "src"), str(_ROOT / "browser_automation")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation import thirty_as_fifteens as t15  # noqa: E402


@pytest.mark.parametrize("spelling", [30, "30", ":30", ":30s", "30 seconds", "00:00:30:00"])
def test_every_spelling_of_thirty_seconds_is_read(spelling):
    assert t15.seconds_of(spelling) == 30


def test_unreadable_length_is_none_and_fifteen_is_fifteen():
    assert t15.seconds_of("") is None and t15.seconds_of(":15") == 15


@pytest.mark.parametrize("spots,rate", [(15, 23.0), (11, 21.75), (20, 34.0), (7, 117.65)])
def test_split_keeps_the_line_total_to_the_cent(spots, rate):
    n, spw, cap, half = t15.split(spots, 0, 1, rate)
    assert (n, spw, cap) == (spots * 2, 0, 2)
    assert round(half, 4) == half or abs(round(half, 4) - half) < 1e-9   # fits money(4)
    assert round(n * round(half, 4), 2) == round(spots * rate, 2)


def test_split_leaves_an_unset_cap_for_the_writer_to_calculate():
    assert t15.split(10, 5, None, 50.0) == (20, 10, None, 25.0)


def test_switch_is_off_by_default_and_off_again_after_an_error():
    assert not t15.is_active()
    with pytest.raises(RuntimeError), t15.active(True):
        assert t15.is_active()
        raise RuntimeError
    assert not t15.is_active()


def test_wanted_reads_only_a_gathered_dict():
    assert t15.wanted({t15.INPUT_KEY: True})
    assert not t15.wanted({}) and not t15.wanted(None) and not t15.wanted("y")


def _detail():
    return {
        "total_spots": 37, "total_cost": 801.5, "warnings": [],
        "lines": [
            {"duration": "30", "total_spots": 15, "weekly_spots": [], "rate": 23.0},
            {"duration": "30", "total_spots": 11, "weekly_spots": [5, 6], "rate": 21.75},
            {"duration": "15", "total_spots": 11, "weekly_spots": [], "rate": 10.0},
        ],
    }


def test_detail_shows_thirties_as_fifteens_and_money_is_unchanged():
    before = sum(ln["total_spots"] * ln["rate"] for ln in _detail()["lines"])
    d = t15.convert_detail(_detail())
    assert [(ln["duration"], ln["total_spots"], ln["rate"]) for ln in d["lines"]] == [
        ("15", 30, 11.5), ("15", 22, 10.875), ("15", 11, 10.0)]
    assert d["lines"][1]["weekly_spots"] == [10, 12]
    assert d["total_spots"] == 63 and d["total_cost"] == 801.5
    assert sum(ln["total_spots"] * ln["rate"] for ln in d["lines"]) == before
    assert len(d["warnings"]) == 1


def test_count_of_thirty_second_lines():
    assert t15.thirty_second_lines(_detail()) == 2
    assert t15.thirty_second_lines({"lines": [{"duration": "15"}]}) == 0
    assert t15.thirty_second_lines({"lines": [{"duration": ""}]}) is None
    assert t15.thirty_second_lines({"error": "x"}) is None


def test_bridge_converts_only_when_the_gathered_answer_says_so(monkeypatch):
    from web import parser_bridge as pb

    monkeypatch.setattr(pb, "_parse_order_detail", lambda *a, **k: _detail())
    assert pb.get_order_detail(Path("x.pdf"), "SCWA")["total_spots"] == 37
    assert pb.get_order_detail(Path("x.pdf"), "SCWA", user_inputs={})["total_spots"] == 37
    got = pb.get_order_detail(Path("x.pdf"), "SCWA", user_inputs={t15.INPUT_KEY: True})
    assert got["total_spots"] == 63


def test_line_writer_and_service_are_wired():
    """Structural: the one line writer converts, and the service switches it on
    per order from the gathered answer."""
    import etere_direct_client as edc

    from business_logic.services import order_processing_service as ops

    writer = inspect.getsource(edc.EtereDirectClient.add_contract_line)
    assert "_t15.is_active()" in writer and "_t15.split(" in writer
    assert "is_bookend or is_billboard or is_bottom" in writer
    single = inspect.getsource(ops.OrderProcessingService._process_single_order)
    assert "thirty_as_fifteens.active(thirty_as_fifteens.wanted(order.order_input))" in single


class _Order:
    pdf_path = "x.pdf"

    class order_type:  # noqa: N801
        value = "SCWA"


def _ask(monkeypatch, n30, answer):
    from orchestration.orchestrator import ApplicationOrchestrator as Orchestrator
    from web import parser_bridge as pb

    lines = [{"duration": "30"}] * n30 or [{"duration": "15"}]
    monkeypatch.setattr(pb, "get_order_detail", lambda *a, **k: {"lines": lines})
    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt="": asked.append(prompt) or answer)
    out = Orchestrator._confirm_thirty_as_fifteens(object(), _Order(), {"separation": (15, 0, 0)})
    return out, asked


def test_question_is_asked_only_for_an_order_with_thirties(monkeypatch):
    out, asked = _ask(monkeypatch, 0, "y")
    assert asked == [] and t15.INPUT_KEY not in out


def test_enter_means_no_and_yes_sets_the_flag(monkeypatch):
    out, asked = _ask(monkeypatch, 3, "")
    assert len(asked) == 1 and "Aki assigning :15 traffic to a :30 order" in asked[0]
    assert t15.INPUT_KEY not in out
    out, _ = _ask(monkeypatch, 3, "y")
    assert out[t15.INPUT_KEY] is True and out["separation"] == (15, 0, 0)


def test_question_is_for_sac_water_only(monkeypatch):
    """Lee 12/8: a Crispin order was asked; only SCWA is."""
    monkeypatch.setattr(_Order.order_type, "value", "crispin")
    out, asked = _ask(monkeypatch, 3, "y")
    assert asked == [] and t15.INPUT_KEY not in out
