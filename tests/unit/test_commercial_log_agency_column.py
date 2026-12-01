"""The commercial log's Agency column holds 'Agency' or 'Non-Agency' only.

"Direct" is legacy wording (Lee, 2026-12-01). Every writer of the column goes through
`_canon_agency`, and the two functions that put the value in a cell apply it themselves,
so a caller that passes the old word cannot reach the log.
"""
import io
import re
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook

from backwrite import eterebridge_runner as runner
from backwrite.transformer import _canon_agency, _fill_run_sheet

SRC = Path(__file__).resolve().parents[2] / "src"
LEGACY = ["Direct", "direct", "DIRECT", "client", "", None, "Non-Agency", "non-agency"]


@pytest.mark.parametrize("value", LEGACY)
def test_canonicalizer_never_returns_the_legacy_word(value):
    assert _canon_agency(value) == "Non-Agency"


@pytest.mark.parametrize("value", ["Agency", "agency", " AGENCY ", "A"])
def test_canonicalizer_keeps_agency(value):
    assert _canon_agency(value) == "Agency"


def test_run_sheet_cell_is_canonical_when_a_row_carries_the_legacy_word():
    wb = Workbook()
    ws = wb.active
    ws.append(["Contract", "Agency?"])
    ws.append(["<contract>", "<agency_flag>"])
    ws.append(["<contract>", "<agency_flag>"])
    _fill_run_sheet(ws, [{"contract": "1", "agency_flag": "Direct"},
                         {"contract": "2", "agency_flag": "Agency"}])
    assert [ws.cell(row=r, column=2).value for r in (2, 3)] == ["Non-Agency", "Agency"]


def test_user_input_stamp_is_canonical():
    src = (SRC / "backwrite" / "eterebridge_runner.py").read_text()
    assert 'df["Agency?"] = _canon_agency(agency_flag)' in src
    assert not re.search(r'df\["Agency\?"\]\s*=\s*agency_flag\b', src)


def test_template_writer_is_canonical(monkeypatch):
    monkeypatch.setattr(runner, "_AVAILABLE", False)
    df = pd.DataFrame({"Contract": ["1", "2", "3"], "Agency?": ["Direct", "Agency", None]})
    out = runner.save_to_excel_with_template(df)
    ws = load_workbook(io.BytesIO(out)).active
    assert [ws.cell(row=r, column=2).value for r in (2, 3, 4)] == ["Non-Agency", "Agency", "Non-Agency"]
    assert list(df["Agency?"])[0] == "Direct"  # the caller's frame is not changed


def test_no_backwrite_code_emits_the_legacy_word():
    hits = []
    for path in [*(SRC / "backwrite").glob("*.py"), SRC / "web" / "routes" / "backwrite.py"]:
        for n, line in enumerate(path.read_text().splitlines(), 1):
            code = line.split("#")[0]
            if re.search(r"""["']Direct["']""", code) and "legacy" not in line:
                hits.append(f"{path.name}:{n}")
    assert not hits, hits
