"""Broker console: `uv run uvicorn web.app:app --port 8000`."""
import json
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
DESK = Path(__file__).with_name("desk.html")
LAST_RUN = Path(__file__).with_name("last_run.json")
PROGRESS: list[str] = []  # shortcut: one desk run at a time, fine for the demo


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


@app.get("/desk")
def desk_page():
    return FileResponse(DESK)


@app.post("/api/desk")
async def desk_run(body: dict):
    from advisor import multiagent  # loads Timestral: import only when the desk is used
    PROGRESS.clear()
    if not getattr(multiagent.save, "tracked", False):
        orig = multiagent.save
        def save(ch, agent, *a):  # record each agent hand-off for /api/progress
            PROGRESS.append(agent)
            return orig(ch, agent, *a)
        save.tracked = True
        multiagent.save = save
    r = await run_in_threadpool(multiagent.run, body["request"], False)
    r["chart"] = await run_in_threadpool(_chart, r["plan"]["series_id"])
    # numpy arrays and dates in the agents' outputs are not JSON-native
    out = json.dumps(r, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    LAST_RUN.write_text(out)  # replayed by /api/desk/last, no 2-minute wait while iterating on the page
    return json.loads(out)


@app.get("/api/desk/last")
def desk_last():
    if not LAST_RUN.exists():
        raise HTTPException(404, "no run yet")
    return json.loads(LAST_RUN.read_text())


@app.post("/api/approve")
async def desk_approve(body: dict):
    from advisor.multiagent import approve
    await run_in_threadpool(approve, body["trace_id"], body.get("approver", "broker"), bool(body.get("approved", True)))
    return {"ok": True}


def _chart(sid):
    from advisor.multiagent import gpu_db, RUN_ID
    ch = gpu_db()
    hist = ch.query("SELECT toString(day), price_median FROM series_daily WHERE series_id = {s:String} "
                    "AND day > (SELECT max(day) FROM series_daily) - 90 ORDER BY day", parameters={"s": sid}).result_rows
    band = ch.query("SELECT toString(target_day), q10, q50, q90 FROM forecasts WHERE run_id = {r:String} "
                    "AND series_id = {s:String} AND made_at = (SELECT max(made_at) FROM forecasts WHERE "
                    "run_id = {r:String} AND series_id = {s:String}) ORDER BY target_day",
                    parameters={"r": RUN_ID, "s": sid}).result_rows
    return {"history": [[d, float(v)] for d, v in hist if v == v],  # v == v drops NaN gaps
            "band": [[d, float(a), float(b), float(c)] for d, a, b, c in band]}


@app.get("/api/progress")
def desk_progress():
    return PROGRESS


@app.get("/api/backtest")
def backtest():
    """Held-out backtest over every series: Timestral-209M against the naive baseline, per horizon."""
    from advisor.multiagent import gpu_db
    ch = gpu_db()
    r = ch.query("SELECT model, horizon_bucket, n, mape, coverage_q10_q90, pinball FROM backtest_scores "
                 "WHERE split = 'holdout' AND (run_id = 'exp_209m' OR model = 'naive_empirical') ORDER BY horizon_bucket")
    n = ch.query("SELECT uniqExact(series_id) FROM backtest_scores_by_series WHERE run_id = 'exp_209m'").result_rows[0][0]
    return {"series": n, "rows": [dict(zip(r.column_names, x)) for x in r.result_rows]}
