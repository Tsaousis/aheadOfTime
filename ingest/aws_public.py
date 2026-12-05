"""AWS data that needs no credentials: live spot prices (spot.js) and Spot Advisor interruption rates."""
import json
from datetime import date

import httpx
import pandas as pd

from ingest.aws_spot import INSTANCES
from ingest.common import DATA_DIR, clickhouse, clickhouse_configured, ensure_schema, now_hour, series_id, write

SPOT_JS = "https://website.spot.ec2.aws.a2z.com/spot.js"
ADVISOR = "https://spot-bid-advisor.s3.amazonaws.com/spot-advisor-data.json"


def live_prices(http):
    t = http.get(SPOT_JS).text
    d = json.loads(t[t.index("(") + 1: t.rindex(")")])
    ts, rows = now_hour(), []
    for reg in d["config"]["regions"]:
        for it in reg["instanceTypes"]:
            for s in it["sizes"]:
                if s["size"] not in INSTANCES:
                    continue
                usd = s["valueColumns"][0]["prices"]["USD"]
                try:
                    price = float(usd)
                except ValueError:
                    continue
                gpu, count = INSTANCES[s["size"]]
                region = reg["region"]
                rows.append({
                    "series_id": series_id("aws", region, gpu, "spot"), "ts": ts, "provider": "aws",
                    "region": region, "datacenter": region, "gpu_model": gpu, "gpu_count": count,
                    "instance_type": s["size"], "price_type": "spot", "price_per_gpu_hour": price / count,
                    "instance_price": price, "offers": 1, "reliability": None, "source": "aws_spot_js",
                })
    write(rows, "aws_live_spot")


def interruption_rates(http):
    d = http.get(ADVISOR).json()
    ranges = {r["index"]: r for r in d["ranges"]}
    rows = []
    for region, by_os in d["spot_advisor"].items():
        for itype, v in by_os.get("Linux", {}).items():
            if itype not in INSTANCES:
                continue
            r = ranges[v["r"]]
            rows.append({
                "date": date.today(), "provider": "aws", "region": region, "instance_type": itype,
                "gpu_model": INSTANCES[itype][0], "interruption_bucket": r["label"],
                "interruption_max_pct": r["max"], "savings_vs_on_demand_pct": v["s"], "source": "aws_spot_advisor",
            })
    df = pd.DataFrame(rows)
    df.to_csv(DATA_DIR / "spot_risk.csv", index=False)
    msg = f"spot_risk: {len(df)} rows -> spot_risk.csv"
    if clickhouse_configured() and len(df):
        client = clickhouse()
        ensure_schema(client)
        client.insert_df("spot_risk", df)
        msg += " + clickhouse"
    print(msg)


def main():
    DATA_DIR.mkdir(exist_ok=True)
    with httpx.Client(timeout=60) as http:
        live_prices(http)
        interruption_rates(http)


if __name__ == "__main__":
    main()
