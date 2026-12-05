"""Langfuse experiment: run the multi-agent broker desk on a dataset of broker requests and score each run."""
import re

from langfuse import Evaluation

from advisor.multiagent import langfuse, run

DATASET = "broker-requests"
ITEMS = [
    ("Startup needs 512 H100s in us-east-1 for 30 days, operator SLA refunds only outages above 7h, half on spot.",
     "aws_us-east-1_H100"),
    ("Price cover for 64 H200s in eu-north-1 for 14 days, SLA threshold 4 hours, all on-demand.",
     "aws_eu-north-1_H200"),
    ("A fine-tuning startup rents 128 A100s in us-west-2 for 30 days, 80% spot, SLA credits only after 7h.",
     "aws_us-west-2_A100"),
    ("256 H100s in ap-northeast-1 (Tokyo) for 21 days, operator reimburses outages over 2h, 30% spot.",
     "aws_ap-northeast-1_H100"),
]


def ensure_dataset():
    try:
        return langfuse.get_dataset(DATASET)
    except Exception:
        langfuse.create_dataset(name=DATASET, description="Broker requests for GPU outage/shortage cover quotes")
        for i, (req, sid) in enumerate(ITEMS):
            langfuse.create_dataset_item(dataset_name=DATASET, id=f"{DATASET}-{i}", input={"request": req},
                                         expected_output={"series_id": sid})
        return langfuse.get_dataset(DATASET)


def task(*, item, **_):
    r = run(item.input["request"])
    return {"series_id": r["plan"]["series_id"], "trusted": r["critic"]["trusted"],
            "band_width_pct": r["critic"]["band_width_pct"],
            "premiums": [q["premium_usd"] for q in r["quotes"]], "draft": r["draft"]}


def series_match(*, output, expected_output, **_):
    return Evaluation(name="series_match", value=float(output["series_id"] == expected_output["series_id"]))


def critic_trusted(*, output, **_):
    return Evaluation(name="critic_trusted", value=float(output["trusted"]))


def premium_in_quote_range(*, output, **_):
    p, lo, hi = output["draft"].get("recommended_premium_usd"), min(output["premiums"]), max(output["premiums"])
    ok = isinstance(p, (int, float)) and lo * 0.9 <= p <= hi * 1.5
    return Evaluation(name="premium_in_quote_range", value=float(ok), comment=f"{p} vs [{lo:.0f}, {hi:.0f}]")


def decision_shows_range(*, output, **_):
    n = len(re.findall(r"\$\s?[\d,]+", output["draft"].get("decision", "")))
    return Evaluation(name="decision_shows_range", value=float(n >= 2), comment=output["draft"].get("decision"))


def mean_scores(*, item_results, **_):
    vals = [e.value for r in item_results for e in r.evaluations if e.name != "series_match"]
    return Evaluation(name="desk_pass_rate", value=sum(vals) / len(vals) if vals else 0.0)


if __name__ == "__main__":
    result = ensure_dataset().run_experiment(
        name="broker-desk", description="Orchestrator + data/forecast/critic/pricing/drafter agents, Timestral-209M",
        task=task, evaluators=[series_match, critic_trusted, premium_in_quote_range, decision_shows_range],
        run_evaluators=[mean_scores], max_concurrency=2)
    print(result.format())
    langfuse.flush()
