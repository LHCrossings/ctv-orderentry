"""TCAA: the gather's answers are used ONCE for the whole selection.

12/10/2026 (Lee, Toyota Asian Cable 2027, 12 estimates): the handler called the automation
once per estimate; each call asked "process ALL estimates together?", a yes entered all
twelve under the FIRST estimate's code (`TCAA Toyota 10111`, `...*`, `...**`), the gathered
separation was asked again, and the next estimate asked it all over. The estimates had also
parsed with 0 lines, and twelve empty contracts were written.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in [str(_root), str(_root / "src"), str(_root / "browser_automation")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation import tcaa_automation as ta  # noqa: E402

_GATHERED = {
    "selected_estimates": ["10111", "10113"],
    "order_code_prefix": "TCAA Toyota",
    "description": "Toyota SEA",
    "separation": (25, 0, 0),
}


def _estimate(number, lines=1):
    line = SimpleNamespace(is_bonus=lambda: False, program="Mandarin News")
    return SimpleNamespace(
        estimate_number=number,
        flight_start="1/1/2027",
        flight_end="1/31/2027",
        lines=[line] * lines,
    )


@pytest.fixture
def run(monkeypatch):
    created = []

    def fake_create(estimate, bonus_inputs, separation, code, description):
        created.append((estimate.estimate_number, separation, code, description))
        return 1

    def no_prompt(text=""):
        raise AssertionError(f"asked again: {text!r}")

    monkeypatch.setattr(ta, "_create_tcaa_contract_direct", fake_create)
    monkeypatch.setattr("builtins.input", no_prompt)
    return created


def test_one_pass_over_the_selection_with_no_question_and_each_estimates_own_names(
    run, monkeypatch
):
    monkeypatch.setattr(
        ta, "parse_tcaa_pdf", lambda p: [_estimate("10111"), _estimate("10112"), _estimate("10113")]
    )
    assert ta.process_tcaa_order("x.pdf", pre_gathered_inputs=_GATHERED) is True
    assert run == [
        ("10111", (25, 0, 0), "TCAA Toyota 10111", "Toyota SEA Est 10111"),
        ("10113", (25, 0, 0), "TCAA Toyota 10113", "Toyota SEA Est 10113"),
    ]


def test_an_estimate_with_no_lines_writes_nothing(run, monkeypatch):
    monkeypatch.setattr(
        ta, "parse_tcaa_pdf", lambda p: [_estimate("10111"), _estimate("10113", lines=0)]
    )
    assert ta.process_tcaa_order("x.pdf", pre_gathered_inputs=_GATHERED) is False
    assert run == []


def test_the_gather_refuses_an_estimate_with_no_lines(monkeypatch):
    monkeypatch.setattr(ta, "parse_tcaa_pdf", lambda p: [_estimate("10111", lines=0)])
    monkeypatch.setattr("builtins.input", lambda text="": "")
    assert ta.gather_tcaa_inputs("x.pdf") is None


def test_a_description_that_names_the_estimate_is_kept():
    gathered = {"order_code_prefix": "TCAA Toyota", "description": "Toyota SEA Est 10111 special"}
    assert ta.names_for_estimate("10111", gathered) == (
        "TCAA Toyota 10111",
        "Toyota SEA Est 10111 special",
    )
    assert ta.names_for_estimate("9", {}, "code", "desc") == ("code", "desc")


def test_the_handler_makes_one_call_for_a_gathered_selection():
    import inspect

    from src.business_logic.services.order_processing_service import OrderProcessingService

    body = inspect.getsource(OrderProcessingService._process_tcaa_order)
    assert "pre_gathered_inputs=inp" in body
    assert "for est_num in selected_estimates" not in body


def test_the_header_carries_the_estimate_number_as_customer_order_ref():
    """Lee filled it by hand on twelve contracts (3314-3325, 12/10/2026)."""
    import inspect

    body = inspect.getsource(ta._create_tcaa_contract_direct)
    assert "customer_order_ref=str(estimate.estimate_number)" in body


class _Cur:
    def __init__(self, rows):
        self.rows, self.deleted = rows, []

    def execute(self, sql, params=()):
        if sql.lstrip().startswith("DELETE"):
            self.deleted.extend(params)

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, rows):
        self.cur = _Cur(rows)

    def cursor(self):
        return self.cur


def _client(rows):
    from browser_automation.etere_direct_client import EtereDirectClient

    c = EtereDirectClient.__new__(EtereDirectClient)
    c._conn, c._ph = _Conn(rows), "%s"
    return c


_BLOCKS = [
    (1, "M - Mandarin News"),
    (2, "C - Cantonese Drama"),
    (3, "Hm - Hmong Report REV"),
    (4, "K- Korean Drama Saturday"),
]


def test_a_chinese_line_keeps_only_mandarin_and_cantonese_blocks():
    """Lee 12/10/2026: he deleted the Hmong show from every Chinese and Filipino line by hand."""
    c = _client(_BLOCKS)
    assert c.keep_blocks_with_prefixes(89487, ta.block_prefixes_for("Chinese")) == 2
    assert c._conn.cur.deleted == [3, 4]


def test_a_block_name_with_no_space_before_the_dash_counts_for_its_language():
    c = _client(_BLOCKS)
    assert c.keep_blocks_with_prefixes(1, ta.block_prefixes_for("Korean")) == 3
    assert 4 not in c._conn.cur.deleted


def test_a_line_is_never_left_without_blocks_and_an_unknown_language_removes_nothing():
    c = _client(_BLOCKS)
    assert c.keep_blocks_with_prefixes(1, ["P"]) == 0  # Punjabi chosen, no P block in the window
    assert c.keep_blocks_with_prefixes(1, ta.block_prefixes_for("Unknown")) == 0
    assert c._conn.cur.deleted == []


def test_south_asian_follows_the_hindi_punjabi_answer():
    class _In:
        hindi_punjabi_both = "Hindi"

    assert ta.block_prefixes_for("South Asian", _In()) == ["SA"]
    assert ta.block_prefixes_for("South Asian") == ["SA", "P"]


def test_every_tcaa_line_is_trimmed_to_its_language_as_it_is_written():
    import inspect

    body = inspect.getsource(ta._create_tcaa_contract_direct)
    assert "keep_blocks_with_prefixes(" in body and body.index(
        "keep_blocks_with_prefixes("
    ) < body.index("conn.commit()")
