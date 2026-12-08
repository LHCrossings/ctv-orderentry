import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

_PT = ZoneInfo("America/Los_Angeles")

# Etere stores air times in each market's local timezone
MARKET_TZ = {
    "NYC": ZoneInfo("America/New_York"),
    "WDC": ZoneInfo("America/New_York"),
    "MMT": ZoneInfo("America/Chicago"),  # Lee 2026-10-06: MMT runs on Central (was wrongly Eastern)
    "CMP": ZoneInfo("America/Chicago"),
    "HOU": ZoneInfo("America/Chicago"),
    "DAL": ZoneInfo("America/Chicago"),
    "SFO": ZoneInfo("America/Los_Angeles"),
    "SEA": ZoneInfo("America/Los_Angeles"),
    "LAX": ZoneInfo("America/Los_Angeles"),
    "CVC": ZoneInfo("America/Los_Angeles"),
}

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

# market_id (COD_USER) → network label
MARKET_NAMES = {
    1: "NYC",
    2: "CMP",
    3: "HOU",
    4: "SFO",
    5: "SEA",
    6: "LAX",
    7: "CVC",
    8: "WDC",
    9: "MMT",
    10: "DAL",
}

PRE_ROLL_SECS = 20
# Etere re-times an hour while it plays, so a spot can air later than the last time the agent read
# (12/7/2026 as-run: SFO +27 s, SEA +19 s in the 11:30 half hour). A long file is no problem; a
# spot cut off is (Lee 12/7).
POST_ROLL_SECS = 60
LATER_AIRINGS_MAX = 5  # following airings carried per spot row for the per-spot Queue button


def _fetch_etere_spots(
    contract_id: int,
    *,
    upcoming_only: bool = True,
    first_only: bool = True,
    now_pt: datetime | None = None,
) -> list[dict]:
    """The aircheck spot set for a contract: one row per (ISCI, market) first
    airing, future only (the capture set). `upcoming_only=False` keeps aired
    spots and `first_only=False` keeps every airing (the Order Lookup match set).

    With `first_only`, each row also carries `later_airings`: up to
    LATER_AIRINGS_MAX of the SAME spot's following upcoming airings, so the
    page's per-spot Queue button can re-book one spot whose recording was cut
    off without re-queueing the whole order (Lee, 2611 SEA, 2026-11-11) — it
    books the row's airing, or the next one not already on the agent.

    "Upcoming" is decided in Python, in Pacific time, AFTER each row's
    market-local air time is converted — TPALINSE.ORA is market-local (a WDC
    spot at 21:08 is 18:08 PT) while GETDATE() is Pacific, so a SQL compare of
    the two kept an Eastern spot "upcoming" for three hours after it aired and
    the agent, handed a start already in the past, recorded immediately
    (Lee, 3189, 2026-10-27). `now_pt` is naive Pacific; None = now.
    """
    from browser_automation.etere_direct_client import connect as _db_connect

    # Cheap prefilter only; the real cut-off is applied below in PT.
    upcoming_filter = (
        "\n              AND tp.DATA >= CAST(DATEADD(DAY, -1, GETDATE()) AS DATE)"
        if upcoming_only
        else ""
    )
    sql = """
            SELECT
                f.COD_PROGRA   AS isci_code,
                tp.COD_USER    AS market_id,
                tp.DATA        AS air_date,
                tp.ORA         AS air_ora,
                tp.ID_TPALINSE AS tpalinse_id,
                dbo.tcFrames2Msec(dbo.getVideoStandard(tp.COD_USER), tp.ORA) AS air_ms,
                cr.DURATA      AS duration_frames,
                ct.CUSTOMERREF AS customer_ref,
                a.RAG_SOCIAL   AS client_name
            FROM TPALINSE tp
            JOIN trafficPalinse tpa  ON tpa.id_tpalinse      = tp.ID_TPALINSE
            JOIN CONTRATTIRIGHE cr   ON cr.ID_CONTRATTIRIGHE = tpa.id_contrattirighe
            JOIN FILMATI f           ON f.ID_FILMATI          = tp.ID_FILMATI
            JOIN CONTRATTITESTATA ct ON ct.ID_CONTRATTITESTATA = cr.ID_CONTRATTITESTATA
            LEFT JOIN ANAGRAF a      ON a.ID_ANAGRAF           = ct.COMMITTENTE
            WHERE cr.ID_CONTRATTITESTATA = %d%s
              AND f.COD_PROGRA IS NOT NULL
              AND f.COD_PROGRA != ''
              AND tp.NEWTYPE = 'COM'
            ORDER BY f.COD_PROGRA, tp.COD_USER, tp.DATA, tp.ORA
    """ % (contract_id, upcoming_filter)

    if now_pt is None:
        now_pt = datetime.now(_PT).replace(tzinfo=None)
    cutoff_pt = now_pt + timedelta(minutes=10)

    results = []
    first_rows: dict[tuple[str, str], dict] = {}
    with _db_connect() as conn:
        cur = conn.cursor(as_dict=True)
        cur.execute(sql)
        for row in cur.fetchall():
            network = MARKET_NAMES.get(int(row["market_id"]), f"MKT{row['market_id']}")
            isci = row["isci_code"].strip()
            first = first_rows.get((isci, network))
            if (
                first_only
                and first is not None
                and len(first["later_airings"]) >= LATER_AIRINGS_MAX
            ):
                continue

            air_date = row["air_date"]
            if hasattr(air_date, "date"):
                air_date = air_date.date()
            air_secs = int(row["air_ms"]) / 1000
            market_tz = MARKET_TZ.get(network, _PT)
            air_dt_loc = datetime.combine(
                air_date, datetime.min.time(), tzinfo=market_tz
            ) + timedelta(seconds=air_secs)
            air_dt = air_dt_loc.astimezone(_PT).replace(tzinfo=None)  # naive PT for Datamover
            if upcoming_only and air_dt < cutoff_pt:
                continue  # aired (or about to) — rows are in air order, so the next one is the first upcoming

            tz_abbr = air_dt_loc.strftime("%Z")
            h12 = air_dt_loc.hour % 12 or 12
            ampm = "AM" if air_dt_loc.hour < 12 else "PM"
            local_display = (
                f"{air_dt_loc.month}/{air_dt_loc.day} at "
                f"{h12}:{air_dt_loc.strftime('%M:%S')}{ampm} {tz_abbr}"
            )
            airing = {
                "air_ora": int(row["air_ora"]),
                "tpalinse_id": int(row["tpalinse_id"]),
                "air_datetime": air_dt.isoformat(),
                "air_datetime_local": local_display,
                "capture_start": (air_dt - timedelta(seconds=PRE_ROLL_SECS)).isoformat(),
            }

            if first_only and first is not None:
                first["later_airings"].append(airing)  # same spot, a later airing
                continue

            dur_secs = max(5, int(row["duration_frames"] or 0) // 30)

            client_name = (row.get("client_name") or "").strip() or None
            customer_ref = (row.get("customer_ref") or "").strip() or None

            spot = {
                "isci_code": isci,
                "client_name": client_name,
                "customer_ref": customer_ref,
                "network": network,
                "duration_seconds": dur_secs,
                "capture_duration_seconds": dur_secs + PRE_ROLL_SECS + POST_ROLL_SECS,
                **airing,
            }
            if first_only:
                spot["later_airings"] = []
                first_rows[(isci, network)] = spot
            results.append(spot)

    return results


AGENT_URL = "http://100.102.206.113:8765"


def _fetch_agent_status() -> dict:
    import json as _json
    import urllib.request

    try:
        with urllib.request.urlopen(f"{AGENT_URL}/captures", timeout=3) as resp:
            caps = _json.loads(resp.read())
        return {
            "complete": sum(1 for c in caps if c.get("status") == "complete"),
            "complete_ids": [c["id"] for c in caps if c.get("status") == "complete"],
            "scheduled": sum(
                1 for c in caps if c.get("status") in ("scheduled", "pending", "recording")
            ),
            "unreachable": False,
        }
    except Exception:
        return {"complete": 0, "scheduled": 0, "unreachable": True}


def captures_for_contract(contract_id: int) -> dict:
    """Agent captures that belong to this contract, for the Order Lookup summary.

    Captures carry no contract id, so a capture is this contract's when it has
    the same ISCI and market as one of the contract's placed spots and starts
    within a few minutes of that spot's capture window (the same key the
    auto-scheduler dedupes on, loosened for hand-booked captures). Never raises:
    {captures: [...], unreachable: bool}.
    """
    import json as _json
    import urllib.request

    from business_logic.services.order_lookup import match_airchecks

    try:
        spots = _fetch_etere_spots(int(contract_id), upcoming_only=False, first_only=False)
    except Exception as exc:  # noqa: BLE001 - a lookup must not fail on the agent
        return {"captures": [], "unreachable": False, "error": str(exc)}
    if not spots:
        return {"captures": [], "unreachable": False}
    try:
        with urllib.request.urlopen(f"{AGENT_URL}/captures", timeout=3) as resp:
            captures = _json.loads(resp.read())
    except Exception:
        return {"captures": [], "unreachable": True}
    return {"captures": match_airchecks(spots, captures), "unreachable": False}


def schedule_airchecks_for_contract(contract_id: int) -> dict:
    """Auto-schedule airchecks for a contract's upcoming spots on the Datamover
    agent — one capture per first airing (ISCI × market), the same set the manual
    Air Checks page builds. Deduped against captures already on the agent so
    re-assigning a revision (or re-running an assign) never double-books.

    Called from the traffic-assign routes when the contract's customer has
    `auto_aircheck` set. Never raises — returns a summary the UI can show:
    {scheduled, skipped, failed, total, unreachable?, error?}.
    """
    import json as _json
    import urllib.request

    try:
        spots = _fetch_etere_spots(int(contract_id))
    except Exception as exc:  # noqa: BLE001 - report, don't break the assign response
        return {"scheduled": 0, "skipped": 0, "failed": 0, "total": 0, "error": str(exc)}
    if not spots:
        return {"scheduled": 0, "skipped": 0, "failed": 0, "total": 0}

    # Existing captures on the agent → dedup key (ISCI, market, start-to-minute).
    try:
        with urllib.request.urlopen(f"{AGENT_URL}/captures", timeout=4) as resp:
            existing = {
                (
                    str(c.get("isci_code", "")).strip().upper(),
                    str(c.get("network", "")),
                    str(c.get("start_time", ""))[:16],
                )
                for c in _json.loads(resp.read())
            }
    except Exception:
        return {"scheduled": 0, "skipped": 0, "failed": 0, "total": len(spots), "unreachable": True}

    scheduled = skipped = failed = 0
    for s in spots:
        key = (s["isci_code"].strip().upper(), s["network"], s["capture_start"][:16])
        if key in existing:
            skipped += 1
            continue
        payload = _json.dumps(
            {
                "client": s.get("client_name") or s["isci_code"],
                "network": s["network"],
                "duration_seconds": s["capture_duration_seconds"],
                "start_time": s["capture_start"],
                "notes": s.get("customer_ref") or "",
                "isci_code": s["isci_code"],
                "original_ora": s["air_ora"],
                "tpalinse_id": s["tpalinse_id"],
            }
        ).encode()
        req = urllib.request.Request(f"{AGENT_URL}/captures", data=payload, method="POST")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                if 200 <= resp.status < 300:
                    scheduled += 1
                    existing.add(key)
                else:
                    failed += 1
        except Exception:
            failed += 1
    return {"scheduled": scheduled, "skipped": skipped, "failed": failed, "total": len(spots)}


def build_airchecks_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    @router.get("/api/airchecks/status")
    async def aircheck_status():
        status = await asyncio.get_running_loop().run_in_executor(None, _fetch_agent_status)
        return JSONResponse(status)

    @router.get("/airchecks", response_class=HTMLResponse)
    async def airchecks(request: Request):
        return templates.TemplateResponse(request, "airchecks.html")

    @router.get("/api/airchecks/settings")
    async def get_aircheck_settings():
        import json as _json
        import urllib.request

        try:
            with urllib.request.urlopen(f"{AGENT_URL}/settings", timeout=3) as resp:
                return JSONResponse(_json.loads(resp.read()))
        except Exception:
            return JSONResponse({"onedrive_retention_days": 90})

    @router.patch("/api/airchecks/settings")
    async def update_aircheck_settings(request: Request):
        import json as _json
        import urllib.request

        body = await request.body()
        req = urllib.request.Request(f"{AGENT_URL}/settings", data=body, method="PATCH")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return JSONResponse(_json.loads(resp.read()))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    @router.post("/api/airchecks/poll")
    async def poll_agent():
        import json as _json
        import urllib.request

        req = urllib.request.Request(f"{AGENT_URL}/poll", data=b"", method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return JSONResponse(_json.loads(resp.read()))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    @router.post("/api/airchecks/deploy")
    async def deploy_agent():
        import json as _json
        import urllib.request

        req = urllib.request.Request(f"{AGENT_URL}/deploy", data=b"", method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return JSONResponse(_json.loads(resp.read()))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    @router.get("/api/airchecks/etere-spots")
    async def etere_spots(contract_id: int):
        import traceback

        try:
            spots = await asyncio.get_running_loop().run_in_executor(
                None, lambda: _fetch_etere_spots(contract_id)
            )
        except Exception as exc:
            traceback.print_exc()
            raise HTTPException(status_code=500, detail=str(exc))
        return JSONResponse(spots)

    return router
