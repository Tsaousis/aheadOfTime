"""Broker console: `uv run uvicorn web.app:app --port 8000`."""
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.concurrency import run_in_threadpool

from advisor.agent import advise
from advisor.pricing import quote
from ingest.common import clickhouse

app = FastAPI(title="aheadOfTime broker console")
INDEX = Path(__file__).with_name("index.html")


@app.get("/")
def index():
    return FileResponse(INDEX)


@app.get("/ui.css")
def ui_css():
    return FileResponse(INDEX.with_name("ui.css"), media_type="text/css")


@app.get("/fan.js")
def fan_js():
    return FileResponse(INDEX.with_name("fan.js"), media_type="text/javascript")


@app.get("/gpu.js")
def gpu_js():
    return FileResponse(INDEX.with_name("gpu.js"), media_type="text/javascript")


@app.get("/api/options")
def options():
    c = clickhouse()
    return {
        "providers": [r[0] for r in c.query("SELECT DISTINCT provider FROM provider_incidents ORDER BY 1").result_rows],
        "gpus": [r[0] for r in c.query(
            "SELECT DISTINCT replaceRegexpOne(series_id, '^silicondata_global_([^_]+)_.*', '\\\\1') g"
            " FROM timestral_forecasts ORDER BY 1").result_rows],
    }


@app.get("/api/series")
def series(gpu: str = "H100"):
    c = clickhouse()
    sid = f"silicondata_global_{gpu}_neocloud"
    hist = c.query("SELECT toString(ts), target FROM timestral_features WHERE series_id = %(s)s ORDER BY ts",
                   {"s": sid}).result_rows
    fc = c.query("SELECT horizon_days, q10, q50, q90, model FROM timestral_forecasts FINAL WHERE series_id = %(s)s"
                 " ORDER BY horizon_days", {"s": sid}).result_rows
    return {"series_id": sid, "history": hist,
            "forecast": [dict(zip(["horizon_days", "q10", "q50", "q90", "model"], r)) for r in fc]}


@app.get("/api/quote")
def get_quote(gpu: str = "H100", gpus: int = 64, provider: str = "nebius", sla_threshold_h: float = 7.0,
              commission: float = 0.05):
    try:
        return asdict(quote(gpu, gpus, provider, sla_threshold_h, commission))
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get("/api/advice")
async def get_advice(gpu: str = "H100", gpus: int = 64, provider: str = "nebius", sla_threshold_h: float = 7.0,
                     commission: float = 0.05):
    result, url = await run_in_threadpool(advise, gpu, gpus, provider, sla_threshold_h, commission)
    return {**result, "trace_url": url}


# --- Multi-agent broker desk: the broker is the human in the loop ---
import threading
import uuid

from pydantic import BaseModel

from advisor import multiagent

DESK = Path(__file__).with_name("desk.html")
JOBS = {}


@app.get("/desk")
def desk():
    return FileResponse(DESK)


class DeskRequest(BaseModel):
    request: str


class Feedback(BaseModel):
    action: str  # approve | reject | counter
    note: str = ""
    broker: str = "broker"


def _run_job(job):
    try:
        job["result"] = multiagent.run(job["request"],
                                       on_step=lambda a, o: job["steps"].append({"agent": a, "output": o}))
        job["status"] = "awaiting_broker"
    except Exception as e:  # surface agent failures to the page
        job["status"], job["error"] = "error", str(e)


@app.post("/api/desk")
def desk_run(body: DeskRequest):
    jid = uuid.uuid4().hex[:8]
    JOBS[jid] = {"request": body.request, "steps": [], "status": "running", "history": []}
    threading.Thread(target=_run_job, args=(JOBS[jid],), daemon=True).start()
    return {"job_id": jid}


@app.get("/api/desk/{jid}")
def desk_status(jid: str):
    if jid not in JOBS:
        raise HTTPException(404, "unknown job")
    return JOBS[jid]


@app.post("/api/desk/{jid}/feedback")
async def desk_feedback(jid: str, fb: Feedback):
    job = JOBS.get(jid)
    if not job or "result" not in job:
        raise HTTPException(409, "run not finished")
    r = job["result"]
    if fb.action == "counter":
        job["history"].append({"broker": fb.note, "previous": r["draft"].get("decision"), "trace_url": r["trace_url"]})
        job["result"] = await run_in_threadpool(multiagent.counter, r, fb.note)
    else:
        approved = fb.action == "approve"
        await run_in_threadpool(multiagent.approve, r["trace_id"], fb.broker, approved)
        job["result"]["draft"]["status"] = "approved_by_broker" if approved else "rejected_by_broker"
        job["status"] = job["result"]["draft"]["status"]
    return job

from web.chat import router as chat_router  # noqa: E402

app.include_router(chat_router)
