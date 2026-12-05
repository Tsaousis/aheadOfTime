"""Silicon Data GPU rental index (daily, neo-cloud vs hyperscaler) and forward curves, via the
public archive github.com/xcidjazz/silicon-data-tracker (Silicon Data itself serves only 7 days)."""
import io

import httpx
import pandas as pd

from ingest.common import DATA_DIR, clickhouse, clickhouse_configured, ensure_schema, series_id, write

BASE = "https://raw.githubusercontent.com/xcidjazz/silicon-data-tracker/main/data"
GPU = {"h100": "H100", "a100": "A100", "h200": "H200", "mi300x": "MI300X", "b200": "B200"}
TIER = {"neo": "neocloud", "hyper": "hyperscaler"}


def rental_index(http):
    df = pd.read_csv(io.StringIO(http.get(f"{BASE}/gpu_rental_index.csv").text))
    rows = []
    for col in df.columns.drop("date"):
        gpu, tier = col.split("_")
        for date, price in zip(df["date"], df[col]):
            if pd.isna(price):
                continue
            rows.append({
                "series_id": series_id("silicondata", "global", GPU[gpu], TIER[tier]),
                "ts": pd.Timestamp(date).to_pydatetime(), "provider": f"silicondata_{TIER[tier]}",
                "region": "global", "datacenter": "global", "gpu_model": GPU[gpu], "gpu_count": 1,
                "instance_type": "index", "price_type": TIER[tier], "price_per_gpu_hour": float(price),
                "instance_price": float(price), "offers": 1, "reliability": None,
                "source": "silicon_data_gpu_rental_index",
            })
    write(rows, "silicon_data")


def forward_curve(http):
    df = pd.read_csv(io.StringIO(http.get(f"{BASE}/forward_curve.csv").text))
    long = df.melt(id_vars=["date", "gpu", "rate_type"], var_name="tenor", value_name="rate").dropna()
    long = pd.DataFrame({
        "date": pd.to_datetime(long["date"]).dt.date, "gpu_model": long["gpu"], "rate_type": long["rate_type"],
        "tenor_month": long["tenor"].str[1:].astype(int), "rate": long["rate"].astype(float),
        "source": "silicon_data_forward_curve",
    })
    long.to_csv(DATA_DIR / "forward_curve.csv", index=False)
    msg = f"forward_curve: {len(long)} rows -> forward_curve.csv"
    if clickhouse_configured():
        client = clickhouse()
        ensure_schema(client)
        client.insert_df("gpu_forward_curve", long)
        msg += " + clickhouse"
    print(msg)


def main():
    DATA_DIR.mkdir(exist_ok=True)
    with httpx.Client(timeout=60) as http:
        rental_index(http)
        forward_curve(http)


if __name__ == "__main__":
    main()
