"""MCP server for the broker desk, so a broker can chat with it from LibreChat / Claude / Cursor.

Run: `uv run python -m advisor.mcp_server` (stdio). Each answer includes the Langfuse trace link.
"""
from mcp.server.fastmcp import FastMCP

from advisor import multiagent

mcp = FastMCP("aheadOfTime broker desk")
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


@mcp.tool()
def quote_cover(request: str) -> dict:
    """Run the multi-agent desk (orchestrator, data, Timestral forecast, critic, pricing, drafter) on a broker
    request in plain English, e.g. '512 H100s in us-east-1 for 30 days, SLA refunds outages over 7h, half on spot'.
    Returns a recommendation only; nothing is sent until the broker approves."""
    r = multiagent.run(request)
    RUNS[r["trace_id"]] = r
    return _summary(r)


@mcp.tool()
def counter_offer(run_id: str, note: str) -> dict:
    """Send the broker's note or counter-offer back to the drafter agent and get a revised recommendation."""
    r = multiagent.counter(RUNS[run_id], note)
    RUNS[r["trace_id"]] = r
    return _summary(r)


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


if __name__ == "__main__":
    mcp.run()
