"""A block stays on a line only when its name's prefix is one of the line's languages
(Lee 12/10/2026, TCAA 3314-3325: Hmong shows on Chinese and Filipino lines)."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "trim_blocks",
    Path(__file__).resolve().parents[2] / "scripts" / "trim_blocks_to_line_language.py",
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


def test_a_line_with_no_single_language_keeps_every_block():
    """Lee 12/10/2026: 'Where no language is listed, we just list all blocks.'"""
    for lang in ("", None, "?", "E", "L"):
        assert tb.keeps(lang, "M - Mandarin News") and tb.keeps(lang, "Hm - Hmong Report REV")


def test_south_asian_keeps_hindi_and_punjabi_blocks():
    assert tb.keeps("SA", "SA - Hindi News") and tb.keeps("SA", "P - Punjabi Hour")
    assert tb.keeps("P", "P - Punjabi Hour") and not tb.keeps("P", "SA - Hindi News")


class _Cur:
    def __init__(self, rows):
        self.rows, self.deleted = rows, []

    def execute(self, sql, params=()):
        if sql.lstrip().startswith("DELETE"):
            self.deleted.extend(params)

    def fetchall(self):
        return self.rows


def test_the_plan_lists_only_lines_with_foreign_blocks_and_never_empties_a_line():
    from browser_automation import block_language_trim as blt

    cur = _Cur(
        [
            (1, "M-Su 7p-12a Chinese", "M/C", 10, "M - News"),
            (1, "M-Su 7p-12a Chinese", "M/C", 11, "Hm - Hmong Report REV"),
            (2, "M-Su 8-10a Korean", "K", 12, "K- Korean Drama Saturday"),
            (3, "BNS ROS", "L", 13, "V - Viet News"),
            (4, "Punjabi line", "P", 14, "SA - Hindi News"),  # would keep nothing: untouched
        ]
    )
    plan = blt.plan_contract(cur, 3314)
    assert [(ln["line_id"], ln["keep"], ln["drop_ids"]) for ln in plan] == [(1, 1, [11])]
    assert blt.apply_plan(cur, plan) == 1 and cur.deleted == [11]
    assert "remove 1 Hm" in blt.describe(plan)[0]


def test_every_entry_runs_the_trim_after_the_language_catalog():
    src = (
        Path(__file__).resolve().parents[2]
        / "src/business_logic/services/order_processing_service.py"
    ).read_text()
    assert src.count("self._trim_blocks_to_line_languages(enriched)") == 2
    for chunk in src.split("self._catalog_line_languages(enriched, order_groups)")[1:]:
        assert chunk.lstrip().startswith("self._trim_blocks_to_line_languages(enriched)")


def test_contract_ranges():
    assert tb._contract_ids("3314-3316,3320") == [3314, 3315, 3316, 3320]
