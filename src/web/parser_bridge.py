"""
Parser bridge — dispatches to each agency's parser and normalizes the result
into a single JSON-safe dict for the order detail API endpoint.

Uses duck-typing with multi-alias getattr fallbacks so we don't need a
custom normalizer for every one of the 21 parsers.
"""

import importlib
import re
import sys
from pathlib import Path

# Ensure both src/ and project root (for browser_automation/) are on the path
_project_root = Path(__file__).parent.parent.parent
_src_path = _project_root / "src"
for p in [str(_src_path), str(_project_root)]:
    if p not in sys.path:
        sys.path.insert(0, p)

# ---------------------------------------------------------------------------
# Parser registry: OrderType.value -> (module, function)
# ---------------------------------------------------------------------------

_DISPLAY_NAMES = {
    "ADMERASIA": "Admerasia",
    "CHARMAINE": "Charmaine",
    "DART": "DART",
    "DAVISELEN": "Davis Elen",
    "INTERTREND": "Intertrend",
    "GALEFORCE": "PACO Collective",
    "HL": "H&L Partners",
    "HL_BDR": "H&L BDR",
    "HYPHEN": "Hyphen (DPR)",
    "IGRAPHIX": "iGraphix",
    "IMPACT": "Impact Marketing",
    "IMPRENTA": "Imprenta",
    "LEXUS": "Lexus",
    "MISFIT": "Misfit",
    "OPAD": "OPAD",
    "POLARIS": "Polaris",
    "PROSIO": "Prosio",
    "RPM": "RPM",
    "SACCOUNTYVOTERS": "Sac County Voters",
    "SAGENT": "Sagent Marketing",
    "SCWA": "SCWA",
    "TCAA": "TCAA",
    "TCAA_AV": "TCAA Added Value",
    "TIMEADVERTISING": "Time Advertising",
    "WALLRICH": "Wallrich",
    "WORLDLINK": "WorldLink",
    "THREEOLIVES": "3 Olives Media",
    "XML": "AAAA XML",
    "BVK": "BVK",
    "MEDIASOL": "Media Solutions",
    "RWNY": "Resorts World NY",
    "SIERRADONOR": "Sierra Donor Services",
    "FIGHTTHEBITE": "Fight the Bite",
    "ACM": "American Community Media",
    "TT": "T&T Public Relations",
    "CRISPIN": "Crispin / Bay Area AQMD",
    "NTOOITIVE": "Ntooitive / L.A. Care",
    "SJCOUNTY": "San Joaquin County",
    "HPSJ": "Health Plan of San Joaquin",
    "SANMATEO": "San Mateo County Voters",
    "VIDA": "The Vida Agency (Puget Sound Energy, WA Health Benefit Exchange)",
    "SNOQUALMIE": "Snoqualmie Casino",
    "MEDIAPLAN": "Crossings TV Media Plan",
    "VIEWPOINT": "Viewpoint Ads / Mayor Lurie Proposition",
    "HARRAHS": "Harrah's Northern California",
    "CAFOB": "CA Alliance of Family Owned Businesses PAC",
    "CBM": "California Black Media",
    "GAUGER": "Gauger + Associates",
    "SAESHE": "Saeshe / Cache Creek",
    "ILLOTTERY": "Illinois Lottery / Flowers",
    "POP": "POP",
    "IWCCA": "IW Group / Covered CA",
    "EQC": "EQC / TH Media",
    "LRCCD": "LRCCD / 3Fold Communications",
    "SACRT": "SacRT / Sacramento Regional Transit",
    "SACSEWER": "SacSewer / 3Fold Communications",
    "AI_FALLBACK": "AI Fallback (Claude-extracted)",
}

_REGISTRY = {
    "HYPHEN": ("browser_automation.parsers.hyphen_parser", "parse_hyphen_pdf"),
    "HL": ("browser_automation.parsers.hl_parser", "parse_hl_pdf"),
    "HL_BDR": ("browser_automation.parsers.hl_bdr_parser", "parse_bdr_pdf"),
    "RPM": ("browser_automation.parsers.rpm_parser", "parse_rpm_pdf"),
    "GALEFORCE": ("browser_automation.parsers.galeforce_parser", "parse_galeforce_pdf"),
    "TCAA": ("browser_automation.parsers.tcaa_parser", "parse_tcaa_pdf"),
    "TCAA_AV": ("browser_automation.parsers.tcaa_av_parser", "parse_toyota_av_pdf"),
    "SAGENT": ("browser_automation.parsers.sagent_parser", "parse_sagent_pdf"),
    "MISFIT": ("browser_automation.parsers.misfit_parser", "parse_misfit_pdf"),
    "ADMERASIA": ("browser_automation.parsers.admerasia_parser", "parse_admerasia_pdf"),
    "CHARMAINE": ("browser_automation.parsers.charmaine_parser", "parse_charmaine_pdf"),
    "DAVISELEN": ("browser_automation.parsers.daviselen_parser", "parse_daviselen_pdf"),
    "INTERTREND": ("browser_automation.parsers.intertrend_parser", "parse_intertrend_pdf"),
    "IMPACT": ("browser_automation.parsers.impact_parser", "parse_impact_pdf"),
    "IGRAPHIX": ("browser_automation.parsers.igraphix_parser", "parse_igraphix_pdf"),
    "IMPRENTA": ("browser_automation.parsers.imprenta_parser", "parse_imprenta_file"),
    "LEXUS": ("browser_automation.parsers.lexus_parser", "parse_lexus_file"),
    "OPAD": ("browser_automation.parsers.opad_parser", "parse_opad_pdf"),
    "SACCOUNTYVOTERS": (
        "browser_automation.parsers.saccountyvoters_parser",
        "parse_saccountyvoters_pdf",
    ),
    "SCWA": ("browser_automation.parsers.scwa_parser", "parse_scwa_pdf"),
    "TIMEADVERTISING": (
        "browser_automation.parsers.timeadvertising_parser",
        "parse_timeadvertising_pdf",
    ),
    "WALLRICH": ("browser_automation.parsers.wallrich_parser", "parse_wallrich"),
    "WORLDLINK": ("browser_automation.parsers.worldlink_parser", "parse_worldlink_pdf"),
    "XML": ("browser_automation.parsers.aaaa_xml_parser", "parse_aaaa_xml"),
    "PROSIO": ("browser_automation.parsers.prosio_parser", "parse_prosio_excel"),
    "DART": ("browser_automation.parsers.dart_parser", "parse_dart_xlsx"),
    "POLARIS": ("browser_automation.parsers.polaris_parser", "parse_polaris_file"),
    "THREEOLIVES": ("browser_automation.parsers.threeolives_parser", "parse_threeolives"),
    "BVK": ("browser_automation.parsers.bvk_parser", "parse_bvk_pdf"),
    "MEDIASOL": ("browser_automation.parsers.mediasol_parser", "parse_mediasol_pdf"),
    "RWNY": ("browser_automation.parsers.rwny_parser", "parse_rwny_pdf"),
    "SIERRADONOR": ("browser_automation.parsers.sierra_parser", "parse_sierra"),
    "FIGHTTHEBITE": ("browser_automation.parsers.fightthebite_parser", "parse_fightthebite_file"),
    "ACM": ("browser_automation.parsers.acm_parser", "parse_acm"),
    "TT": ("browser_automation.parsers.tt_parser", "parse_tt_xlsx"),
    # Dispatcher: official Brand Time Schedule IO (.pdf) or proposal (.xlsx/.xlsm)
    "CRISPIN": ("browser_automation.parsers.crispin_parser", "parse_crispin"),
    # Dispatcher: proposal workbook (.xlsx/.xlsm) or its PDF print
    "NTOOITIVE": ("browser_automation.parsers.ntooitive_parser", "parse_ntooitive"),
    "SJCOUNTY": ("browser_automation.parsers.sjcounty_parser", "parse_sjcounty"),
    "HPSJ": ("browser_automation.parsers.hpsj_parser", "parse_hpsj"),
    "SANMATEO": ("browser_automation.parsers.sanmateo_parser", "parse_sanmateo"),
    "VIDA": ("browser_automation.parsers.vida_parser", "parse_vida"),
    "SNOQUALMIE": ("browser_automation.parsers.snoqualmie_parser", "parse_snoqualmie"),
    "MEDIAPLAN": ("browser_automation.parsers.mediaplan_parser", "parse_mediaplan"),
    "VIEWPOINT": ("browser_automation.parsers.viewpoint_parser", "parse_viewpoint"),
    "HARRAHS": ("browser_automation.parsers.harrahs_parser", "parse_harrahs"),
    "CAFOB": ("browser_automation.parsers.cafob_parser", "parse_cafob"),
    "CBM": ("browser_automation.parsers.cbm_parser", "parse_cbm"),
    "GAUGER": ("browser_automation.parsers.gauger_parser", "parse_gauger"),
    "SAESHE": ("browser_automation.parsers.saeshe_parser", "parse_saeshe"),
    "ILLOTTERY": ("browser_automation.parsers.illottery_parser", "parse_illottery"),
    "POP": ("browser_automation.parsers.pop_parser", "parse_pop"),
    "IWCCA": ("browser_automation.parsers.iwcca_parser", "parse_iwcca"),
    "EQC": ("browser_automation.parsers.eqc_parser", "parse_eqc_xlsx"),
    "LRCCD": ("browser_automation.parsers.lrccd_parser", "parse_lrccd_pdf"),
    "SACRT": ("browser_automation.parsers.sacrt_parser", "parse_sacrt_pdf"),
    "SACSEWER": ("browser_automation.parsers.sacsewer_parser", "parse_sacsewer"),
    "AI_FALLBACK": ("browser_automation.parsers.ai_parser", "parse_ai_order"),
}

_MISSING = object()

# Import ROS schedules for bonus line overrides
try:
    from browser_automation.ros_definitions import ROS_SCHEDULES as _ROS_SCHEDULES
except Exception:
    _ROS_SCHEDULES = {}


def _apply_ros_overrides(lines: list[dict]) -> list[dict]:
    """For bonus lines, replace days/time with the standard ROS schedule."""
    result = []
    for ln in lines:
        if ln.get("is_bonus"):
            # Language is the first word of the description (e.g. "Hmong BONUS" → "Hmong")
            lang = (ln.get("description") or "").split()[0].title()
            ros = _ROS_SCHEDULES.get(lang)
            if ros:
                ln = dict(ln, days=ros["days"], time=ros["time"])
        result.append(ln)
    return result


# Language keywords → canonical name used by language_windows.check_language_window.
# Order matters: match the most specific (Cantonese/Mandarin) before "Chinese".
_LANG_KEYWORDS = [
    ("cantonese", "Cantonese"),
    ("mandarin", "Mandarin"),
    ("chinese", "Chinese"),
    ("filipino", "Filipino"),
    ("tagalog", "Filipino"),
    ("vietnamese", "Vietnamese"),
    ("korean", "Korean"),
    ("hmong", "Hmong"),
    ("south asian", "South Asian"),
    ("punjabi", "Punjabi"),
    ("hindi", "Hindi"),
    ("japanese", "Japanese"),
]


def _line_language(ln: dict) -> str:
    """Best-effort canonical language for a normalized line (its language field,
    else scanned from the description). '' if none recognized."""
    # The line's own language field is authoritative when the parser set one
    # ("Chinese" for a Mandarin & Cantonese block); scan the description only
    # as a fallback, or "(Mandarin & Cantonese)" in the title wins by keyword
    # order and the block gets validated against one dialect's window.
    for hay in ((ln.get("language") or "").lower(), (ln.get("description") or "").lower()):
        for kw, canon in _LANG_KEYWORDS:
            if kw in hay:
                return canon
    return ""


def _line_hhmm_range(time_str: str):
    """Normalize a line's time to (from,to) 24h 'HH:MM'. Accepts already-24h
    'HH:MM-HH:MM', am/pm ranges '7p-8p', and 'X to Y' forms. None if unparseable."""
    t = (time_str or "").strip()
    if not t:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})$", t)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}", f"{int(m.group(3)):02d}:{m.group(4)}"
    et = t.lower().replace(" to ", "-").replace(" ", "")
    try:
        from browser_automation.etere_client import EtereClient

        return EtereClient.parse_time_range(et)
    except Exception:
        return None


# Order types that book The Asian Channel (DAL), whose programming schedule is
# entirely different from Crossings TV's. Used only when a line carries no market
# of its own — validating a DAL order against the CTV windows flags every line.
_DAL_ORDER_TYPES = {"DART", "WORLDLINK"}


def find_language_window_issues(file_path, order_type: str) -> list[str]:
    """UNIVERSAL pre-entry validation: return a message for every PAID line whose
    ordered daypart falls outside its language's airing window on the channel it
    was booked on (a messy IO, e.g. a Filipino spot booked in the 7p-12a Chinese
    slot). Bonus/ROS lines are exempt. Best-effort — returns [] on any
    parse/validation error so it can never block entry. Works for any registered
    parser via the shared normalizer.
    """
    try:
        from browser_automation.language_windows import check_language_window

        detail = get_order_detail(Path(file_path), order_type)
    except Exception:
        return []
    if not detail or detail.get("error"):
        return []
    lines: list = list(detail.get("lines") or [])
    for so in detail.get("sub_orders") or []:
        lines.extend(so.get("lines") or [])
    # Channel fallback for lines with no market of their own: the order's markets
    # if they are all DAL, else the order type's own channel.
    order_markets = {_str(m).upper() for m in (detail.get("markets") or []) if _str(m)}
    order_market = (
        "DAL"
        if order_markets == {"DAL"}
        or (not order_markets and order_type.upper() in _DAL_ORDER_TYPES)
        else None
    )
    issues: list[str] = []
    for ln in lines:
        if ln.get("is_bonus"):
            continue
        lang = _line_language(ln)
        if not lang:
            continue
        rng = _line_hhmm_range(_str(ln.get("time")))
        if not rng:
            continue
        mkt = _str(ln.get("market"))
        msg = check_language_window(lang, rng[0], rng[1], market=mkt or order_market)
        if msg:
            ln_no = ln.get("line_number") or "?"
            issues.append(f"Line {ln_no} ({mkt} {lang}): {msg}")
    # One line per sheet row per month (Harrah's) repeats a row's message six
    # times under one line number — say it once.
    return list(dict.fromkeys(issues))


def _get(obj, *attrs, default=None):
    """Return the first non-None attribute found on obj from the given names."""
    for attr in attrs:
        val = getattr(obj, attr, _MISSING)
        if val is not _MISSING and val is not None:
            return val
    return default


def _str(val, default="") -> str:
    if val is None:
        return default
    return str(val).strip()


def _float(val, default=0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _int(val, default=0) -> int:
    try:
        return int(val) if val is not None else default
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Line normalizer
# ---------------------------------------------------------------------------


def _normalize_line(line, idx: int) -> dict:
    description = _str(
        _get(
            line,
            "description",
            "program",
            "daypart",
            "daypart_code",
            "program_name",
            "line_description",
            "language_block",
            "language",
        ),
        default=f"Line {idx + 1}",
    )

    # If the parser has both a language name and a daypart, combine them
    # (e.g. Charmaine: language="Filipino", daypart="M-Sun 8p-9p")
    lang_val = _str(_get(line, "language", "language_block"))
    daypart_val = _str(_get(line, "daypart", "daypart_code"))
    if lang_val and daypart_val and description == daypart_val and lang_val != daypart_val:
        # Only combine if daypart looks like a real schedule (has a time marker)
        import re as _re2

        if _re2.search(r"\d+[ap]|\d:\d{2}", daypart_val, _re2.IGNORECASE):
            description = f"{lang_val} — {daypart_val}"
        else:
            description = lang_val  # garbled OCR — just show language name

    days = _str(_get(line, "days", "day_pattern", "day_string", "day_code", "fix_ros"))
    time = _str(_get(line, "time_str", "time", "time_period", "time_range", "time_slot"))

    # Charmaine: split combined daypart string into days + time when not separately stored
    # Handles both spaced ("M-Sun 8p-9p") and merged ("M-F7p-8p") OCR formats.
    if not days and not time and daypart_val and not getattr(line, "is_bonus", False):
        import re as _re

        _dp_match = _re.match(
            r"^([A-Za-z][-–A-Za-z]*?)(?:\s+|(?=\d))(\d.+)$", daypart_val.strip(), _re.IGNORECASE
        )
        if _dp_match:
            days = _dp_match.group(1).strip()
            time = _dp_match.group(2).strip()
    duration = _str(
        _get(line, "duration", "spot_length", "length", "spot_duration", "duration_seconds")
    )

    # Weekly spots — may be a list or a scalar
    ws_raw = _get(line, "weekly_spots", "spots_per_week")
    if isinstance(ws_raw, (list, tuple)):
        weekly_spots = [_int(x) for x in ws_raw if x is not None]
    elif ws_raw is not None:
        weekly_spots = [_int(ws_raw)]
    else:
        weekly_spots = []

    total_spots = _int(_get(line, "total_spots", "spots", "num_spots"))
    if total_spots == 0 and weekly_spots:
        total_spots = sum(weekly_spots)

    rate = _float(_get(line, "rate", "gross_rate", "net_rate", "rate_per_spot", "cost"))
    _is_bonus_raw = _get(line, "is_bonus", "bonus", default=False)
    is_bonus = bool(_is_bonus_raw() if callable(_is_bonus_raw) else _is_bonus_raw)
    market = _str(_get(line, "market", "market_code"))
    language = _str(_get(line, "language", "language_code"))
    start_date = _str(_get(line, "start_date", "flight_start", "start"))
    end_date = _str(_get(line, "end_date", "flight_end", "end"))
    line_number = _int(_get(line, "line_number", "io_line_number", "line_num"))

    return {
        "description": description,
        "days": days,
        "time": time,
        "duration": duration,
        "weekly_spots": weekly_spots,
        "total_spots": total_spots,
        "rate": rate,
        "is_bonus": is_bonus,
        "market": market,
        "language": language,
        "start_date": start_date,
        "end_date": end_date,
        "line_number": line_number,
    }


# ---------------------------------------------------------------------------
# Order header normalizer
# ---------------------------------------------------------------------------


def _normalize_order(order_obj) -> dict:
    """Extract common header fields from any parser result object."""
    client = _str(
        _get(
            order_obj,
            "client",
            "advertiser",
            "client_name",
            "agency_name",
            "customer_name",
            "company",
        )
    )
    estimate = _str(
        _get(
            order_obj,
            "estimate_number",
            "estimate",
            "order_number",
            "io_number",
            "order_id",
            "estimate_id",
        )
    )
    description = _str(
        _get(
            order_obj,
            "description",
            "campaign",
            "product",
            "campaign_name",
            "order_description",
            "title",
        )
    )
    market_raw = _get(order_obj, "market", "markets", "market_code")
    if isinstance(market_raw, (list, tuple)):
        markets = [_str(m) for m in market_raw if m]
    elif market_raw:
        markets = [_str(market_raw)]
    else:
        markets = []

    flight_start = _str(_get(order_obj, "flight_start", "flight_begin", "start"))
    flight_end = _str(_get(order_obj, "flight_end", "flight_stop", "end"))

    # Some parsers (SCWA) put dates on lines rather than the order header
    if not flight_start or not flight_end:
        lines_for_dates = _get(order_obj, "lines", "line_items", "entries") or []
        starts = [_str(_get(ln, "start_date", "flight_start")) for ln in lines_for_dates]
        ends = [_str(_get(ln, "end_date", "flight_end")) for ln in lines_for_dates]
        starts = [s for s in starts if s]
        ends = [e for e in ends if e]
        if starts and not flight_start:
            flight_start = sorted(starts)[0]
        if ends and not flight_end:
            flight_end = sorted(ends)[-1]
    buyer = _str(_get(order_obj, "buyer", "contact", "buyer_name", "rep"))
    total_spots = _int(_get(order_obj, "total_spots", "spots_total"))
    total_cost = _float(_get(order_obj, "total_cost", "gross_cost", "net_cost", "cost_total"))

    # Lines
    lines_raw = _get(order_obj, "lines", "line_items", "spots", "entries")
    if lines_raw is None:
        lines_raw = []
    normalized_lines = [_normalize_line(ln, i) for i, ln in enumerate(lines_raw)]

    # Recalculate totals from lines if header fields are zero
    if total_spots == 0 and normalized_lines:
        total_spots = sum(ln["total_spots"] for ln in normalized_lines)
    if total_cost == 0.0 and normalized_lines:
        total_cost = sum(
            ln["rate"] * ln["total_spots"] for ln in normalized_lines if not ln["is_bonus"]
        )

    # Warnings — a parser's own findings first (Polaris: the sheet's Total-row spot
    # formula skipping rows), then the generic checks
    warnings = [str(w) for w in (getattr(order_obj, "warnings", None) or [])]
    if getattr(order_obj, "rates_are_net", False):
        warnings.append("Rates in this PDF are NET — gross-up required before entry.")
    if getattr(order_obj, "rate_missing", False):
        warnings.append("One or more lines have a missing rate.")

    # Per-line field validation — flag anything that can't be entered in Etere as-is
    for i, ln in enumerate(normalized_lines, 1):
        label = ln.get("description") or f"Line {i}"
        spots = ln.get("total_spots") or sum(ln.get("weekly_spots") or [])
        if spots <= 0:
            continue
        if ln.get("is_bonus"):
            continue  # Bonus spots are ROS — no specific time/day placement required
        if not ln.get("time"):
            warnings.append(
                f"Line {i} ({label}): missing time range — cannot enter in Etere without it."
            )
        if not ln.get("days"):
            warnings.append(
                f"Line {i} ({label}): missing day pattern — cannot enter in Etere without it."
            )

    # Required fields — things that must be supplied by the user before entry
    _MARKET_OPTIONS = ["CVC", "SFO", "LAX", "SEA", "HOU", "CMP", "WDC", "NYC", "MMT", "DAL"]
    required_fields = []
    if not markets or all(m in ("", "UNKNOWN") for m in markets):
        warnings.append("Market is unknown — select the correct market before entry.")
        required_fields.append(
            {
                "field": "market",
                "label": "Market",
                "type": "select",
                "options": _MARKET_OPTIONS,
            }
        )

    return {
        "client": client,
        "agency": _str(_get(order_obj, "agency", "agency_name")),
        "estimate_number": estimate,
        "description": description,
        "markets": markets,
        "flight_start": flight_start,
        "flight_end": flight_end,
        "buyer": buyer,
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": normalized_lines,
        "warnings": warnings,
        "required_fields": required_fields,
        "rates_are_net": getattr(order_obj, "rates_are_net", False),
    }


# ---------------------------------------------------------------------------
# Agency-specific normalizers (where duck-typing isn't enough)
# ---------------------------------------------------------------------------


def _normalize_admerasia(order) -> dict:
    """Admerasia uses methods rather than plain attributes for key values."""
    # Flight dates
    try:
        start, end = order.get_flight_dates()
        flight_start = start.strftime("%m/%d/%Y") if start else ""
        flight_end = end.strftime("%m/%d/%Y") if end else ""
    except Exception:
        flight_start = flight_end = ""

    # Market — convert DMA name to Etere code
    try:
        market = order.get_market_code()
    except Exception:
        market = _str(_get(order, "markets", default=""))
        if isinstance(market, list):
            market = ", ".join(market)

    # Lines
    lines = []
    for i, ln in enumerate(getattr(order, "lines", []) or []):
        try:
            total = ln.get_total_spots()
        except Exception:
            total = _int(_get(ln, "total_spots", "spots"))

        try:
            rate = float(ln.get_gross_rate())
        except Exception:
            rate = _float(_get(ln, "rate", "gross_rate"))

        try:
            desc = ln.get_description()
        except Exception:
            desc = _str(_get(ln, "description", "program", "days"), default=f"Line {i + 1}")

        daily = getattr(ln, "_daily_spots", None) or getattr(ln, "weekly_spots", None) or []

        lines.append(
            {
                "description": desc,
                "days": _str(getattr(ln, "days", "")),
                "time": _str(getattr(ln, "time", "")),
                "duration": _str(getattr(ln, "duration", getattr(ln, "spot_length", ""))),
                "weekly_spots": [int(x) for x in daily if x is not None],
                "total_spots": total,
                "rate": rate,
                "is_bonus": bool(getattr(ln, "is_bonus", False)),
                "market": market,
                "language": _str(getattr(order, "language", "")),
            }
        )

    total_spots = sum(ln["total_spots"] for ln in lines)
    total_cost = sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"])

    return {
        "client": _str(getattr(order, "client_name", None), default="McDonald's"),
        "estimate_number": _str(getattr(order, "order_number", "")),
        "description": _str(getattr(order, "language", "")),
        "markets": [market] if market else [],
        "flight_start": flight_start,
        "flight_end": flight_end,
        "buyer": "",
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": lines,
        "warnings": [],
    }


def _normalize_igraphix(order) -> dict:
    """iGraphix: lines live in ad_codes; days/time/rate come from the order header."""
    market = _str(getattr(order, "market", ""))
    paid_days = _str(getattr(order, "paid_days", "M-Su"))
    paid_time = _str(getattr(order, "paid_time", ""))
    duration = _str(getattr(order, "spot_duration", ""))
    # The iGraphix IO quotes a NET total; feed the backwrite the NET per-spot
    # rate and flag rates_are_net so it grosses up at full precision (like
    # intertrend/mediasol). Never hand over the pre-grossed rate_per_spot — it
    # is rounded to 2 decimals, and gross_rate × spots × (1-fee) then drifts a
    # few cents off the IO net. The clean number is the net per spot.
    net_total = _float(getattr(order, "net_total", 0.0))
    paid_spots = _int(getattr(order, "paid_spots", 0))
    net_rate = round(net_total / paid_spots, 2) if paid_spots else 0.0

    lines = []
    for i, ac in enumerate(getattr(order, "ad_codes", []) or []):
        is_bonus = bool(getattr(ac, "is_bonus", False))
        lines.append(
            {
                "description": f"{_str(getattr(ac, 'description', ''))} (#{_str(getattr(ac, 'ad_code', ''))})",
                "days": paid_days,
                "time": paid_time,
                "duration": duration,
                "weekly_spots": [],
                "total_spots": _int(getattr(ac, "spots", 0)),
                "rate": 0.0 if is_bonus else net_rate,
                "is_bonus": is_bonus,
                "market": market,
                "language": _str(getattr(order, "language", "")),
                "start_date": _str(getattr(ac, "start_date", "")),
                "end_date": _str(getattr(ac, "end_date", "")),
            }
        )

    total_spots = sum(ln["total_spots"] for ln in lines)
    total_cost = sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"])

    return {
        "client": _str(getattr(order, "client", "")),
        "estimate_number": _str(getattr(order, "purchase_number", "")),
        "description": _str(getattr(order, "language", "")),
        "markets": [market] if market else [],
        "flight_start": _str(getattr(order, "flight_start", "")),
        "flight_end": _str(getattr(order, "flight_end", "")),
        "buyer": "",
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": lines,
        "warnings": [],
        "rates_are_net": True,
    }


def _normalize_iwcca(order) -> dict:
    """IW Group / Covered California: the IO quotes NET. Feed the backwrite the NET
    per-spot rate + rates_are_net (it grosses up at full precision); Etere entry
    grosses up separately from the ANAGRAF commission. Market is a hint only
    ("KBTV" → CVC) — when absent the UI must ask (required_fields)."""
    market = _str(getattr(order, "market_hint", ""))
    lines = []
    for ln in getattr(order, "lines", []) or []:
        is_bonus = bool(getattr(ln, "is_bonus", False))
        lines.append(
            {
                "description": _str(getattr(ln, "description", "")),
                "days": _str(getattr(ln, "days", "")),
                "time": _str(getattr(ln, "time", "")),
                "duration": _str(getattr(ln, "length_sec", "")),
                "weekly_spots": [int(x) for x in getattr(ln, "weekly_spots", []) or []],
                "total_spots": _int(getattr(ln, "total_spots", 0)),
                "rate": 0.0 if is_bonus else _float(getattr(ln, "net_rate", 0.0)),
                "is_bonus": is_bonus,
                "market": market,
                "language": _str(getattr(ln, "language", "")),
                "start_date": _str(getattr(order, "flight_start", "")),
                "end_date": _str(getattr(order, "flight_end", "")),
            }
        )
    total_spots = sum(ln["total_spots"] for ln in lines)
    total_cost = sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"])
    warnings = ["Rates in this IO are NET — entry grosses up by the agency commission."]
    required_fields = []
    if not market:
        warnings.append(
            "Market is not stated on the IO — confirm it before entry (Lee: default CVC)."
        )
        required_fields.append(
            {
                "field": "market",
                "label": "Market",
                "type": "select",
                "options": ["CVC", "SFO", "LAX", "SEA", "HOU", "CMP", "WDC", "NYC", "MMT", "DAL"],
            }
        )
    return {
        "client": "Covered California",
        "agency": "IW Group",
        "estimate_number": _str(getattr(order, "order_no", "")),
        "description": _str(getattr(order, "campaign", "")),
        "markets": [market] if market else [],
        "flight_start": _str(getattr(order, "flight_start", "")),
        "flight_end": _str(getattr(order, "flight_end", "")),
        "buyer": "",
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": lines,
        "warnings": warnings,
        "required_fields": required_fields,
        "rates_are_net": True,
    }


def _normalize_sacsewer(plan, user_inputs=None) -> dict:
    """SacSewer / 3Fold media plan: one contract per flight table, NET rates.

    With the gathered answers (the manifest's ``user_inputs[0]``) the detail holds the
    flights that were ENTERED, each from its answered start date; without them (the
    preview) it holds every flight on the plan. One flight is a flat detail, several
    are sub_orders. The backwrite gets the NET rate + rates_are_net."""
    ui = user_inputs if isinstance(user_inputs, dict) else {}
    chosen = {f.get("label"): f for f in ui.get("flights") or [] if isinstance(f, dict)}
    market = _str(getattr(plan, "market", ""))

    def one(flight) -> dict:
        meta = chosen.get(flight.label, {})
        start = flight.start
        if meta.get("start_date_override"):
            from browser_automation.line_planner import parse_date

            start = max(start, parse_date(meta["start_date_override"]))
        lines = []
        for ln in flight.lines:
            lines.append(
                {
                    "description": _str(ln.description),
                    "days": _str(ln.days),
                    "time": _str(ln.time),
                    "duration": _str(ln.duration),
                    "weekly_spots": [],
                    "total_spots": _int(ln.total_spots),
                    "rate": 0.0 if ln.is_bonus else _float(ln.net_rate),
                    "is_bonus": bool(ln.is_bonus),
                    "market": market,
                    "language": _str(ln.language),
                    "start_date": _str(max(ln.start, start)),
                    "end_date": _str(ln.end),
                }
            )
        return {
            "client": _str(plan.advertiser),
            "agency": _str(plan.agency),
            "estimate_number": "",
            "description": _str(meta.get("description") or f"{plan.campaign} {flight.label}"),
            "markets": [market] if market else [],
            "flight_start": _str(start),
            "flight_end": _str(flight.end),
            "buyer": _str(plan.buyer),
            "total_spots": sum(x["total_spots"] for x in lines),
            "total_cost": round(sum(x["rate"] * x["total_spots"] for x in lines), 2),
            "lines": lines,
            "warnings": ["Rates on this plan are NET — entry grosses up by the agency commission."],
            "required_fields": [],
            "rates_are_net": True,
        }

    flights = [f for f in plan.flights if not chosen or f.label in chosen]
    subs = [one(f) for f in flights]
    if len(subs) == 1:
        return subs[0]
    return {
        "client": _str(plan.advertiser),
        "agency": _str(plan.agency),
        "description": _str(plan.campaign),
        "markets": [market] if market else [],
        "flight_start": subs[0]["flight_start"],
        "flight_end": subs[-1]["flight_end"],
        "buyer": _str(plan.buyer),
        "total_spots": sum(s["total_spots"] for s in subs),
        "total_cost": round(sum(s["total_cost"] for s in subs), 2),
        "lines": [],
        "warnings": list(subs[0]["warnings"]),
        "rates_are_net": True,
        "sub_orders": subs,
    }


def _normalize_gauger(order) -> dict:
    """Gauger + Associates: the IO quotes NET. Feed the backwrite the NET per-spot rate +
    rates_are_net (it grosses up at full precision); Etere entry grosses up separately
    from the ANAGRAF commission. Market comes from the IO's "Market:" line."""
    market = _str(getattr(order, "market_code", ""))
    start = getattr(order, "flight_start", None)
    end = getattr(order, "flight_end", None)
    lines = []
    for ln in getattr(order, "lines", []) or []:
        is_bonus = bool(getattr(ln, "is_bonus", False))
        lines.append(
            {
                "description": _str(getattr(ln, "description", "")),
                "days": _str(getattr(ln, "days", "")),
                "time": _str(getattr(ln, "time", "")),
                "duration": _str(getattr(ln, "length_sec", "")),
                "weekly_spots": [],
                "total_spots": _int(getattr(ln, "spots", 0)),
                "rate": 0.0 if is_bonus else _float(getattr(ln, "net_rate", 0.0)),
                "is_bonus": is_bonus,
                "market": market,
                "language": "",
                "start_date": _str(getattr(ln, "date_from", "")),
                "end_date": _str(getattr(ln, "date_to", "")),
            }
        )
    total_spots = sum(ln["total_spots"] for ln in lines)
    total_cost = sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"])
    return {
        "client": _str(getattr(order, "client_code", "")),
        "agency": _str(getattr(order, "agency", "Gauger + Associates")),
        "estimate_number": _str(getattr(order, "order_number", "")),
        "description": _str(getattr(order, "ad_name", "")),
        "markets": [market] if market else [],
        "flight_start": _str(start) if start else "",
        "flight_end": _str(end) if end else "",
        "buyer": _str(getattr(order, "contact", "")),
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": lines,
        "warnings": ["Rates in this IO are NET — entry grosses up by the agency commission."],
        "required_fields": [],
        "rates_are_net": True,
    }


def _normalize_saeshe(order, user_inputs=None) -> dict:
    """Saeshe (Cache Creek): one NET package amount for the order. The detail is the
    automation's own line plan (what entry writes), with the NET per-spot rate (package
    net / paid spots) + rates_are_net so the backwrite grosses up at full precision."""
    from browser_automation.line_planner import parse_date
    from browser_automation.saeshe_automation import DEFAULT_AGENCY_FEE, line_plan

    ui = user_inputs if isinstance(user_inputs, dict) else {}
    start = order.flight_start
    if ui.get("start_date_override"):
        try:
            start = parse_date(ui["start_date_override"])
        except Exception:
            start = order.flight_start
    plan = line_plan(order, start, float(ui.get("agency_pct") or DEFAULT_AGENCY_FEE))
    market = _str(getattr(order, "market_code", ""))
    lines = [
        {
            "description": p["description"],
            "days": p["days"],
            "time": p["time_range"],
            "duration": _str(p["length_sec"]),
            "weekly_spots": [],
            "total_spots": p["total_spots"],
            "rate": 0.0 if p["is_bonus"] else float(p["net_rate"]),
            "is_bonus": p["is_bonus"],
            "market": market,
            "language": _str(getattr(order, "language_name", "")),
            "start_date": _str(p["date_from"]),
            "end_date": _str(p["date_to"]),
        }
        for p in plan
    ]
    warnings = ["The IO prints one NET package amount — entry grosses up by the agency commission."]
    warnings.extend(getattr(order, "warnings", []) or [])
    return {
        "client": _str(getattr(order, "client", "")),
        "agency": "Saeshe",
        "estimate_number": _str(order.estimate_number),
        "description": _str(getattr(order, "campaign", "")),
        "markets": [market] if market else [],
        "flight_start": _str(min(p["date_from"] for p in plan)) if plan else "",
        "flight_end": _str(max(p["date_to"] for p in plan)) if plan else "",
        "buyer": "Tess Tan",
        "total_spots": sum(ln["total_spots"] for ln in lines),
        "total_cost": round(float(order.net_total), 2),
        "lines": lines,
        "warnings": warnings,
        "required_fields": [],
        "rates_are_net": True,
    }


def _normalize_net_weekly(order, *, agency: str) -> dict:
    """Imprenta and Lexus (IW Group): the sheet quotes NET per spot and the parser
    stores it as ``rate_net`` / ``rate_gross`` with ``spots_by_week`` per line —
    none of the names the generic ``_normalize_line`` looks for, so every line
    normalized to $0 and 0 spots and the one-click backwrite built a $0 Sales
    Confirmation against a $7.5k run sheet (PG&E Wildfire Safety Q4-2026).

    Feed the backwrite the NET rate + ``rates_are_net`` (it grosses up at full
    precision, the iGraphix rule); the parser's rounded ``rate_gross`` is what
    entry wrote to Etere and must never be re-grossed."""
    lines = []
    for ln in getattr(order, "lines", []) or []:
        is_bonus = bool(getattr(ln, "is_bonus", False))
        weekly = [_int(x) for x in (getattr(ln, "spots_by_week", None) or [])]
        ranges = list(getattr(ln, "week_date_ranges", None) or [])
        # Only the weeks that carry spots bound the line's flight.
        active = [r for r, n in zip(ranges, weekly) if n] or ranges
        lines.append(
            {
                "description": _str(getattr(ln, "program", "")),
                "days": _str(getattr(ln, "days", "")),
                "time": _str(getattr(ln, "time", "")),
                "duration": _str(getattr(ln, "duration", "")),
                "weekly_spots": weekly,
                "total_spots": sum(weekly),
                "rate": 0.0 if is_bonus else _float(getattr(ln, "rate_net", 0.0)),
                "is_bonus": is_bonus,
                "market": _str(getattr(ln, "market", "")),
                "language": _str(getattr(ln, "language", "")),
                "start_date": _str(active[0][0]) if active else "",
                "end_date": _str(active[-1][1]) if active else "",
                "line_number": 0,
            }
        )
    total_spots = sum(ln["total_spots"] for ln in lines)
    total_cost = sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"])
    start = getattr(order, "flight_start", None)
    end = getattr(order, "flight_end", None)
    markets = sorted({ln["market"] for ln in lines if ln["market"]})
    primary = _str(getattr(order, "market", ""))
    if primary and primary not in markets:
        markets.append(primary)
    return {
        "client": _str(getattr(order, "client", "")),
        "agency": agency,
        "estimate_number": _str(getattr(order, "estimate", "")),
        "description": _str(getattr(order, "campaign", "")),
        "markets": markets,
        "flight_start": _str(start) if start else "",
        "flight_end": _str(end) if end else "",
        "buyer": "",
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": lines,
        "warnings": ["Rates in this IO are NET — entry grosses up by the agency commission."],
        "required_fields": [],
        "rates_are_net": True,
    }


def _normalize_illottery(order) -> dict:
    """Illinois Lottery house proposal: GROSS Discounted Rates enter verbatim
    (rates_are_net False); the sheet's Net is reconciliation only."""
    from browser_automation.illottery_automation import line_description

    market = _str(getattr(order, "market_code", ""))
    weeks = list(getattr(order, "week_dates", []) or [])
    start = _str(weeks[0]) if weeks else ""
    end = _str(getattr(order, "flight_end", "")) if weeks else ""
    lines = []
    for ln in getattr(order, "lines", []) or []:
        is_bonus = bool(getattr(ln, "is_bonus", False))
        lines.append(
            {
                "description": line_description(ln),
                "days": "",
                "time": _str(getattr(ln, "daypart", "")),
                "duration": _str(getattr(order, "length_sec", "")),
                "weekly_spots": [int(x) for x in getattr(ln, "week_spots", []) or []],
                "total_spots": _int(getattr(ln, "total_spots", 0)),
                "rate": 0.0 if is_bonus else _float(getattr(ln, "rate", 0.0)),
                "is_bonus": is_bonus,
                "market": market,
                "language": "",
                "start_date": start,
                "end_date": end,
            }
        )
    total_spots = sum(ln["total_spots"] for ln in lines)
    total_cost = sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"])
    return {
        "client": _str(getattr(order, "advertiser", "Illinois Lottery")),
        "agency": _str(getattr(order, "agency", "Flowers Communications Group")),
        "estimate_number": "",
        "description": _str(getattr(order, "flight_estimate", "")),
        "markets": [market] if market else [],
        "flight_start": start,
        "flight_end": end,
        "buyer": _str(getattr(order, "contact", "")),
        "total_spots": total_spots,
        "total_cost": round(total_cost, 2),
        "lines": lines,
        "warnings": [],
        "required_fields": [],
        "rates_are_net": False,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_DIRECT_DB_KEYS = {
    "LEXUS",
    "RPM",
    "WORLDLINK",
    "TIMEADVERTISING",
    "IGRAPHIX",
    "CHARMAINE",
    "HL",
    "HL_BDR",
    "ADMERASIA",
    "SAGENT",
    "GALEFORCE",
    "HYPHEN",
    "INTERTREND",
    "SIERRADONOR",
    "PROSIO",
    "SCWA",
    "RWNY",
    "TCAA_AV",
    "SACCOUNTYVOTERS",
    "TCAA",
    "MISFIT",
    "IMPACT",
    "IMPRENTA",
    "DAVISELEN",
    "BVK",
    "DART",
    "MEDIASOL",
    "OPAD",
    "POLARIS",
    "THREEOLIVES",
    "WALLRICH",
    "XML",
    "FIGHTTHEBITE",
    "ACM",
    "TT",
    "CRISPIN",
    "NTOOITIVE",
    "VIDA",
    "SNOQUALMIE",
    "MEDIAPLAN",
    "VIEWPOINT",
    "HARRAHS",
    "SJCOUNTY",
    "HPSJ",
    "SANMATEO",
    "CAFOB",
    "CBM",
    "GAUGER",
    "SAESHE",
    "ILLOTTERY",
    "POP",
    "IWCCA",
    "EQC",
    "LRCCD",
    "SACRT",
    "SACSEWER",
    "AI_FALLBACK",
}

# All direct-DB parsers are white pill by default. New parsers built from scratch
# go directly into both sets. Pink pill was only needed during the Selenium→DirectDB
# conversion phase (now complete).
_DIRECT_DB_TESTED_KEYS = {
    "ADMERASIA",
    "BVK",
    "CHARMAINE",
    "THREEOLIVES",
    "DART",
    "DAVISELEN",
    "GALEFORCE",
    "HL",
    "HL_BDR",
    "HYPHEN",
    "IMPACT",
    "IGRAPHIX",
    "IMPRENTA",
    "INTERTREND",
    "LEXUS",
    "MEDIASOL",
    "MISFIT",
    "OPAD",
    "POLARIS",
    "PROSIO",
    "RPM",
    "RWNY",
    "SAGENT",
    "SACCOUNTYVOTERS",
    "SCWA",
    "SIERRADONOR",
    "TCAA",
    "TCAA_AV",
    "TIMEADVERTISING",
    "WALLRICH",
    "WORLDLINK",
    "XML",
    "FIGHTTHEBITE",
    "ACM",
    "TT",
    "CRISPIN",
    "NTOOITIVE",
    "VIDA",
    "SNOQUALMIE",
    "MEDIAPLAN",
    "VIEWPOINT",
    "HARRAHS",
    "SJCOUNTY",
    "HPSJ",
    "SANMATEO",
    "CAFOB",
    "CBM",
    "GAUGER",
    "SAESHE",
    "ILLOTTERY",
    "POP",
    "IWCCA",
    "EQC",
    "LRCCD",
    "SACRT",
    "SACSEWER",
}


def list_parsers() -> list[dict]:
    """Return display info for every registered parser, sorted by display name."""
    return sorted(
        [
            {
                "key": k,
                "name": _DISPLAY_NAMES.get(k, k),
                "direct_db": k in _DIRECT_DB_KEYS,
                "tested_db": k in _DIRECT_DB_TESTED_KEYS,
            }
            for k in _REGISTRY
        ],
        key=lambda x: x["name"].lower(),
    )


def _normalize_harrahs(order, user_inputs: dict | None = None) -> dict:
    """Harrah's Northern California: Charmaine's Monthly Estimate workbook has one
    row per daypart with a MONTHLY spot count and no dates at all — the flight
    (start Monday, number of months) is answered at the gather. The generic
    normalizer stored one month's spots and money, so the first backwrite
    (3231, 2026-10-30) reconciled $2,560 / 66 paid against Etere's $15,360 /
    396. Walk the automation's own planner (`order_plan`, what the entry wrote)
    so the IO detail is one dated line per row per broadcast month. The start
    and month count come from the gathered answers when known (manifest
    ``user_inputs[0]``), else the gather's defaults, and the preview says so."""
    from browser_automation.harrahs_automation import DEFAULT_MARKET, default_start, order_plan
    from browser_automation.line_planner import parse_date

    base = _normalize_order(order)
    ui = user_inputs if isinstance(user_inputs, dict) else {}
    start = None
    if ui.get("start_date_override"):
        try:
            start = parse_date(ui["start_date_override"])
        except Exception:  # noqa: BLE001 - fall through to the default
            start = None
    assumed = start is None
    start = start or default_start()
    months = _int(ui.get("months")) or _int(getattr(order, "months", 0)) or 6
    market = _str(getattr(order, "market_code", "")) or DEFAULT_MARKET
    row_no = {id(ln): i + 1 for i, ln in enumerate(order.lines)}

    lines = []
    for p in order_plan(order, start, months):
        ln = p["line"]
        lines.append(
            {
                "description": p["description"],
                "days": p["days"],
                "time": _str(getattr(ln, "time", "")),
                "duration": _str(getattr(ln, "duration", "")),
                "weekly_spots": [],
                "total_spots": _int(p["total_spots"]),
                "rate": 0.0 if p["is_bonus"] else _float(getattr(ln, "rate", 0)),
                "is_bonus": bool(p["is_bonus"]),
                "market": market,
                "language": _str(getattr(ln, "language", "")),
                "start_date": p["date_from"].strftime("%m/%d/%Y"),
                "end_date": p["date_to"].strftime("%m/%d/%Y"),
                "line_number": row_no[id(ln)],
            }
        )
    warnings = list(base.get("warnings") or [])
    if assumed:
        warnings.append(
            f"The sheet carries no flight dates — shown from {start.month}/{start.day}/{start.year} "
            f"for {months} month(s); the gather asks for the start date and month count."
        )
    base.update(
        {
            "markets": [market],
            "flight_start": lines[0]["start_date"] if lines else "",
            "flight_end": lines[-1]["end_date"] if lines else "",
            "total_spots": sum(ln["total_spots"] for ln in lines),
            "total_cost": round(
                sum(ln["rate"] * ln["total_spots"] for ln in lines if not ln["is_bonus"]), 2
            ),
            "lines": lines,
            "warnings": warnings,
            "rates_are_net": True,
        }
    )
    return base


def _normalize_sagent(order) -> dict:
    """SAGENT normalizer: same as generic but injects per-line start/end dates
    from weekly spot distribution and week column dates."""
    result = _normalize_order(order)

    week_start_dates = getattr(order, "week_start_dates", []) or []
    flight_end_str = getattr(order, "flight_end", "") or ""
    raw_lines = getattr(order, "lines", []) or []

    if not (week_start_dates and flight_end_str and raw_lines):
        return result

    from datetime import datetime, timedelta

    _month_map = {
        "Jan": 1,
        "Feb": 2,
        "Mar": 3,
        "Apr": 4,
        "May": 5,
        "Jun": 6,
        "Jul": 7,
        "Aug": 8,
        "Sep": 9,
        "Oct": 10,
        "Nov": 11,
        "Dec": 12,
    }
    year = int(flight_end_str.split("/")[-1])
    week_dates = []
    for item in week_start_dates:
        parts = str(item).strip().split()
        if len(parts) == 2 and parts[0] in _month_map:
            week_dates.append(datetime(year, _month_map[parts[0]], int(parts[1])).date())

    flight_end_date = datetime.strptime(flight_end_str, "%m/%d/%Y").date()

    for raw_line, norm_line in zip(raw_lines, result["lines"]):
        weekly_spots = list(getattr(raw_line, "weekly_spots", []) or [])
        if not weekly_spots or not week_dates:
            continue
        n = min(len(weekly_spots), len(week_dates))
        first_idx = next((i for i in range(n) if weekly_spots[i] > 0), None)
        last_idx = next((i for i in range(n - 1, -1, -1) if weekly_spots[i] > 0), None)
        if first_idx is None:
            continue
        start_d = week_dates[first_idx]
        end_d = min(week_dates[last_idx] + timedelta(days=6), flight_end_date)
        norm_line["start_date"] = start_d.strftime("%m/%d/%Y")
        norm_line["end_date"] = end_d.strftime("%m/%d/%Y")

    return result


def get_order_detail(file_path: Path, order_type: str, user_inputs: dict | None = None) -> dict:
    """The order's normalized detail, as it was ENTERED: when the gathered
    answers say :15 traffic runs on a :30 order, every :30 line is shown as a
    :15 line with doubled spots at half the rate, so the backwrite reconciles
    with Etere. See `_parse_order_detail` for the fields."""
    detail = _parse_order_detail(file_path, order_type, user_inputs)
    from browser_automation import thirty_as_fifteens

    if thirty_as_fifteens.wanted(user_inputs):
        detail = thirty_as_fifteens.convert_detail(detail)
    return detail


def _parse_order_detail(file_path: Path, order_type: str, user_inputs: dict | None = None) -> dict:
    """
    Parse the given file and return a normalized detail dict.

    Args:
        file_path: Path to the order file
        order_type: OrderType.value string (e.g. "HYPHEN", "HL")
        user_inputs: the gathered answers for this order when known (the
            manifest's ``user_inputs[0]``) — an order whose flight is not on
            the document (Harrah's) is dated from them, else from the gather's
            own defaults

    Returns:
        dict with keys: client, estimate_number, description, markets,
        flight_start, flight_end, buyer, total_spots, total_cost, lines, warnings
        Plus a top-level "error" key if parsing fails.
    """
    order_type = order_type.upper()
    if order_type not in _REGISTRY:
        return {"error": f"No parser available for order type '{order_type}'."}

    module_name, func_name = _REGISTRY[order_type]
    try:
        module = importlib.import_module(module_name)
        parse_fn = getattr(module, func_name)
    except Exception as e:
        return {"error": f"Could not load parser: {e}"}

    try:
        raw = parse_fn(str(file_path))
    except Exception as e:
        return {"error": f"Parser error: {e}"}

    # Handle parsers that return tuples (RPM returns (order, lines))
    if isinstance(raw, tuple):
        order_obj, lines = raw[0], raw[1] if len(raw) > 1 else []
        if order_obj is None:
            return {"error": "Parser returned no order data."}
        # Attach lines to order_obj if it doesn't already have them.
        # Frozen dataclasses (e.g. RPMOrder) raise FrozenInstanceError on setattr —
        # swallow it; the fallback below picks up lines from the tuple directly.
        if not getattr(order_obj, "lines", None) and not getattr(order_obj, "line_items", None):
            try:
                object.__setattr__(order_obj, "lines", lines) if hasattr(
                    order_obj, "__slots__"
                ) else setattr(order_obj, "lines", lines)
            except AttributeError:
                pass
        result = _normalize_order(order_obj)
        if not result["lines"] and lines:
            result["lines"] = [_normalize_line(ln, i) for i, ln in enumerate(lines)]
        result["lines"] = _apply_ros_overrides(result["lines"])
        return result

    # Handle parsers that return a list (HL, TCAA, CHARMAINE, IMPACT, etc.)
    if isinstance(raw, list):
        if not raw:
            return {"error": "Parser returned an empty list."}
        if len(raw) == 1:
            result = _normalize_order(raw[0])
            result["lines"] = _apply_ros_overrides(result["lines"])
            return result

        # Multiple orders in one PDF — return each as a sub_order
        def _norm_with_ros(item):
            r = _normalize_order(item)
            r["lines"] = _apply_ros_overrides(r["lines"])
            return r

        sub_orders = [_norm_with_ros(item) for item in raw]
        # Roll up totals for the top-level summary
        all_warnings = []
        for s in sub_orders:
            all_warnings.extend(s.get("warnings", []))
        return {
            "client": sub_orders[0].get("client", ""),
            "description": sub_orders[0].get("description", ""),
            "markets": list({m for s in sub_orders for m in s.get("markets", [])}),
            "flight_start": sub_orders[0].get("flight_start", ""),
            "flight_end": sub_orders[-1].get("flight_end", "")
            or sub_orders[0].get("flight_end", ""),
            "buyer": sub_orders[0].get("buyer", ""),
            "total_spots": sum(s.get("total_spots", 0) for s in sub_orders),
            "total_cost": round(sum(s.get("total_cost", 0.0) for s in sub_orders), 2),
            "lines": [],
            "warnings": list(dict.fromkeys(all_warnings)),
            # Roll up so the backwrite manifest's top-level flag is right for
            # multi-order PDFs too (net-rate HL: gross-up must not silently skip).
            "rates_are_net": any(s.get("rates_are_net") for s in sub_orders),
            "sub_orders": sub_orders,
        }

    # Single object — agency-specific normalizers where needed
    if order_type == "ADMERASIA":
        result = _normalize_admerasia(raw)
    elif order_type == "IGRAPHIX":
        result = _normalize_igraphix(raw)
    elif order_type == "IWCCA":
        result = _normalize_iwcca(raw)
    elif order_type == "GAUGER":
        result = _normalize_gauger(raw)
    elif order_type == "SACSEWER":
        result = _normalize_sacsewer(raw, user_inputs)
    elif order_type == "SAESHE":
        result = _normalize_saeshe(raw, user_inputs)
    elif order_type == "ILLOTTERY":
        result = _normalize_illottery(raw)
    elif order_type == "IMPRENTA":
        result = _normalize_net_weekly(raw, agency="Imprenta")
    elif order_type == "LEXUS":
        result = _normalize_net_weekly(raw, agency="IW Group")
    elif order_type == "SAGENT":
        result = _normalize_sagent(raw)
    elif order_type == "HARRAHS":
        result = _normalize_harrahs(raw, user_inputs)
    else:
        result = _normalize_order(raw)
    result["lines"] = _apply_ros_overrides(result["lines"])
    return result
