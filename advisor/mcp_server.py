"""MCP server for the broker desk, so a broker can chat with it from LibreChat / Claude / Cursor.

Run: `uv run python -m advisor.mcp_server` (stdio, Mistral Vibe CLI / Claude / Cursor), or
`uv run python -m advisor.mcp_server --http` (Streamable HTTP on http://127.0.0.1:8765/mcp, for Le Chat / Vibe Work
custom connectors behind an HTTPS tunnel; set MCP_TOKEN to require `Authorization: Bearer <MCP_TOKEN>`).
Each answer includes the Langfuse trace link.
"""
import argparse
import hmac
import io
import json
import os
import threading
import uuid

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from mcp.server.fastmcp import FastMCP, Image  # noqa: E402

from advisor import multiagent  # noqa: E402

mcp = FastMCP("Windsurance")
RUNS = {}


def _summary(r):
    fc, q = r["forecast"], r["quotes"]
    return {
        "run_id": r["trace_id"],
        "status": r["draft"]["status"],
        "recommendation": r["draft"],
        "forecast_usd_gpu_h": {"today": fc.get("today"), **{k: v for k, v in fc.items() if k.startswith("q")}},
        "forecast_path": {"q10": fc.get("path_q10"), "q50": fc.get("path_q50"), "q90": fc.get("path_q90")},
        "critic": {k: r["critic"].get(k) for k in ("trusted", "band_width_pct", "reason")},
        "quotes_by_outage_hours": {x["outage_hours"]: round(x["premium_usd"], 2) for x in q},
        "langfuse_trace": r["trace_url"],
        "next_step": "The broker must call approve_quote or reject_quote, or counter_offer with a note.",
    }



def _chart(r):
    """Forecast fan chart (history, Timestral q10-q90 band, q50) as a PNG the chat client renders inline."""
    fc = r["forecast"]
    hist = fc.get("history") or []
    n = len(fc["path_q50"])
    h = len(hist)
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=130)
    fig.patch.set_facecolor("#0b0d12")
    ax.set_facecolor("#0b0d12")
    ax.plot(range(h), [v for _, v in hist], color="#8b93a5", lw=1.4, label="spot $/GPU-h")
    x = range(h, h + n)
    ax.fill_between(x, fc["path_q10"], fc["path_q90"], color="#ff7000", alpha=0.18, lw=0, label="Timestral q10-q90")
    ax.plot(x, fc["path_q50"], color="#ff7000", lw=2, label="Timestral q50")
    ax.set_title(f"Windsurance forecast - {r['plan']['series_id']}", color="#e7eaf0", loc="left", fontsize=11)
    ax.tick_params(colors="#8b93a5", labelsize=8)
    for sp in ax.spines.values():
        sp.set_color("#232a36")
    ax.legend(facecolor="#141821", edgecolor="#232a36", labelcolor="#e7eaf0", fontsize=8, loc="upper left")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return Image(data=buf.getvalue(), format="png")

JOBS = {}
WAIT_S = 40


def _start(fn, *args):
    for jid, job in JOBS.items():  # calling again with the same input waits on the running job
        if job["args"] == args and not job["done"].is_set():
            return _wait(jid)
    jid = uuid.uuid4().hex[:8]
    job = JOBS[jid] = {"steps": [], "done": threading.Event(), "args": args}

    def work():
        try:
            job["result"] = fn(*args, on_step=lambda agent, out: job["steps"].append(agent))
        except Exception as e:  # surfaced to the chat client
            job["error"] = repr(e)
        job["done"].set()

    threading.Thread(target=work, daemon=True).start()
    return _wait(jid)


def _wait(jid):
    job = JOBS[jid]
    if not job["done"].wait(WAIT_S):
        return {"status": "running", "job_id": jid, "agents_done": job["steps"],
                "next_step": f"Still running. Call get_quote with job_id {jid} (or repeat the same call) to wait."}
    if "error" in job:
        return {"status": "error", "error": job["error"]}
    r = job["result"]
    RUNS[r["trace_id"]] = r
    return [json.dumps(_summary(r), default=str), _chart(r)]


@mcp.tool()
def quote_cover(request: str):
    """Run the multi-agent desk (orchestrator, data, Timestral forecast, critic, pricing, drafter) on a broker
    request in plain English, e.g. '512 H100s in us-east-1 for 30 days, SLA refunds outages over 7h, half on spot'.
    A run takes 1-2 minutes: if it returns status 'running', call get_quote with the job_id.
    Returns a recommendation only; nothing is sent until the broker approves."""
    return _start(multiagent.run, request)


@mcp.tool()
def get_quote(job_id: str):
    """Wait for a running Windsurance quote and return it (with the forecast chart) when the agents finish."""
    return _wait(job_id)


@mcp.tool()
def counter_offer(run_id: str, note: str):
    """Send the broker's note or counter-offer back to the drafter agent and get a revised recommendation.
    If it returns status 'running', call get_quote with the job_id."""
    return _start(lambda note, on_step: multiagent.counter(RUNS[run_id], note), note)


@mcp.tool()
def approve_quote(run_id: str, broker: str) -> str:
    """Broker approves the recommendation (human-in-the-loop gate). Logged to ClickHouse and Langfuse."""
    multiagent.approve(run_id, broker, True)
    return f"approved by {broker}; trace {RUNS.get(run_id, {}).get('trace_url', run_id)}"


@mcp.tool()
def reject_quote(run_id: str, broker: str) -> str:
    """Broker rejects the recommendation. Logged to ClickHouse and Langfuse."""
    multiagent.approve(run_id, broker, False)
    return f"rejected by {broker}"


def _warm():
    """Load Timestral once at startup so the first quote is not slowed by the model load."""
    try:
        multiagent.timestral_model()
    except Exception:
        pass


def _bearer(app, token):
    """Reject /mcp requests without `Authorization: Bearer <token>`; other paths (e.g. OAuth discovery) get a 404."""
    want = f"Bearer {token}".encode()

    async def guarded(scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith(mcp.settings.streamable_http_path):
            got = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(got, want):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": b'{"error":"invalid or missing bearer token"}'})
                return
        await app(scope, receive, send)

    return guarded


def _serve_http(host, port):
    import uvicorn
    from mcp.server.transport_security import TransportSecuritySettings

    # Behind a tunnel the Host header is the public hostname, so the localhost-only Host check is turned off.
    mcp.settings.transport_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    token, public = os.environ.get("MCP_TOKEN"), os.environ.get("MCP_PUBLIC_URL")
    if public:  # OAuth sign-in for Claude Desktop / claude.ai / Le Chat; Bearer MCP_TOKEN still accepted
        from advisor import mcp_oauth
        mcp_oauth.install(mcp, public)
        mode = f"OAuth at {public} ({'GitHub' if os.environ.get('GITHUB_CLIENT_ID') else 'access code = MCP_TOKEN'})"
        app = mcp.streamable_http_app()
    else:
        app = mcp.streamable_http_app()
        if token:
            app = _bearer(app, token)
        mode = "bearer token required" if token else "NO AUTH: set MCP_TOKEN before exposing it"
    print(f"Windsurance MCP on http://{host}:{port}{mcp.settings.streamable_http_path} ({mode})", flush=True)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--http", action="store_true", default=os.environ.get("MCP_TRANSPORT") == "http",
                    help="serve Streamable HTTP instead of stdio")
    ap.add_argument("--host", default=os.environ.get("MCP_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("MCP_PORT", 8765)))
    a = ap.parse_args()
    threading.Thread(target=_warm, daemon=True).start()
    if a.http:
        _serve_http(a.host, a.port)
    else:
        mcp.run()
