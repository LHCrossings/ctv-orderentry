"""Crispin order 216085 rev 2 (BAAQMD Winter 2026, Lee 12/8).

Two changes from rev 1 made the order fail as "CHARMAINE: No orders found":
four pages of terms now sit between the cover and the Brand Time Schedule
(the schedule is page 5, the detector read pages 1-2 only), and the bonus
Cantonese row is spelt 'Catonese'.
"""

import sys
from pathlib import Path

import pytest

_root = Path(__file__).parent.parent.parent
for _p in (_root, _root / "src", _root / "browser_automation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from browser_automation.parsers import crispin_parser as cp  # noqa: E402
from browser_automation.parsers.crispin_parser import parse_crispin_pdf  # noqa: E402

FIXTURE = str(_root / "tests" / "fixtures" / "crispin" / "crispin_io_216085_rev2_terms.pdf")
REV1 = str(_root / "tests" / "fixtures" / "crispin" / "crispin_io_216085_net.pdf")


@pytest.fixture(scope="module", autouse=True)
def _use_real_pdfplumber(real_pdfplumber):
    return real_pdfplumber


@pytest.fixture(scope="module")
def order():
    return parse_crispin_pdf(FIXTURE)


def test_schedule_behind_pages_of_terms_is_detected_as_crispin():
    import importlib

    import business_logic.services.pdf_order_detector as det

    importlib.reload(det)  # bind the real pdfplumber, not the suite-wide mock
    from domain.enums import OrderType

    assert det.PDFOrderDetector().detect_order_type(FIXTURE) == OrderType.CRISPIN
    assert det.PDFOrderDetector().detect_order_type(REV1) == OrderType.CRISPIN


def test_paid_and_bonus_lines_are_all_read(order):
    blocks = [ln.language_block for ln in order.lines]
    assert len(blocks) == 8
    assert blocks.count("Cantonese") == 1 and "Catonese" not in blocks
    assert [c.description for c in order.charges] == ["Transaltion Services"]


def test_respell_corrects_a_near_miss_only():
    assert cp._respell_language("Catonese") == "Cantonese"
    assert cp._respell_language("Mandrin News") == "Mandarin News"
    assert cp._respell_language("Cantonese News") == "Cantonese News"
    assert cp._respell_language("Station Promo") == "Station Promo"


def test_rev1_still_parses_the_same():
    assert len(parse_crispin_pdf(REV1).lines) == 4


def test_customer_ref_is_estimate_then_order_like_daviselen(order):
    assert cp.customer_order_ref(order) == "Est 0002, Order 216085"


def test_header_notes_are_the_ios_client_product_estimate_block(order):
    assert cp.header_notes(order).splitlines() == [
        "CLIENT BAAQ Bay Area Air Quality",
        "PRODUCT BAAQ Bay Area Air Quality",
        "ESTIMATE 0002 BAAQMD - WINTER 2026 TV",
        "REVISION 2",
    ]


def test_the_automation_sends_ref_and_notes_to_the_header():
    src = (_root / "browser_automation" / "crispin_automation.py").read_text()
    assert "inputs['customer_ref'] = customer_order_ref(order)" in src
    assert "note=inputs.get('notes', '')" in src
