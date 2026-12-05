"""Broker co-pilot: Mistral Large 4 turns the deterministic quote + SLA terms into a premium recommendation,
coverage justification and negotiation guidance. Every run is one Langfuse trace."""
import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from langfuse import get_client, propagate_attributes  # noqa: E402
from mistralai.client import Mistral  # noqa: E402

from advisor.pricing import compute, forecast, outage_stats  # noqa: E402
from ingest.common import clickhouse, ensure_schema  # noqa: E402

MODEL = os.environ.get("MISTRAL_LARGE_MODEL", "mistral-large-4")
TEMPERATURE = 0.2
SLA = json.loads((Path(__file__).resolve().parent.parent / "data" / "sla.json").read_text())

SYSTEM = """You are the pricing and negotiation co-pilot for a GPU compute broker.
The broker sells AI startups a complementary insurance add-on that covers GPU outage hours the operator's SLA
does not reimburse: the first `sla_threshold_h` hours of each outage (the operator's deductible).
The broker earns `broker_commission_pct` on each sale.
You receive a deterministic actuarial quote (price quantiles, provider outage history, loadings) and, as a
reference only, the AWS EC2 SLA. The operator's own threshold is `sla_threshold_h`; do not substitute AWS numbers
for it. Do not invent numbers: reason only from the inputs and cite them.
Return JSON with keys:
  recommended_monthly_premium_usd (number, may differ from gross_premium by at most 20% with a reason),
  premium_pct_of_compute_bill (number, percent),
  coverage (object: covered_event, deductible_hours, max_hours_per_month, payout_per_gpu_hour_usd),
  justification (array of short strings, each citing an input number),
  negotiation_guidance (array of short strings for the broker talking to the startup and the operator),
  risks_and_caveats (array of short strings)."""


def split_content(content):
    if isinstance(content, str):
        return content, None
    text, thinking = [], []
    for c in content:
        if getattr(c, "type", None) == "thinking":
            thinking.extend(getattr(t, "text", "") for t in (c.thinking or []))
        else:
            text.append(getattr(c, "text", "") or "")
    return "".join(text), ("".join(thinking) or None)


def advise(gpu_model, gpu_count, provider, sla_threshold_h, commission):
    langfuse = get_client()
    request = {"gpu_model": gpu_model, "gpu_count": gpu_count, "provider": provider,
               "sla_threshold_h": sla_threshold_h, "broker_commission_pct": commission}
    with propagate_attributes(trace_name="broker-quote", tags=["broker-quote", gpu_model, provider],
                              metadata={"gpu_model": gpu_model, "provider": provider}):
        with langfuse.start_as_current_observation(name="advise-broker", as_type="agent", input=request) as root:
            client = clickhouse()
            ensure_schema(client)
            with langfuse.start_as_current_observation(
                name="retrieve-price-forecast", as_type="retriever",
                input={"gpu_model": gpu_model, "horizon_days": 30},
                metadata={"table": "timestral_forecasts, fallback timestral_features"},
            ) as obs:
                fc = forecast(client, gpu_model)
                obs.update(output=dict(zip(["source", "q10", "q50", "q90"], fc)))
            with langfuse.start_as_current_observation(
                name="retrieve-outage-history", as_type="retriever",
                input={"provider": provider, "sla_threshold_h": sla_threshold_h},
                metadata={"table": "provider_incidents"},
            ) as obs:
                out = outage_stats(client, provider, sla_threshold_h)
                obs.update(output=dict(zip(["incidents_per_month", "share_below_threshold", "uncovered_hours_per_month"], out)))
            with langfuse.start_as_current_observation(name="compute-premium", as_type="tool", input=request) as obs:
                q = asdict(compute(gpu_model, gpu_count, provider, sla_threshold_h, fc, out, commission))
                obs.update(output=q)

            messages = [{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": json.dumps({"quote": q, "aws_sla_reference": SLA["aws_ec2"]}, indent=2)}]
            with langfuse.start_as_current_observation(
                name="generate-broker-advice", as_type="generation", model=MODEL, input=messages,
                model_parameters={"temperature": TEMPERATURE, "response_format": "json_object"},
            ) as gen:
                res = Mistral(api_key=os.environ["MISTRAL_API_KEY"]).chat.complete(
                    model=MODEL, temperature=TEMPERATURE, response_format={"type": "json_object"}, messages=messages)
                text, thinking = split_content(res.choices[0].message.content)
                advice = json.loads(text)
                gen.update(output={"role": "assistant", "content": text}, metadata={"thinking": thinking},
                           usage_details={"input": res.usage.prompt_tokens, "output": res.usage.completion_tokens})

            root.update(output={
                "recommended_monthly_premium_usd": advice.get("recommended_monthly_premium_usd"),
                "premium_pct_of_compute_bill": advice.get("premium_pct_of_compute_bill"),
                "coverage": advice.get("coverage"),
                "negotiation_guidance": advice.get("negotiation_guidance"),
            })
            trace_url = langfuse.get_trace_url()
    langfuse.flush()
    return {"quote": q, "advice": advice}, trace_url


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--gpu", default="H100")
    p.add_argument("--gpus", type=int, default=64)
    p.add_argument("--provider", default="nebius")
    p.add_argument("--sla-threshold", type=float, default=7.0)
    p.add_argument("--commission", type=float, default=0.05)
    a = p.parse_args()
    result, url = advise(a.gpu, a.gpus, a.provider, a.sla_threshold, a.commission)
    print(json.dumps(result, indent=2))
    print("langfuse trace:", url)


if __name__ == "__main__":
    main()
