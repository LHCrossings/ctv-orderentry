"""
Datamover Aircheck Agent
Runs on the Datamover Windows machine.
Accepts capture requests from Control Room, runs FFmpeg, serves downloads.

Run: python agent.py
     (or: uvicorn agent:app --host 0.0.0.0 --port 8765)
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

try:
    _PT = ZoneInfo("America/Los_Angeles")
    _MARKET_TZ = {
        "NYC": ZoneInfo("America/New_York"),
        "WDC": ZoneInfo("America/New_York"),
        "MMT": ZoneInfo("America/Chicago"),
        "CMP": ZoneInfo("America/Chicago"),
        "HOU": ZoneInfo("America/Chicago"),
        "DAL": ZoneInfo("America/Chicago"),
        "SFO": ZoneInfo("America/Los_Angeles"),
        "SEA": ZoneInfo("America/Los_Angeles"),
        "LAX": ZoneInfo("America/Los_Angeles"),
        "CVC": ZoneInfo("America/Los_Angeles"),
    }
except Exception:
    logging.warning(
        "tzdata not available — filename timestamps will use server local time. Run: pip install tzdata"
    )
    _PT = None
    _MARKET_TZ = {}


def _filename_ts(start_dt_pt: datetime, network: str) -> str:
    """Return YYYYMMDD_HHMM in the market's local timezone (filename only)."""
    if _PT is None:
        return start_dt_pt.strftime("%Y%m%d_%H%M")
    tz = _MARKET_TZ.get(network, _PT)
    return start_dt_pt.replace(tzinfo=_PT).astimezone(tz).strftime("%Y%m%d_%H%M")


# ── CONFIG ───────────────────────────────────────────────────────────────────
FFMPEG = "ffmpeg"  # update if not in PATH: r"C:\ffmpeg\bin\ffmpeg.exe"
OUTPUT_DIR = Path(r"C:\Airchecks")
DB_FILE = OUTPUT_DIR / "captures.json"
SRT_HOST = "44.235.103.12"
PORT = 8765

ETERE_DB_SERVER = "100.85.38.72"  # Etere SQL Server (internal 10.0.0 or Tailscale)
ETERE_DB_NAME = "Etere_crossing"
POLL_INTERVAL_SEC = 60  # loop tick
POLL_FAR_INTERVAL_SEC = 600  # a capture further out than the near window is re-read this often
POLL_NEAR_WINDOW_SEC = 900  # inside the last 15 minutes a capture is re-read every tick
POLL_STOP_BEFORE_SEC = 30  # too close to its start to cancel and re-arm safely
PRE_ROLL_SEC = 20  # mirrors PRE_ROLL_SECS in src/web/routes/airchecks.py
RESCHEDULE_MIN_SHIFT_SEC = 5  # must stay below the pre-roll, or an earlier move cuts the head off
MATCH_MAX_DISTANCE_SEC = 3 * 3600  # an ISCI airing further than this is another airing, not ours

# ── OneDrive auto-upload ──────────────────────────────────────────────────────
ONEDRIVE_ROOT = Path(r"C:\Users\usrdm1\OneDrive - crossingstv.com\Airchecks")
ONEDRIVE_RETENTION_DAYS = 90  # overridden at runtime by /settings PATCH
SETTINGS_FILE = OUTPUT_DIR / "settings.json"

# Client name → agency subfolder inside ONEDRIVE_ROOT
CLIENT_AGENCY: dict[str, str] = {
    "McDonald's": "Admerasia",
    "Seoul Medical Group": "Admerasia",
    "Lexus Dealer Association": "Lexus",
}

NETWORK_PORTS: dict[str, int] = {
    "NYC": 6014,
    "WDC": 6017,
    "CMP": 6010,
    "HOU": 6012,
    "SEA": 6002,
    "SFO": 6004,
    "CVC": 6006,
    "LAX": 6008,
    "DAL": 6015,
    "MMT": 6019,
    "SFO OTA": 6016,
    "CVC OTA": 6018,
}

# Etere COD_USER integer for each network — used for tcFrames2Msec conversion
NETWORK_COD_USER: dict[str, int] = {
    "NYC": 1,
    "CMP": 2,
    "HOU": 3,
    "SFO": 4,
    "SEA": 5,
    "LAX": 6,
    "CVC": 7,
    "WDC": 8,
    "MMT": 9,
    "DAL": 10,
    "SFO OTA": 4,
    "CVC OTA": 7,
}

# Hours to ADD to market-local time to arrive at PT (agent runs in PT).
# ET is always 3h ahead of PT; CT always 2h ahead; PT markets are 0.
NETWORK_TO_PT_HOURS: dict[str, int] = {
    "NYC": -3,
    "WDC": -3,
    "MMT": -2,
    "CMP": -2,
    "HOU": -2,
    "DAL": -2,
    "SFO": 0,
    "SEA": 0,
    "LAX": 0,
    "CVC": 0,
    "SFO OTA": 0,
    "CVC OTA": 0,
}
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(title="Datamover Aircheck Agent", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

captures: dict[str, dict] = {}
_tasks: dict[str, asyncio.Task] = {}
_poll_state: dict = {
    "last_attempted": None,
    "last_succeeded": None,
    "last_error": None,
    "candidate_count": 0,
}


def _load_settings() -> None:
    global ONEDRIVE_RETENTION_DAYS
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            ONEDRIVE_RETENTION_DAYS = int(
                data.get("onedrive_retention_days", ONEDRIVE_RETENTION_DAYS)
            )
        except Exception:
            pass


def _save_settings() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps({"onedrive_retention_days": ONEDRIVE_RETENTION_DAYS}, indent=2), encoding="utf-8"
    )


def _load_db() -> None:
    if DB_FILE.exists():
        try:
            data: dict = json.loads(DB_FILE.read_text(encoding="utf-8"))
            for cap in data.values():
                if cap.get("status") == "recording":
                    # Was actively recording when agent stopped — genuinely lost
                    cap["status"] = "error"
                    cap["error"] = "Agent restarted during capture"
                # backfill fields added after initial deployment
                cap.setdefault("last_polled_at", None)
                cap.setdefault("reschedule_history", [])
                # pending/scheduled captures are re-queued in startup()
            captures.update(data)
        except Exception:
            pass


async def _requeue_scheduled() -> None:
    now = datetime.now()
    for cap_id, cap in list(captures.items()):
        if cap.get("status") not in ("pending", "scheduled"):
            continue
        start_dt = datetime.fromisoformat(cap["start_time"])
        window_end = start_dt + timedelta(seconds=cap.get("duration_seconds", 0))
        if window_end < now:
            # Window has fully passed — missed it
            cap["status"] = "error"
            cap["error"] = "Missed: agent was offline during scheduled window"
        else:
            # Still time to record — re-queue (delay=0 if start already passed)
            delay = max(0.0, (start_dt - now).total_seconds())
            cap["status"] = "pending"
            _tasks[cap_id] = asyncio.create_task(_schedule(cap_id, delay))
    _save_db()


@app.on_event("startup")
async def startup() -> None:
    _load_settings()
    _load_db()
    await _requeue_scheduled()
    asyncio.create_task(_poll_spots())
    asyncio.create_task(_onedrive_cleanup_loop())


async def _onedrive_cleanup_loop() -> None:
    """Once a day: delete files from OneDrive older than ONEDRIVE_RETENTION_DAYS."""
    while True:
        cutoff = datetime.now() - timedelta(days=ONEDRIVE_RETENTION_DAYS)
        deleted = 0
        try:
            for f in ONEDRIVE_ROOT.rglob("*.mp4"):
                try:
                    if datetime.fromtimestamp(f.stat().st_mtime) < cutoff:
                        f.unlink()
                        deleted += 1
                        # Remove empty parent dirs (but not ONEDRIVE_ROOT itself)
                        try:
                            if f.parent != ONEDRIVE_ROOT and not any(f.parent.iterdir()):
                                f.parent.rmdir()
                        except Exception:
                            pass
                except Exception as exc:
                    logging.warning("OneDrive cleanup: could not remove %s: %s", f, exc)
            if deleted:
                logging.info(
                    "OneDrive cleanup: removed %d file(s) older than %d days",
                    deleted,
                    ONEDRIVE_RETENTION_DAYS,
                )
        except Exception as exc:
            logging.warning("OneDrive cleanup: scan failed: %s", exc)
        await asyncio.sleep(86400)  # run daily


def _save_db() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    DB_FILE.write_text(json.dumps(captures, indent=2), encoding="utf-8")


def _safe(s: str) -> str:
    return "".join(c for c in s if c.isalnum() or c in "-_").strip() or "capture"


def _capture_filename(
    network: str, isci_code: Optional[str], client: str, start_dt: datetime
) -> str:
    """Market_ISCI_Date_Time.mp4 (Lee 12/3). A manual capture with no ISCI keeps the client name."""
    net_s = _safe(network.replace(" ", "_"))
    isci = (isci_code or "").strip()
    ident = _safe((isci or client).replace(" ", "_"))
    return f"{net_s}_{ident}_{_filename_ts(start_dt, network)}.mp4"


def _cap_path(cap: dict) -> Path:
    subfolder = cap.get("subfolder", "")
    return (
        (OUTPUT_DIR / subfolder / cap["filename"]) if subfolder else (OUTPUT_DIR / cap["filename"])
    )


# ── Schema ────────────────────────────────────────────────────────────────────


class CaptureRequest(BaseModel):
    client: str
    network: str
    duration_seconds: int
    start_time: Optional[str] = None  # ISO local datetime string; None = start immediately
    notes: str = ""
    isci_code: Optional[str] = None  # spot code; enables Etere polling to track schedule moves
    original_ora: Optional[int] = None  # TPALINSE ORA value (frames) at time of scheduling
    tpalinse_id: Optional[int] = None  # the airing's own TPALINSE row; the poll follows THIS row


class CaptureUpdate(BaseModel):
    start_time: Optional[str] = None
    duration_seconds: Optional[int] = None
    notes: Optional[str] = None


# ── OneDrive upload ───────────────────────────────────────────────────────────


def _onedrive_upload(cap: dict) -> None:
    import shutil

    agency = CLIENT_AGENCY.get(cap.get("client", ""), "")
    subfolder = cap.get("subfolder", "")
    parts = [p for p in (agency, subfolder) if p]
    dest_dir = ONEDRIVE_ROOT.joinpath(*parts) if parts else ONEDRIVE_ROOT
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(_cap_path(cap)), str(dest_dir / cap["filename"]))
        logging.info("OneDrive: copied %s → %s", cap["filename"], dest_dir)
    except Exception as exc:
        logging.warning("OneDrive: upload failed for %s: %s", cap.get("filename"), exc)


# ── FFmpeg runner ─────────────────────────────────────────────────────────────


async def _run(cap_id: str) -> None:
    cap = captures[cap_id]
    cap["status"] = "recording"
    _save_db()

    port = NETWORK_PORTS[cap["network"]]
    output = _cap_path(cap)
    dur = cap["duration_seconds"]

    # Match the exact pattern the user tested:
    # ffmpeg -i "srt://host:port?mode=caller" -c copy -t DURATION output.mp4
    cmd = [
        FFMPEG,
        "-i",
        f"srt://{SRT_HOST}:{port}?mode=caller",
        "-c",
        "copy",
        "-t",
        str(dur),
        "-y",
        str(output),
    ]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()

        if proc.returncode == 0 and output.exists():
            cap["status"] = "complete"
            cap["size_bytes"] = output.stat().st_size
            cap["ended_at"] = datetime.now().isoformat()
            _onedrive_upload(cap)
        else:
            cap["status"] = "error"
            cap["error"] = stderr.decode(errors="replace")[-600:]
    except Exception as exc:
        cap["status"] = "error"
        cap["error"] = str(exc)

    _save_db()


async def _schedule(cap_id: str, delay: float) -> None:
    if delay > 0:
        captures[cap_id]["status"] = "scheduled"
        _save_db()
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return  # cancelled by edit or delete
    await _run(cap_id)


# ── Etere polling ─────────────────────────────────────────────────────────────


def _etere_connect():
    import pymssql

    db_server = ETERE_DB_SERVER
    db_user = db_pass = None
    try:
        env_path = Path(__file__).parent / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if "=" not in line or line.startswith("#"):
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip()
                if key == "ETERE_DB_SERVER":
                    db_server = val
                elif key == "ETERE_DB_USER":
                    db_user = val
                elif key == "ETERE_DB_PASSWORD":
                    db_pass = val
    except Exception:
        pass
    return pymssql.connect(server=db_server, user=db_user, password=db_pass, database=ETERE_DB_NAME)


def _air_pt(air_date, air_ms, network: str) -> datetime:
    """Naive Pacific air time of a TPALINSE row (DATA + market-local ms of the broadcast day)."""
    day = air_date.date() if hasattr(air_date, "date") else air_date
    local = datetime.combine(day, datetime.min.time()) + timedelta(milliseconds=int(air_ms))
    return local + timedelta(hours=NETWORK_TO_PT_HOURS.get(network, 0))


def _pick_airing(rows: list, tpalinse_id: Optional[int], cap_air_pt: datetime, network: str):
    """The row that is THIS capture's airing, or None.

    `rows` are (ID_TPALINSE, ORA, DATA, air_ms) for the capture's ISCI and market.
    An ISCI airs many times a day, so "the first row of the day" is some other
    airing (12/7/2026: four captures for later airings were moved to ones that
    had already run, and recorded at once). The row is the capture's own
    TPALINSE id when it is still live; otherwise the airing nearest in time to
    the one the capture was booked for, and only when it is near enough to be
    the same airing.
    """
    if tpalinse_id is not None:
        for row in rows:
            if int(row[0]) == int(tpalinse_id):
                return row
    best = None
    best_gap = None
    for row in rows:
        gap = abs((_air_pt(row[2], row[3], network) - cap_air_pt).total_seconds())
        if best_gap is None or gap < best_gap:
            best, best_gap = row, gap
    if best is None or best_gap > MATCH_MAX_DISTANCE_SEC:
        return None
    return best


def _poll_due(cap: dict, now: datetime, force: bool = False) -> bool:
    """True when this capture's air time must be re-read from Etere on this tick."""
    if not cap.get("isci_code") or cap.get("original_ora") is None:
        return False
    if cap.get("status") not in ("pending", "scheduled"):
        return False
    to_start = (datetime.fromisoformat(cap["start_time"]) - now).total_seconds()
    if to_start <= POLL_STOP_BEFORE_SEC:
        return False
    if force or to_start <= POLL_NEAR_WINDOW_SEC or not cap.get("last_polled_at"):
        return True
    since = (now - datetime.fromisoformat(cap["last_polled_at"])).total_seconds()
    return since >= POLL_FAR_INTERVAL_SEC - POLL_INTERVAL_SEC / 2


async def _do_poll(force: bool = False) -> dict:
    """Run one poll cycle. Returns a summary dict. Called by the loop and the /poll endpoint."""
    now = datetime.now()
    candidates = [cap for cap in list(captures.values()) if _poll_due(cap, now, force)]
    _poll_state["last_attempted"] = now.isoformat()
    _poll_state["candidate_count"] = len(candidates)
    _poll_state["last_error"] = None

    if not candidates:
        _poll_state["last_succeeded"] = now.isoformat()
        return {"polled": 0, "rescheduled": 0, "candidates": 0}

    loop = asyncio.get_event_loop()
    try:
        conn = await loop.run_in_executor(None, _etere_connect)
    except Exception as exc:
        msg = str(exc)
        _poll_state["last_error"] = f"DB connect failed: {msg}"
        logging.warning("Etere poll: DB connect failed: %s", msg)
        return {"error": _poll_state["last_error"], "candidates": len(candidates)}

    polled = 0
    rescheduled = 0
    try:
        cur = conn.cursor()
        for cap in candidates:
            isci = cap["isci_code"]
            network = cap.get("network", "")
            start_dt = datetime.fromisoformat(cap["start_time"])
            cap_air_pt = start_dt + timedelta(seconds=PRE_ROLL_SEC)
            tp_id = cap.get("tpalinse_id")
            # DATA is the market's broadcast day; around midnight it is a day
            # either side of the Pacific date, so read three days and match.
            day = cap_air_pt.date()
            try:
                cod_user = NETWORK_COD_USER.get(network, 0)
                cur.execute(
                    "SELECT ID_TPALINSE, ORA, DATA, "
                    "dbo.tcFrames2Msec(dbo.getVideoStandard(COD_USER), ORA) AS air_ms "
                    "FROM TPALINSE WITH (NOLOCK) "
                    "WHERE COD_USER = %s AND LIVELLO = 0 AND ORA > 0 AND ("
                    "  ID_TPALINSE = %s"
                    "  OR (COD_PROGRA = %s AND DATA BETWEEN %s AND %s))",
                    (
                        cod_user,
                        int(tp_id) if tp_id is not None else -1,
                        isci,
                        day - timedelta(days=1),
                        day + timedelta(days=1),
                    ),
                )
                rows = cur.fetchall()
            except Exception as exc:
                logging.warning("Poll: TPALINSE query failed for %s: %s", isci, exc)
                continue

            cap["last_polled_at"] = datetime.now().isoformat()
            polled += 1

            row = _pick_airing(rows, tp_id, cap_air_pt, network)
            if row is None:
                logging.warning(
                    "Poll: no airing of %s near %s in TPALINSE (%s); spot may have been pulled",
                    isci,
                    cap_air_pt,
                    network,
                )
                continue

            new_ora = row[1]
            new_air_pt = _air_pt(row[2], row[3], network)
            shift_sec = (new_air_pt - cap_air_pt).total_seconds()
            cap["tpalinse_id"] = int(row[0])  # follow this row from now on

            if abs(shift_sec) < RESCHEDULE_MIN_SHIFT_SEC:
                continue

            cap_id = cap["id"]
            if new_air_pt <= datetime.now():
                # Etere says this airing has already run. A start in the past
                # means "record now", which records something else. Leave it.
                if cap.get("retime_refused_ora") != new_ora:
                    cap["retime_refused_ora"] = new_ora
                    logging.warning(
                        "Poll: %s (%s) now shows air time %s, already past; capture %s left at %s",
                        isci,
                        network,
                        new_air_pt,
                        cap_id,
                        start_dt,
                    )
                continue

            new_start = new_air_pt - timedelta(seconds=PRE_ROLL_SEC)
            cap.setdefault("reschedule_history", []).append(
                {
                    "detected_at": datetime.now().isoformat(),
                    "old_ora": cap.get("original_ora"),
                    "new_ora": new_ora,
                    "shift_sec": round(shift_sec, 1),
                    "old_start": start_dt.isoformat(),
                    "new_start": new_start.isoformat(),
                }
            )
            logging.info(
                "Poll: %s shifted %+.0fs; rescheduling %s to %s",
                isci,
                shift_sec,
                cap_id,
                new_start,
            )

            task = _tasks.pop(cap_id, None)
            if task:
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass

            cap["start_time"] = new_start.isoformat()
            cap["original_ora"] = new_ora
            cap["filename"] = _capture_filename(
                cap["network"], cap.get("isci_code"), cap["client"], new_start
            )
            delay = max(0.0, (new_start - datetime.now()).total_seconds())
            cap["status"] = "pending"
            _save_db()
            _tasks[cap_id] = asyncio.create_task(_schedule(cap_id, delay))
            rescheduled += 1
    finally:
        conn.close()

    _poll_state["last_succeeded"] = datetime.now().isoformat()
    _save_db()
    return {"polled": polled, "rescheduled": rescheduled, "candidates": len(candidates)}


async def _poll_spots() -> None:
    """Every tick: re-read the air time of each queued capture that is due (see _poll_due)."""
    while True:
        await asyncio.sleep(POLL_INTERVAL_SEC)
        try:
            await _do_poll()
        except Exception as exc:  # the loop must outlive one bad cycle
            logging.warning("Poll cycle failed: %s", exc)


# ── Routes ────────────────────────────────────────────────────────────────────


@app.post("/captures", status_code=201)
async def create_capture(req: CaptureRequest):
    if req.network not in NETWORK_PORTS:
        raise HTTPException(400, f"Unknown network: {req.network}")
    if req.duration_seconds < 5 or req.duration_seconds > 7200:
        raise HTTPException(400, "Duration must be 5–7200 seconds")

    now = datetime.now()
    cap_id = uuid.uuid4().hex[:8]
    subfolder = _safe(req.notes) if req.notes.strip() else ""
    cap_dir = OUTPUT_DIR / subfolder if subfolder else OUTPUT_DIR
    cap_dir.mkdir(parents=True, exist_ok=True)

    if req.start_time:
        start_dt = datetime.fromisoformat(req.start_time)
        if start_dt.tzinfo is not None:
            start_dt = start_dt.astimezone().replace(tzinfo=None)
        delay = max(0.0, (start_dt - now).total_seconds())
    else:
        start_dt = now
        delay = 0.0

    filename = _capture_filename(req.network, req.isci_code, req.client, start_dt)

    captures[cap_id] = {
        "id": cap_id,
        "client": req.client,
        "network": req.network,
        "duration_seconds": req.duration_seconds,
        "start_time": start_dt.isoformat(),
        "subfolder": subfolder,
        "filename": filename,
        "notes": req.notes,
        "isci_code": req.isci_code or None,
        "original_ora": req.original_ora,
        "tpalinse_id": req.tpalinse_id,
        "status": "pending",
        "created_at": now.isoformat(),
        "ended_at": None,
        "size_bytes": None,
        "error": None,
        "last_polled_at": None,
        "reschedule_history": [],
    }
    _save_db()

    _tasks[cap_id] = asyncio.create_task(_schedule(cap_id, delay))
    return captures[cap_id]


@app.get("/captures")
async def list_captures():
    return sorted(captures.values(), key=lambda c: c["created_at"], reverse=True)


@app.get("/captures/{cap_id}")
async def get_capture(cap_id: str):
    if cap_id not in captures:
        raise HTTPException(404, "Not found")
    return captures[cap_id]


@app.get("/captures/{cap_id}/download")
async def download_capture(cap_id: str):
    if cap_id not in captures:
        raise HTTPException(404, "Not found")
    cap = captures[cap_id]
    if cap["status"] != "complete":
        raise HTTPException(400, "Capture not complete yet")
    path = _cap_path(cap)
    if not path.exists():
        raise HTTPException(404, "File missing from disk")
    return FileResponse(str(path), media_type="video/mp4", filename=cap["filename"])


@app.patch("/captures/{cap_id}")
async def update_capture(cap_id: str, req: CaptureUpdate):
    if cap_id not in captures:
        raise HTTPException(404, "Not found")
    cap = captures[cap_id]
    if cap["status"] not in ("scheduled", "pending"):
        raise HTTPException(400, "Can only edit scheduled or pending captures")

    task = _tasks.pop(cap_id, None)
    if task:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass

    now = datetime.now()
    if req.start_time is not None:
        start_dt = datetime.fromisoformat(req.start_time)
        if start_dt.tzinfo is not None:
            start_dt = start_dt.astimezone().replace(tzinfo=None)
        cap["start_time"] = start_dt.isoformat()
        # A hand-set time is the operator's; the Etere poll no longer moves this capture.
        cap["original_ora"] = None
        cap["filename"] = _capture_filename(
            cap["network"], cap.get("isci_code"), cap["client"], start_dt
        )
    else:
        start_dt = datetime.fromisoformat(cap["start_time"])

    if req.duration_seconds is not None:
        if not (5 <= req.duration_seconds <= 7200):
            raise HTTPException(400, "Duration must be 5–7200 seconds")
        cap["duration_seconds"] = req.duration_seconds
    if req.notes is not None:
        cap["notes"] = req.notes

    delay = max(0.0, (start_dt - now).total_seconds())
    cap["status"] = "pending"
    _save_db()
    _tasks[cap_id] = asyncio.create_task(_schedule(cap_id, delay))
    return cap


@app.delete("/captures/{cap_id}")
async def delete_capture(cap_id: str):
    if cap_id not in captures:
        raise HTTPException(404, "Not found")
    task = _tasks.pop(cap_id, None)
    if task:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    cap = captures.pop(cap_id)
    path = _cap_path(cap)
    if path.exists():
        try:
            path.unlink()
        except Exception:
            pass
    _save_db()
    return {"deleted": cap_id}


class SettingsUpdate(BaseModel):
    onedrive_retention_days: Optional[int] = None


@app.get("/settings")
async def get_settings():
    return {"onedrive_retention_days": ONEDRIVE_RETENTION_DAYS}


@app.patch("/settings")
async def update_settings(req: SettingsUpdate):
    global ONEDRIVE_RETENTION_DAYS
    if req.onedrive_retention_days is not None:
        if not (1 <= req.onedrive_retention_days <= 3650):
            raise HTTPException(400, "Retention must be 1–3650 days")
        ONEDRIVE_RETENTION_DAYS = req.onedrive_retention_days
        _save_settings()
    return {"onedrive_retention_days": ONEDRIVE_RETENTION_DAYS}


@app.post("/deploy")
async def deploy():
    import shutil as _sh
    import subprocess as _sp

    repo_dir = Path(r"C:\windev\ctv-orderentry")
    src = repo_dir / "datamover_agent" / "agent.py"
    dst = Path(r"C:\datamover_agent\agent.py")
    nssm = Path(r"C:\datamover_agent\nssm.exe")
    svc_name = "AirchecksAgentSvc"

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        lambda: _sp.run(["git", "pull"], cwd=str(repo_dir), capture_output=True, text=True),
    )
    if result.returncode != 0:
        raise HTTPException(500, f"git pull failed: {result.stderr.strip()}")
    try:
        _sh.copy2(str(src), str(dst))
    except Exception as exc:
        raise HTTPException(500, f"File copy failed: {exc}")

    # Restart via detached process — agent dies after this fires
    _sp.Popen(
        ["cmd", "/c", f"timeout /t 3 /nobreak && {nssm} restart {svc_name}"],
        creationflags=_sp.DETACHED_PROCESS | _sp.CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )
    return {"status": "deploying", "git_output": result.stdout.strip()}


@app.post("/poll")
async def manual_poll():
    """Trigger an immediate Etere poll cycle and return the result."""
    return await _do_poll(force=True)


@app.get("/health")
async def health():
    return {"ok": True, "captures": len(captures), "poll": _poll_state}


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    _load_db()
    uvicorn.run(app, host="0.0.0.0", port=PORT)
