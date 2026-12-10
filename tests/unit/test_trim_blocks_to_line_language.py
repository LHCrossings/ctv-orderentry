"""A block stays on a line only when its name's prefix is one of the line's languages
(Lee 12/10/2026, TCAA 3314-3325: Hmong shows on Chinese and Filipino lines)."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "trim_blocks", Path(__file__).resolve().parents[2] / "scripts" / "trim_blocks_to_line_language.py"
)
tb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tb)


def test_chinese_keeps_mandarin_and_cantonese_only():
    assert tb.keeps("M/C", "M - Mandarin News") and tb.keeps("M/C", "C - Cantonese Drama")
    assert not tb.keeps("M/C", "Hm - Hmong Report REV")
    assert not tb.keeps("M", "C - Cantonese Drama")


def test_filipino_does_not_keep_hmong():
    assert tb.keeps("T", "T - TV Patrol") and not tb.keeps("T", "Hm - Hmong Entertainment Hour REV")


def test_a_block_name_with_no_space_before_the_dash_still_has_its_prefix():
    assert tb.keeps("K", "K- Korean Drama Saturday")


def test_a_line_with_no_language_keeps_nothing_so_the_script_skips_it():
    assert not tb.keeps("", "M - Mandarin News") and not tb.keeps(None, "M - Mandarin News")


def test_contract_ranges():
    assert tb._contract_ids("3314-3316,3320") == [3314, 3315, 3316, 3320]
