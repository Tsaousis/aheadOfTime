"""Forecast every daily price series in `timestral_features` with Timestral (zero-shot) and store Q10/Q50/Q90
in `timestral_forecasts`. Past covariates: `past_*` columns. Known-future covariates: calendar features."""
import argparse
import os

import numpy as np
import pandas as pd
import torch
from timestral import TimestralForecaster

from ingest.common import clickhouse, ensure_schema

MODEL = os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-209M")
HORIZONS = (7, 14, 30)


def calendar(ts):
    ts = pd.DatetimeIndex(ts)
    return np.stack([ts.day_of_week / 6, (ts.day - 1) / 30, ts.is_month_end.astype(float), ts.is_quarter_end.astype(float)])


def main(min_days=30, horizon=max(HORIZONS)):
    client = clickhouse()
    ensure_schema(client)
    df = client.query_df("SELECT * FROM timestral_features ORDER BY series_id, ts")
    model = TimestralForecaster.from_pretrained(MODEL, device="cuda" if torch.cuda.is_available() else "cpu")
    past_cols = [c for c in df.columns if c.startswith("past_")]
    rows = []
    for sid, g in df.groupby("series_id"):
        g = g.set_index(pd.to_datetime(g["ts"])).asfreq("D")
        if g["target"].notna().sum() < min_days:
            continue
        future_ts = pd.date_range(g.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
        past = g[past_cols].astype(float).to_numpy().T
        past = past[~np.isnan(past).all(axis=1)]
        fc = model.forecast(
            g["target"].astype(float).to_numpy()[None, None, :],
            prediction_length=horizon,
            past_covariates=past[None] if len(past) else None,
            known_covariates=calendar(g.index.append(future_ts))[None],
        )
        q10, q50, q90 = (np.asarray(fc.quantile(q)).reshape(-1) for q in (0.1, 0.5, 0.9))
        for h in HORIZONS:
            rows.append([sid, h, float(q10[h - 1]), float(q50[h - 1]), float(q90[h - 1]), MODEL.split("/")[-1]])
        print(f"{sid}: {len(g)}d -> 30d q10={q10[-1]:.2f} q50={q50[-1]:.2f} q90={q90[-1]:.2f}")
    client.insert("timestral_forecasts", rows, column_names=["series_id", "horizon_days", "q10", "q50", "q90", "model"])
    print(f"{len(rows)} forecasts written ({len(rows) // len(HORIZONS)} series)")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--min-days", type=int, default=30)
    main(p.parse_args().min_days)
