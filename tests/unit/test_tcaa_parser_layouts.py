"""TCAA grid reader: the 2027 layout and the 2026 layout, each checked against its own totals.

12/10/2026: the 2027 annual added an 'Affil' column and put the show's name on the data row
('CRTV Chinese'). The header test was the literal 'Station Day DP Time Program', so every
estimate parsed to 0 lines without an error and twelve empty contracts were entered.
"""

import sys
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
for _p in [str(_root), str(_root / "src"), str(_root / "browser_automation")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from browser_automation import tcaa_automation as ta  # noqa: E402
from browser_automation.parsers import tcaa_parser as tp  # noqa: E402

_FX = _root / "tests" / "fixtures" / "tcaa_grid"


@pytest.fixture(scope="module")
def real(real_pdfplumber):
    tp.pdfplumber = real_pdfplumber  # the module bound conftest's mock at import
    try:
        yield real_pdfplumber
    finally:
        tp.pdfplumber = sys.modules["pdfplumber"]


def test_2027_annual_reads_twelve_estimates_that_foot(real):
    estimates = tp.parse_tcaa_pdf(str(_FX / "toyota_asian_cable_2027.pdf"))
    assert [e.estimate_number for e in estimates] == [
        "10111", "10112", "10113", "10374", "10375", "10376",
        "10585", "10586", "10587", "10588", "10589", "10590",
    ]  # fmt: skip
    for e in estimates:
        assert len(e.lines) == 10
        assert sum(ln.total_spots for ln in e.lines) == 520
        assert round(sum(ln.total_cost for ln in e.lines), 2) == 10000.00
    first = estimates[0].lines
    assert [(ln.days, ln.time, ln.program, ln.weekly_spots, ln.rate) for ln in first[:2]] == [
        ("M-Sa", "6:00a-7:00a", "Mandarin News", [0, 0, 13, 14, 13], 25.0),
        ("M-Su", "7:00p-12:00a", "Chinese Evening", [0, 0, 35, 35, 35], 25.0),
    ]
    # the automation's own language reader (language_utils), not the parser's copy
    assert [ta.extract_language_from_program(ln.program) for ln in first] == [
        "Mandarin", "Chinese", "Korean", "Vietnamese", "South Asian", "Filipino",
        "Chinese", "Korean", "Vietnamese", "Filipino",
    ]  # fmt: skip
    assert [ln.is_bonus() for ln in first] == [False] * 6 + [True] * 4


def test_2026_layout_is_unchanged(real):
    (estimate,) = tp.parse_tcaa_pdf(str(_FX / "toyota_oct26_2026_layout.pdf"))
    assert estimate.estimate_number == "9715"
    assert [
        (ln.daypart, ln.time, ln.program, ln.weekly_spots, ln.rate) for ln in estimate.lines[:6]
    ] == [
        ("RT", "6:00a-7:00a", "mandarin news", [14, 14, 14], 43.0),
        ("RT", "8:00a-10:00a", "Korean News", [21, 21, 21], 43.0),
        ("RT", "11:00a-1:00p", "Vietnamese", [21, 21, 21], 43.0),
        ("RT", "1:00p-4:00p", "South Asian", [21, 21, 21], 43.0),
        ("RT", "4:00p-7:00p", "Filipino", [21, 21, 21], 43.0),
        ("RT", "7:00p-12:00a", "Chinese evening", [35, 35, 35], 43.0),
    ]
    assert [(ln.daypart, ln.program, ln.total_spots) for ln in estimate.lines[6:]] == [
        ("VE AV", "", 30)
    ] * 5


_PAGE = """Client: X Estimate: 1
# of SPOTS PER WEEK
Station Affil Day DP Time Program IMP(000) Dur 1/3 1/10 Spots Cost
CRTV-Cable M-Su PT 7:00p-12:00a CRTV Chinese 0 30 5 5 10 $25.00
Evening
CRTV-Cable M-Su RT 6:00a-12:00a CRTV Korean 0 30 2 2 4 $0.00
ROS
Station Total: 0 14 $250.00
"""


def test_a_grid_that_does_not_foot_refuses():
    assert len(tp._extract_lines_from_page(_PAGE)) == 2  # the no-op: the page as printed parses
    with pytest.raises(tp.TCAAParseError, match="Station Total"):
        tp._extract_lines_from_page(_PAGE.replace("0 14 $250.00", "0 15 $250.00"))
    with pytest.raises(tp.TCAAParseError, match="row total"):
        tp._extract_lines_from_page(_PAGE.replace("30 5 5 10", "30 5 4 10"))


def test_an_unknown_header_refuses_and_never_returns_no_lines():
    with pytest.raises(tp.TCAAParseError, match="column header"):
        tp._extract_lines_from_page(_PAGE.replace("Station Affil Day", "Outlet Affil Day"))
    with pytest.raises(tp.TCAAParseError, match="week columns"):
        tp._extract_lines_from_page(_PAGE.replace("0 30 5 5 10 $25.00", "0 30 5 10 $25.00"))


def test_a_bonus_row_that_names_its_language_offers_that_ros():
    names = list(ta.ROS_OPTIONS)
    assert names[ta.ros_default_choice("Chinese ROS") - 1] == "Chinese"
    assert names[ta.ros_default_choice("Filopino ROS") - 1] == "Filipino"
    assert ta.ros_default_choice("") is None  # the 2026 'AV' rows name no language
    assert ta.ros_default_choice("Chinese Evening") is None
