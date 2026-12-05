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
