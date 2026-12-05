"""Multi-agent broker desk on the `gpu` ClickHouse dataset.

Orchestrator (Mistral Large 4) plans -> Data agent (SQL) -> Forecast agent (Timestral) -> Critic (backtest
scores) -> Pricing tool (gpu.v_premium_quote) -> Drafter (Mistral Large 4) -> human approval gate.
One Langfuse trace per run; every agent output lands in gpu.agent_outputs with the trace id."""
import argparse
import contextvars
import datetime as dt
import re
import json
import os
import time
from functools import cache

from dotenv import load_dotenv

load_dotenv()

import certifi  # noqa: E402
import clickhouse_connect  # noqa: E402
import numpy as np  # noqa: E402
from langfuse import get_client, propagate_attributes  # noqa: E402
from mistralai.client import Mistral  # noqa: E402

MODEL = os.environ.get("MISTRAL_LARGE_MODEL", "mistral-large-4")
TIMESTRAL = os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-209M")
RUN_ID = "be_desk"
QS = (0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99)
langfuse = get_client()
_on_event = contextvars.ContextVar("on_event", default=None)


def emit(kind, **data):
    """Send a progress event to the live desk view (web/desk.html) when a run is streamed."""
    cb = _on_event.get()
    if cb:
        cb({"kind": kind, "t": time.time(), **data})


def gpu_db():
    return clickhouse_connect.get_client(
        host=os.environ.get("GPU_CH_HOST", "k5382nf8dk.eu-west-2.aws.clickhouse.cloud"), port=443,
        username=os.environ.get("GPU_CH_USER", "default"), password=os.environ["GPU_CH_PASSWORD"],
        secure=True, ca_cert=certifi.where(), database="gpu")


def rows(ch, sql, params=None):
    with langfuse.start_as_current_observation(name="sql", as_type="tool", input={"sql": sql, "params": params}) as o:
        r = ch.query(sql, parameters=params or {})
        out = [dict(zip(r.column_names, [v.isoformat() if hasattr(v, "isoformat") else v for v in row]))
               for row in r.result_rows]
        o.update(output=out[:50], metadata={"rows": len(out)})
        emit("sql", sql=" ".join(sql.split()), tables=sorted(set(re.findall(r"(?:FROM|JOIN)\s+(\w+)", sql))),
             rows=len(out))
        return out


def llm(name, system, user):
    messages = [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, default=str)}]
    with langfuse.start_as_current_observation(name=name, as_type="generation", model=MODEL, input=messages,
                                               model_parameters={"temperature": 0.2}) as g:
        for attempt in range(4):
            try:
                res = Mistral(api_key=os.environ["MISTRAL_API_KEY"]).chat.complete(
                    model=MODEL, temperature=0.2, response_format={"type": "json_object"}, messages=messages)
                break
            except Exception as e:
                if attempt == 3 or "520" not in str(e) and "429" not in str(e) and "503" not in str(e):
                    raise
                time.sleep(20 * (attempt + 1))
        c = res.choices[0].message.content
        text = c if isinstance(c, str) else "".join(getattr(x, "text", "") or "" for x in c
                                                    if getattr(x, "type", "text") == "text")
        g.update(output={"role": "assistant", "content": text},
                 usage_details={"input": res.usage.prompt_tokens, "output": res.usage.completion_tokens})
        return json.loads(text)


def save(ch, agent, series_id, output):
    ch.insert("agent_outputs", [[RUN_ID, agent, dt.datetime.now(dt.UTC).replace(tzinfo=None).replace(microsecond=0), series_id,
                                 json.dumps(output, default=str), langfuse.get_current_trace_id()]],
              column_names=["run_id", "agent", "made_at", "series_id", "output_json", "langfuse_trace_id"])
    emit("done", agent=agent, output=json.loads(json.dumps(output, default=str)))


def orchestrator_plan(ch, request):
    series = [r["series_id"] for r in rows(ch, "SELECT DISTINCT series_id FROM series_daily WHERE day > "
                                               "(SELECT max(day) FROM series_daily) - 7 ORDER BY 1")]
    with langfuse.start_as_current_observation(name="plan-run", as_type="agent", input=request) as a:
        plan = llm("orchestrator-plan",
                   "You are the orchestrator of a GPU compute-insurance desk. Pick the series_id matching the "
                   "broker request (format aws_<region>_<GPU>) from the list, and the quote parameters. Return JSON: "
                   "series_id, n_gpus, horizon_days (<=30), sla_threshold_hours, spot_share (0-1), "
                   "steps (array of {agent, why}) using agents data, forecast, critic, pricing, drafter.",
                   {"request": request, "available_series": series})
        a.update(output=plan)
        save(ch, "orchestrator", plan["series_id"], plan)
        return plan


def data_agent(ch, sid):
    with langfuse.start_as_current_observation(name="pull-market-state", as_type="agent", input={"series_id": sid}) as a:
        out = {
            "last_30d": rows(ch, "SELECT min(price_median) lo, median(price_median) med, max(price_median) hi, "
                                 "argMax(price_median, day) today, sum(hours_at_cap) hours_at_cap, "
                                 "sum(hours_tension) hours_tension, avg(spot_to_ondemand) spot_to_od, "
                                 "avg(dispersion_ratio) dispersion FROM series_daily WHERE series_id = {s:String} "
                                 "AND day > (SELECT max(day) FROM series_daily) - 30", {"s": sid})[0],
            "history_days": rows(ch, "SELECT count() n, min(day) first, max(day) last FROM series_daily "
                                     "WHERE series_id = {s:String}", {"s": sid})[0],
        }
        a.update(output=out)
        save(ch, "data", sid, out)
        return out


@cache
def timestral_model():
    from timestral import TimestralForecaster
    return TimestralForecaster.from_pretrained(TIMESTRAL)


def forecast_agent(ch, sid, horizon):
    import pandas as pd
    with langfuse.start_as_current_observation(name="forecast-price", as_type="agent",
                                               input={"series_id": sid, "horizon": horizon, "model": TIMESTRAL}) as a:
        df = ch.query_df("SELECT day, price_median FROM series_daily WHERE series_id = {s:String} ORDER BY day",
                         parameters={"s": sid})
        s = df.set_index(pd.to_datetime(df["day"]))["price_median"].astype(float).asfreq("D")
        with langfuse.start_as_current_observation(name="timestral-forecast", as_type="tool",
                                                   input={"context_days": len(s), "horizon": horizon}) as t:
            fc = timestral_model().forecast(s.to_numpy(np.float32)[None, None, :],
                                                                         prediction_length=horizon)
            q = {lv: np.asarray(fc.quantile(lv)).reshape(-1) for lv in QS}
            t.update(output={f"q{int(lv*100):02d}_h{horizon}": float(q[lv][-1]) for lv in QS})
        made, cut = dt.datetime.now(dt.UTC).replace(tzinfo=None).replace(microsecond=0), s.index[-1].date()
        ch.insert("forecasts", [[RUN_ID, sid, "timestral", TIMESTRAL.split("-")[-1], made, cut,
                                 cut + dt.timedelta(days=h), h] + [float(q[lv][h - 1]) for lv in QS] + [0]
                                for h in range(1, horizon + 1)],
                  column_names=["run_id", "series_id", "model", "model_size", "made_at", "cutoff", "target_day",
                                "horizon", "q01", "q05", "q10", "q25", "q50", "q75", "q90", "q95", "q99", "is_backtest"])
        emit("write", table="forecasts", rows=horizon)
        out = {"cutoff": str(cut), "today": float(s.dropna().iloc[-1]),
               **{f"q{int(lv*100):02d}": round(float(q[lv][-1]), 4) for lv in (0.1, 0.5, 0.9)},
               "path_q50": [round(float(x), 3) for x in q[0.5]]}
        a.update(output=out)
        save(ch, "forecast", sid, out)
        return out


def critic(ch, sid, fc):
    with langfuse.start_as_current_observation(name="check-forecast", as_type="evaluator", input={"series_id": sid}) as a:
        by_series = rows(ch, "SELECT run_id, model, split, n, mape, coverage_q10_q90 FROM backtest_scores_by_series "
                             "WHERE series_id = {s:String} AND (run_id = 'exp_209m' OR model = 'naive_empirical')",
                         {"s": sid})
        overall = rows(ch, "SELECT * FROM backtest_scores WHERE run_id = 'exp_209m' AND split = 'holdout'")
        width = (fc["q90"] - fc["q10"]) / fc["q50"]
        cover = [float(r["coverage_q10_q90"]) for r in by_series if r["run_id"] == "exp_209m"]
        trusted = bool(cover) and min(cover) >= 0.6
        out = {"trusted": trusted, "band_wide": width > 0.6, "band_width_pct": round(100 * width, 1),
               "min_backtest_coverage_q10_q90": round(min(cover), 3) if cover else None,
               "backtest_by_series": by_series, "backtest_overall_holdout": overall,
               "reason": ("Timestral-209M q10-q90 covered >= 60% of held-out outcomes for this series" if trusted else
                          "no 209M backtest for this series or q10-q90 coverage below 60%")
                         + ("; 30-day band is wide, price toward q90" if width > 0.6 else "")}
        a.update(output=out)
        langfuse.score_current_trace(name="critic_trusted", value=1.0 if trusted else 0.0, data_type="NUMERIC",
                                     comment=out["reason"])
        langfuse.score_current_trace(name="forecast_band_width_pct", value=out["band_width_pct"], data_type="NUMERIC")
        save(ch, "critic", sid, out)
        return out


def pricing(ch, plan):
    with langfuse.start_as_current_observation(name="price-cover", as_type="tool", input=plan) as t:
        out = [rows(ch, "SELECT * FROM v_premium_quote(series_id = {s:String}, n_gpus = {n:UInt32}, horizon_days = "
                        "{h:UInt32}, sla_threshold_hours = {t:Float64}, outage_hours = {o:Float64}, "
                        "spot_share = {p:Float64})",
                    {"s": plan["series_id"], "n": int(plan["n_gpus"]), "h": int(plan["horizon_days"]),
                     "t": float(plan["sla_threshold_hours"]), "o": o, "p": float(plan["spot_share"])})[0]
               for o in (0.5, 2.0, 7.0)]
        t.update(output=out)
        save(ch, "pricing", plan["series_id"], out)
        return out


def drafter(ch, request, plan, market, fc, review, quotes, human_notes=None):
    with langfuse.start_as_current_observation(name="draft-quote", as_type="agent") as a:
        draft = llm("drafter",
                    "You draft the broker's quote for complementary GPU outage/shortage cover (hours below the "
                    "operator SLA threshold; broker earns 5%). Use only the numbers given. quotes_by_outage_hours has "
                    "one v_premium_quote row per outage-duration scenario (outage_hours 0.5, 2, 7): premium_usd is the "
                    "premium for that scenario, stressed_loss_p90_usd is the q90 stressed loss. Base case is the 2h "
                    "scenario. Write ONE decision sentence with the range next to it, like 'Quote $P (2h scenario) to "
                    "cover expected losses; the q90 stressed loss is $S; premium spans $A-$B across 0.5-7h outages'. "
                    "If critic.trusted is false or critic.band_wide is true, say so and recommend a premium above the "
                    "2h quote. Return JSON: decision, recommended_premium_usd, outage_hours_assumed, "
                    "premium_pct_of_spend, follow human_reviewer_notes where they do not contradict the numbers, range (object premium_0_5h, premium_2h, premium_7h, stressed_loss_p90_2h), "
                    "negotiation_guidance (array), risks (array), needs_human_approval (true).",
                    {"request": request, "plan": plan, "market": market, "forecast": fc, "critic": review,
                     "quotes_by_outage_hours": quotes, "human_reviewer_notes": human_notes or {}})
        draft["status"] = "pending_human_approval"
        a.update(output=draft)
        save(ch, "drafter", plan["series_id"], draft)
        return draft


class Stopped(Exception):
    pass


def checkpoint(ch, agent, series_id, output, hitl):
    """Human-in-the-loop gate between agents: y = hand off, n = stop the run, anything else = note + continue."""
    if not hitl:
        return ""
    with langfuse.start_as_current_observation(name=f"human-review-{agent}", as_type="span",
                                               input=output) as o:
        print(f"\n=== {agent} output ===\n{json.dumps(output, indent=2, default=str)[:3000]}")
        answer = input(f"[{agent}] approve hand-off? y / n / type a note: ").strip()
        approved = answer.lower() != "n"
        note = "" if answer.lower() in ("y", "n", "") else answer
        decision = {"step": agent, "approved": approved, "note": note}
        o.update(output=decision)
        langfuse.score_current_trace(name=f"human_approved_{agent}", value=float(approved), data_type="NUMERIC",
                                     comment=note or None)
        save(ch, f"human_review_{agent}", series_id, decision)
        if not approved:
            raise Stopped(f"stopped by human at {agent}")
        return note


def run(request, hitl=False, on_event=None):
    """on_event: optional callback receiving progress dicts (used by the live desk view, /desk)."""
    _on_event.set(on_event)
    ch = gpu_db()
    with propagate_attributes(trace_name="broker-desk", tags=["multi-agent", "broker-desk"]):
        with langfuse.start_as_current_observation(name="broker-desk", as_type="agent", input={"request": request}) as root:
            emit("request", request=request)
            notes = {}
            emit("start", agent="orchestrator")
            plan = orchestrator_plan(ch, request)
            sid = plan["series_id"]
            notes["orchestrator"] = checkpoint(ch, "orchestrator", sid, plan, hitl)
            emit("start", agent="data")
            market = data_agent(ch, sid)
            notes["data"] = checkpoint(ch, "data", sid, market, hitl)
            emit("start", agent="forecast")
            fc = forecast_agent(ch, sid, int(plan.get("horizon_days", 30)))
            notes["forecast"] = checkpoint(ch, "forecast", sid, {k: v for k, v in fc.items() if k != "path_q50"}, hitl)
            emit("start", agent="critic")
            review = critic(ch, sid, fc)
            notes["critic"] = checkpoint(ch, "critic", sid, {k: review[k] for k in ("trusted", "band_wide", "band_width_pct",
                                                                   "min_backtest_coverage_q10_q90", "reason")}, hitl)
            emit("start", agent="pricing")
            quotes = pricing(ch, plan)
            notes["pricing"] = checkpoint(ch, "pricing", sid, quotes, hitl)
            emit("start", agent="drafter")
            draft = drafter(ch, request, plan, market, fc, review, quotes, {k: v for k, v in notes.items() if v})
            checkpoint(ch, "drafter", sid, draft, hitl)
            if hitl:
                draft["status"] = "approved_by_human"
            root.update(output={"decision": draft.get("decision"), "status": draft["status"]})
            trace_id, url = langfuse.get_current_trace_id(), langfuse.get_trace_url()
    langfuse.flush()
    emit("finished", trace_id=trace_id, trace_url=url, status=draft["status"])
    return {"plan": plan, "market": market, "forecast": fc, "critic": review, "quotes": quotes, "draft": draft,
            "trace_id": trace_id, "trace_url": url}


def approve(trace_id, approver, approved=True):
    ch = gpu_db()
    ch.insert("agent_outputs", [[RUN_ID, "human_approval", dt.datetime.now(dt.UTC).replace(tzinfo=None).replace(microsecond=0), "",
                                 json.dumps({"approved": approved, "approver": approver}), trace_id]],
              column_names=["run_id", "agent", "made_at", "series_id", "output_json", "langfuse_trace_id"])
    langfuse.create_score(trace_id=trace_id, name="human_approved", value=1.0 if approved else 0.0, data_type="NUMERIC",
                          comment=approver)
    langfuse.flush()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("request", nargs="?", default="Startup needs 512 H100s in us-east-1 for 30 days, operator SLA "
                                                   "refunds only outages above 7h, half on spot. Price the cover.")
    p.add_argument("--no-hitl", action="store_true", help="skip the human checkpoint after each agent")
    args = p.parse_args()
    try:
        r = run(args.request, hitl=not args.no_hitl)
    except Stopped as e:
        langfuse.flush()
        raise SystemExit(str(e))
    print(json.dumps({k: r[k] for k in ("plan", "draft", "trace_url")}, indent=2, default=str))
