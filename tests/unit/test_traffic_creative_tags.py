"""Saeshe traffic: the lines end with a creative tag (C1, C2 ...) and the user says which
Etere spot each tag is (Lee 12/10/2026)."""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "src", ROOT, ROOT / "browser_automation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from web.routes import orders  # noqa: E402

_PAGE = Path(__file__).resolve().parents[2] / "src/web/templates/traffic/asset_assignment.html"


def _row(line_id, descr, spots, lang, placed=0, durata=450):
    return {
        "line_id": line_id,
        "descr": descr,
        "spots": spots,
        "lang": lang,
        "placed": placed,
        "durata": durata,
    }


def test_lines_group_by_the_tag_at_the_end_of_the_description():
    out = orders.creative_tag_summary(
        [
            _row(1, "M-F Chinese C1", 12, "M/C", placed=5),
            _row(2, "Sa-Su Chinese C1", 4, "M/C"),
            _row(3, "BNS M-W Chinese ROS C2", 3, "M/C"),
            _row(4, "M-F Chinese C10", 2, "M/C"),
            _row(5, "Production", 1, None),
            _row(6, "C1 is not at the end", 1, "M/C"),
        ]
    )
    assert [(t["tag"], t["lines"], t["spots"], t["placed"]) for t in out["tags"]] == [
        ("C1", 2, 16, 5),
        ("C2", 1, 3, 0),
        ("C10", 1, 2, 0),
    ]
    assert out["untagged"] == 2 and out["duration_sec"] == 15


def test_a_chinese_contract_asks_for_a_mandarin_and_a_cantonese_spot_per_tag():
    assert orders.creative_tag_summary([_row(1, "M-F Chinese C1", 1, "M/C")])["languages"] == [
        "Mandarin",
        "Cantonese",
    ]
    assert orders.creative_tag_summary([_row(1, "M-Su Viet C1", 1, "V")])["languages"] == []


def test_the_spot_filter_keeps_only_the_lines_of_the_named_tags():
    sql = orders._build_spot_filter({"line_tags": ["C1", "C3"]})
    assert "RTRIM(cr.DESCRIZIONE) LIKE '% C1'" in sql and "LIKE '% C3'" in sql and " OR " in sql
    # C1 must not take C10..C19: the pattern ends at the tag
    assert "LIKE '% C1%'" not in sql


def test_a_tag_filter_with_no_valid_tag_selects_nothing():
    assert "1 = 0" in orders._build_spot_filter({"line_tags": ["C1'; DROP", "x"]})
    assert "DESCRIZIONE" not in orders._build_spot_filter({})


def test_mandarin_and_cantonese_windows_share_no_spot():
    m = orders._build_spot_filter({"line_tags": ["C1"], "languages": ["Mandarin"]})
    c = orders._build_spot_filter({"line_tags": ["C1"], "languages": ["Cantonese"]})
    assert m != c and "DATENAME(weekday, tp.DATA)" in m and "DATENAME(weekday, tp.DATA)" in c


def test_the_page_offers_saeshe_and_assigns_one_call_per_spot_and_language():
    page = _PAGE.read_text()
    assert '<option value="saeshe">Saeshe (Cache Creek)</option>' in page
    assert "if (client === 'saeshe') return runCreativeTagScan();" in page
    assert "/creative-tags" in page and "line_tags: g.tags" in page
