"""Admerasia corrected the ISCIs of the EVM January 2027 Vietnamese IOs by email
(12/15/2026) and did not re-issue the IOs. The correction is a SWAP-like map: Big Mac
moves from ...119 to ...149 while ...149 (McNuggets on the IO) moves to ...148. A
replace done one pair after the other puts both creatives on ...148.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_root = Path(__file__).parent.parent.parent
for _p in (_root, _root / "browser_automation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from browser_automation.parsers import admerasia_isci_corrections as corr  # noqa: E402

_IO = [
    ("MCIV133526VH", "AM EVM Rev 2 SME"),
    ("MCIV119526VH", "ROD EVM Rev 2 Big Mac"),
    ("MCIV149526VH", "ROD EVM Rev 2 McNuggets"),
]
_EMAIL = {
    "AM EVM Rev 2 SME": "MCIV133526VH",
    "ROD EVM Rev 2 Big Mac": "MCIV149526VH",
    "ROD EVM Rev 2 McNuggets": "MCIV148526VH",
}


def _legend():
    return [
        SimpleNamespace(isci_code=i, title=t, language="Vietnamese", duration_sec=15)
        for i, t in _IO
    ]


@pytest.mark.parametrize("order", ["07-MD10-2701VT", "06-MD10-2701VT"])
def test_the_january_evm_orders_get_the_emailed_iscis(order):
    entry = corr.load(order)
    assert entry, f"no correction on file for {order}"
    rows, msgs = corr.apply(_legend(), entry)
    assert {r.title: r.isci_code for r in rows} == _EMAIL
    assert len(msgs) == 1 and "12/15/2026" in msgs[0]


def test_the_january_evm_chinese_order_gets_the_emailed_iscis_per_language():
    # 12/16 email: the IO (11-MD10-2701CT) prints both language blocks one creative off.
    io = [
        ("Cantonese", "MCIC101526VH", "SME"),
        ("Cantonese", "MCIC097526VH", "Big Mac"),
        ("Cantonese", "MCIC113526VH", "McNuggets"),
        ("Mandarin", "MCIM135526VH", "SME"),
        ("Mandarin", "MCIM121526VH", "Big Mac"),
        ("Mandarin", "MCIM151526VH", "McNuggets"),
    ]
    legend = [
        SimpleNamespace(isci_code=i, title=t, language=lang, duration_sec=15) for lang, i, t in io
    ]
    rows, msgs = corr.apply(legend, corr.load("11-MD10-2701CT"))
    assert {(r.language, r.title): r.isci_code for r in rows} == {
        ("Cantonese", "SME"): "MCIC101526VH",
        ("Cantonese", "Big Mac"): "MCIC113526VH",
        ("Cantonese", "McNuggets"): "MCIC112526VH",
        ("Mandarin", "SME"): "MCIM135526VH",
        ("Mandarin", "Big Mac"): "MCIM151526VH",
        ("Mandarin", "McNuggets"): "MCIM150526VH",
    }
    assert len(msgs) == 1 and "12/16/2026" in msgs[0]


def test_the_input_legend_is_not_changed():
    legend = _legend()
    corr.apply(legend, corr.load("07-MD10-2701VT"))
    assert [r.isci_code for r in legend] == [i for i, _ in _IO]


def test_an_order_with_no_correction_is_left_alone():
    assert corr.load("99-MD10-2701CT") is None
    assert corr.load("") is None


def test_a_correction_for_a_code_the_io_does_not_print_refuses():
    with pytest.raises(ValueError, match="does not print"):
        corr.apply(_legend(), {"replace": {"MCIV999526VH": "MCIV148526VH"}})


def test_a_correction_that_gives_two_creatives_one_code_refuses():
    with pytest.raises(ValueError, match="two creatives"):
        corr.apply(_legend(), {"replace": {"MCIV119526VH": "MCIV149526VH"}})


def test_every_correction_on_file_is_well_formed():
    data = json.loads(corr.CORRECTIONS_PATH.read_text(encoding="utf-8"))
    for order, entry in data.items():
        assert entry.get("source"), order
        for old, new in entry["replace"].items():
            assert old != new and old == old.upper() and new == new.upper(), order
