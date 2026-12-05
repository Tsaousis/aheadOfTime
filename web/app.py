"""Broker console: `uv run uvicorn web.app:app --port 8000`. Live multi-agent desk view at /desk."""
import json
import queue
import threading
import time
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.concurrency import run_in_threadpool

from advisor.agent import advise
from advisor.pricing import quote
from ingest.common import clickhouse

app = FastAPI(title="aheadOfTime broker console")
INDEX = Path(__file__).with_name("index.html")


@app.get("/")
def index():
    return FileResponse(INDEX)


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


# ---- Live multi-agent desk view (web/desk.html) ----
DESK = Path(__file__).with_name("desk.html")
LAST_RUN = Path(__file__).with_name("desk_last_run.json")  # replay fallback if the venue network drops


@app.get("/desk")
def desk_page():
    return FileResponse(DESK)


def _sse(event):
    return f"data: {json.dumps(event, default=str)}\n\n"


@app.get("/api/desk/stream")
def desk_stream(request: str, replay: bool = False):
    if replay:
        if not LAST_RUN.exists():
            raise HTTPException(404, "no recorded run yet: do one live run first")
        events = json.loads(LAST_RUN.read_text())

        def replay_gen():
            prev = events[0]["t"] if events else 0
            for e in events:
                time.sleep(min(max(e["t"] - prev, 0.15), 1.2))
                prev = e["t"]
                yield _sse({**e, "replay": True})
        return StreamingResponse(replay_gen(), media_type="text/event-stream")

    from advisor.multiagent import run
    q, done = queue.Queue(), object()

    def worker():
        try:
            run(request, hitl=False, on_event=q.put)
        except Exception as e:  # surface the failure in the view instead of hanging
            q.put({"kind": "error", "t": time.time(), "message": f"{type(e).__name__}: {e}"})
        q.put(done)

    threading.Thread(target=worker, daemon=True).start()

    def live_gen():
        recorded = []
        while (e := q.get()) is not done:
            recorded.append(e)
            yield _sse(e)
        if recorded and recorded[-1]["kind"] == "finished":
            LAST_RUN.write_text(json.dumps(recorded, default=str))
    return StreamingResponse(live_gen(), media_type="text/event-stream")


@app.post("/api/desk/approve")
def desk_approve(trace_id: str, approver: str = "desk-demo", approved: bool = True):
    from advisor.multiagent import approve
    approve(trace_id, approver, approved)
    return {"ok": True, "trace_id": trace_id, "approved": approved}
