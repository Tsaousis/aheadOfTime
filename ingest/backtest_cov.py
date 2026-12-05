"""Backtest Timestral-209M with past covariates from gpu.series_daily on the gpu.backtest_cutoffs holdout split.

Writes run_id `be_209m_cov` (is_backtest = 1) to gpu.forecasts; gpu.backtest_scores scores it against
`exp_209m` (same model, no covariates) and `baseline`."""
import datetime as dt
import sys

import numpy as np
import pandas as pd
from timestral import TimestralForecaster

from advisor.multiagent import QS, TIMESTRAL, gpu_db

RUN_ID, H = "be_209m_cov", 28
COVS = ["hours_at_cap", "hours_tension", "spot_to_ondemand", "dispersion_ratio"]


def main(split="holdout"):
    ch = gpu_db()
    df = ch.query_df(f"SELECT series_id, day, price_median, {', '.join(COVS)} FROM series_daily")
    df["day"] = pd.to_datetime(df["day"])
    days = pd.date_range(df["day"].min(), df["day"].max(), freq="D")
    wide = {c: df.pivot(index="day", columns="series_id", values=c).reindex(days) for c in ["price_median", *COVS]}
    cutoffs = [r[0] for r in ch.query("SELECT cutoff FROM backtest_cutoffs WHERE split = {s:String} ORDER BY cutoff",
                                      parameters={"s": split}).result_rows]
    model = TimestralForecaster.from_pretrained(TIMESTRAL)
    ch.command("DELETE FROM forecasts WHERE run_id = {r:String}", parameters={"r": RUN_ID})
    made = dt.datetime.now(dt.UTC).replace(tzinfo=None, microsecond=0)
    for cut in cutoffs:
        ctx = wide["price_median"].loc[:pd.Timestamp(cut)]
        keep = ctx.columns[(ctx.notna().sum() >= 60) & ctx.iloc[-7:].notna().any()]
        ctx = ctx[keep]
        start = ctx.notna().idxmax().min()
        ctx = ctx.loc[start:]
        cov = np.stack([wide[c].loc[start:pd.Timestamp(cut), keep].ffill().fillna(0).T.to_numpy(np.float32)
                        for c in COVS], axis=1)
        out = model.forecast(ctx.T.to_numpy(np.float32)[:, None, :], prediction_length=H, past_covariates=cov)
        q = {lv: np.asarray(out.quantile(lv)).reshape(len(keep), H) for lv in QS}
        rows = [[RUN_ID, sid, "timestral", "209M", made, cut, cut + dt.timedelta(days=h), h]
                + [float(q[lv][b, h - 1]) for lv in QS] + [1]
                for b, sid in enumerate(keep) for h in range(1, H + 1)]
        ch.insert("forecasts", rows, column_names=["run_id", "series_id", "model", "model_size", "made_at", "cutoff",
                  "target_day", "horizon", "q01", "q05", "q10", "q25", "q50", "q75", "q90", "q95", "q99",
                  "is_backtest"])
        print(cut, len(keep), flush=True)
    r = ch.query("SELECT run_id, horizon_bucket, n, round(mape, 3), round(coverage_q10_q90, 3), round(pinball, 4) "
                 "FROM backtest_scores WHERE split = {s:String} AND run_id IN ('be_209m_cov', 'exp_209m', 'baseline')"
                 " ORDER BY horizon_bucket, run_id", parameters={"s": split})
    for row in r.result_rows:
        print(row)


if __name__ == "__main__":
    main(*sys.argv[1:])
