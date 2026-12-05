"""Broker co-pilot: Mistral Large 4 turns the deterministic quote + SLA terms into a premium recommendation,
coverage justification and negotiation guidance. Every run is traced in Langfuse."""
import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from langfuse import get_client
from mistralai.client import Mistral

from advisor.pricing import quote

MODEL = os.environ.get("MISTRAL_LARGE_MODEL", "mistral-large-4")
SLA = json.loads((Path(__file__).resolve().parent.parent / "data" / "sla.json").read_text())

SYSTEM = """You are the pricing and negotiation co-pilot for a GPU compute broker.
The broker sells AI startups a complementary insurance add-on that covers GPU outage hours the operator's SLA
does not reimburse (outages below the SLA threshold). The broker earns the stated commission on each sale.
You receive a deterministic actuarial quote (TimeStral price quantiles, provider outage history, loadings)
and the operator SLA terms. Do not invent numbers: reason only from the inputs.
Return JSON with keys:
  recommended_monthly_premium_usd (number, may differ from gross_premium by at most 20% with a reason),
  premium_pct_of_compute_bill (number),
  coverage (object: covered_event, deductible_hours, max_hours_per_month, payout_per_gpu_hour_usd),
  justification (array of short strings, each citing an input number),
  negotiation_guidance (array of short strings for the broker talking to the startup and the operator),
  risks_and_caveats (array of short strings)."""


def message_text(content):
    if isinstance(content, str):
        return content
    return "".join(getattr(c, "text", "") or "" for c in content if getattr(c, "type", "text") == "text")


def advise(gpu_model, gpu_count, provider, sla_threshold_h, commission):
    langfuse = get_client()
    with langfuse.start_as_current_observation(name="broker-quote", as_type="span") as span:
        q = asdict(quote(gpu_model, gpu_count, provider, sla_threshold_h, commission))
        user = json.dumps({"quote": q, "operator_sla_reference": SLA["aws_ec2"]}, indent=2)
        span.update(input=q)
        with langfuse.start_as_current_observation(
            name="mistral-large-4-advice", as_type="generation", model=MODEL, input=[
                {"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
        ) as gen:
            res = Mistral(api_key=os.environ["MISTRAL_API_KEY"]).chat.complete(
                model=MODEL, temperature=0.2, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            )
            out = json.loads(message_text(res.choices[0].message.content))
            gen.update(output=out, usage_details={
                "input": res.usage.prompt_tokens, "output": res.usage.completion_tokens})
        result = {"quote": q, "advice": out}
        span.update(output=result)
        trace_url = langfuse.get_trace_url()
    langfuse.flush()
    return result, trace_url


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
