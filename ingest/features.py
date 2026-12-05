"""Build the TimeStral input table `timestral_features` (daily, one row per series_id + day)."""
import pandas as pd

from ingest.common import DATA_DIR, clickhouse

STATIC = ["provider", "region", "gpu_model", "price_type"]


def main():
    client = clickhouse()
    df = client.query_df(
        "SELECT series_id, toDate(ts) AS ts, any(provider) provider, any(region) region, any(gpu_model) gpu_model,"
        " any(price_type) price_type, avg(price_per_gpu_hour) target, max(offers) offers"
        " FROM gpu_prices FINAL GROUP BY series_id, ts ORDER BY series_id, ts"
    )
    df["ts"] = pd.to_datetime(df["ts"])
    g = df.groupby("series_id")["target"]
    df["past_return_1d"] = g.pct_change()
    df["past_volatility_7d"] = df.groupby("series_id")["past_return_1d"].transform(lambda s: s.rolling(7, min_periods=3).std())
    df["past_range_7d_pct"] = g.transform(lambda s: (s.rolling(7, min_periods=3).max() - s.rolling(7, min_periods=3).min()) / s)

    # Capacity tension: hyperscaler premium over neo-cloud for the same GPU and day (Silicon Data)
    sd = df[df["provider"].str.startswith("silicondata")].pivot_table(index=["ts", "gpu_model"], columns="price_type", values="target")
    if {"hyperscaler", "neocloud"} <= set(sd.columns):
        spread = (sd["hyperscaler"] / sd["neocloud"] - 1).rename("past_hyper_neo_spread").reset_index()
        df = df.merge(spread, on=["ts", "gpu_model"], how="left")

    # Interruption risk: worst AWS spot interruption bucket for the GPU model (Spot Advisor)
    risk = client.query_df("SELECT gpu_model, max(interruption_max_pct) past_spot_interruption_pct FROM spot_risk GROUP BY gpu_model")
    df = df.merge(risk, on="gpu_model", how="left")

    df["future_dow"] = df["ts"].dt.day_of_week
    df["future_day_of_month"] = df["ts"].dt.day
    df["future_is_month_end"] = df["ts"].dt.is_month_end.astype(int)
    df["future_is_quarter_end"] = df["ts"].dt.is_quarter_end.astype(int)

    df = df.drop(columns=["offers"]) if df["offers"].max() <= 1 else df.rename(columns={"offers": "past_offers"})
    df.to_csv(DATA_DIR / "timestral_features.csv", index=False)
    client.command("DROP TABLE IF EXISTS timestral_features")
    def ch_type(c):
        if c == "ts":
            return "Date"
        if df[c].dtype.kind in "iu":
            return "Int64"
        if df[c].dtype.kind == "f":
            return "Nullable(Float64)"
        return "String"

    cols = ", ".join(f"`{c}` {ch_type(c)}" for c in df.columns)
    client.command(f"CREATE TABLE timestral_features ({cols}) ENGINE = MergeTree ORDER BY (series_id, ts)")
    client.insert_df("timestral_features", df.astype({c: object for c in df.columns if df[c].dtype.kind == "f"}).where(df.notna(), None))
    n = df.groupby("series_id").size()
    print(f"timestral_features: {len(df)} rows, {len(n)} series; series with >=30 days: {(n >= 30).sum()}")
    print(df[df["series_id"].str.startswith("silicondata")].tail(3).T)


if __name__ == "__main__":
    main()
