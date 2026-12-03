"""Air-check files are named Market_ISCI_Date_Time (Lee 2026-12-03); one producer, three callers."""

import ast
from datetime import datetime
from pathlib import Path
from typing import Optional

_SRC = (Path(__file__).resolve().parents[2] / "datamover_agent" / "agent.py").read_text(
    encoding="utf-8"
)


def _helpers():
    """Load the pure naming helpers without importing the agent (it is a Windows service)."""
    tree = ast.parse(_SRC)
    want = {"_safe", "_filename_ts", "_capture_filename"}
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in want]
    assert {n.name for n in body} == want
    ns = {"datetime": datetime, "Optional": Optional, "_PT": None, "_MARKET_TZ": {}}
    exec(compile(ast.Module(body=body, type_ignores=[]), "agent_helpers", "exec"), ns)
    return ns


def test_name_is_market_isci_date_time():
    f = _helpers()["_capture_filename"]
    assert (
        f("SEA", "MCIM046526VH", "McDonald's", datetime(2026, 12, 2, 11, 40))
        == "SEA_MCIM046526VH_20261202_1140.mp4"
    )


def test_manual_capture_without_isci_keeps_the_client():
    f = _helpers()["_capture_filename"]
    assert f("SFO OTA", None, "Shop LC", datetime(2026, 12, 2, 23, 59)) == (
        "SFO_OTA_Shop_LC_20261202_2359.mp4"
    )
    assert f("NYC", "  ", "Lexus", datetime(2026, 12, 2, 6, 0)) == "NYC_Lexus_20261202_0600.mp4"


def test_every_filename_goes_through_the_one_producer():
    assert "client_s" not in _SRC
    assert _SRC.count("_capture_filename(") == 4  # the def and three callers
