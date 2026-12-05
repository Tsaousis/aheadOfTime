# Dataset brief for the backend agent: GPU compute cover

Generated from live ClickHouse queries by `handoff/gen_brief.py`. Each number below comes with the query that reproduces it.

## 1. What exists

Adam's part of the project is the dataset. It is complete and live in ClickHouse Cloud, database `gpu`: AWS spot prices for GPU instances, contract prices, risk priors, and the stores that the event rules require (`forecasts`, `agent_outputs`). The backend, the forecasting and the multi-agent design are yours.

To prove that the dataset works with Timestral, Adam ran a validation: a Timestral-28M backtest (`run_id = 'data_validation'`), a reference 30-day forecast for 151 series (`run_id = 'live'`) and a SQL premium calculator (`gpu.v_premium_quote`). Use them, replace them or ignore them. They are a starting point, not your design.

## 2. Connect

- Host: `k5382nf8dk.eu-west-2.aws.clickhouse.cloud`. User: `default`. **The password is given in person. Do not put it in code, git, Discord or Langfuse.**
- **Use port 443.** The venue Wi-Fi blocks port 8443.
- Python:
  ```python
  import certifi, clickhouse_connect
  ch = clickhouse_connect.get_client(host=CH_HOST, port=443, username="default",
                                     password=CH_PASSWORD, secure=True, ca_cert=certifi.where())
  ```
  `ca_cert=certifi.where()` is necessary on python.org builds of Python (else `CERTIFICATE_VERIFY_FAILED`).
- curl: `curl -u default:$CH_PASSWORD https://$CH_HOST/ --data-binary 'SELECT 1'`
- To see the exact definition of any object, run `SHOW CREATE TABLE gpu.<name>` or `SHOW CREATE VIEW gpu.v_premium_quote`. Do not copy SQL from this brief when the server can give it.

## 3. Rules you must follow (the judges check them)

1. **Every forecast goes to `gpu.forecasts`**, with `run_id`, `series_id`, `model`, `model_size`, `made_at`, `cutoff`, `target_day`, `horizon`, `q01 q05 q10 q25 q50 q75 q90 q95 q99`, `is_backtest`.
2. **`gpu.v_premium_quote` reads the freshest non-backtest `timestral` run for the series** (for example your `be_desk` run, else Adam's `live` run); its column `price_source` shows which run it used. Write experiments with your own `run_id` (for example `be_<name>`). Never delete rows with `run_id` `live`, `live_cap`, `data_validation` or `baseline` unless you replace `live` or `live_cap` on purpose with a better run. `live_cap` is the 30-day forecast of `hours_at_cap` (second target) that the premium reads for P(shortage).
3. **Every agent output goes to `gpu.agent_outputs`**: `run_id, agent, made_at, series_id, output_json, langfuse_trace_id`. Fill `langfuse_trace_id` with the id of the Langfuse trace of that run.
4. **Every agent run is traced in Langfuse.**
5. **A "buy cover" or "send quote" action waits for human approval.** Nothing goes to a real broker or startup unsupervised.
6. **Forecasts come from Timestral.** Mistral Large 4 decides what to forecast and what to do with the answer.

## 3b. Langfuse: trace, evaluate with feedback, show the cost (judged: 20 points)

The judges ask for: every run traced, at least one scored evaluation, and the cost per run. The calls below come from the Langfuse Python SDK docs (checked 2026-12-05). Confirm them against the SDK version you install.

1. **Trace every agent step.** Wrap each agent in an observation; wrap each Mistral call as a `generation` and record the token usage, so that Langfuse can show the cost:
   ```python
   from langfuse import get_client, observe
   langfuse = get_client()

   @observe(as_type="generation")
   def call_mistral(**kwargs):
       res = mistral_client.chat.complete(**kwargs)
       langfuse.update_current_generation(
           model=kwargs["model"], input=kwargs["messages"], output=res.choices[0].message.content,
           usage_details={"input": res.usage.prompt_tokens, "output": res.usage.completion_tokens})
       return res
   ```
   If Langfuse has no price for the Mistral Large 4 model name, it cannot compute the cost from the tokens: then define the model price in the Langfuse project settings, or pass the cost explicitly (see the Langfuse docs page "Model usage and cost tracking").
2. **Link the run to ClickHouse.** Inside the run, `trace_id = langfuse.get_current_trace_id()`; write it to `gpu.agent_outputs.langfuse_trace_id`.
3. **Scored evaluation (automatic).** After the forecast agent runs, read its backtest score from ClickHouse and attach it to the trace:
   `SELECT run_id, horizon_bucket, pinball, coverage_q10_q90 FROM gpu.backtest_scores WHERE run_id = '<your run>' AND split = 'holdout'`
   ```python
   langfuse.create_score(trace_id=trace_id, name="holdout_pinball_1_7d", value=pinball, data_type="NUMERIC")
   langfuse.create_score(trace_id=trace_id, name="holdout_coverage_q10_q90", value=coverage, data_type="NUMERIC")
   ```
4. **Critic verdict.** The critic agent attaches its decision: `create_score(trace_id=..., name="critic_verdict", value="accept" or "reject", data_type="CATEGORICAL", comment=reason)`.
5. **Human feedback.** When the human approves or rejects the quote (rule 5 in section 3): `create_score(trace_id=..., name="human_approval", value=1 or 0, data_type="BOOLEAN", comment=reason)`.
6. **Demo:** open the Langfuse trace of the demo run and show the agent steps, the SQL tool calls, the scores, the latency and the cost.

## 4. Tables (database `gpu`)

| table | engine | rows |
|---|---|---|
| agent_outputs | SharedMergeTree | 99 |
| availability_by_gpu | SharedMergeTree | 5505 |
| availability_monthly | SharedMergeTree | 71423 |
| aws_contract_prices | SharedMergeTree | 1225 |
| backtest_cutoffs | SharedMergeTree | 35 |
| backtest_scores | View | view |
| backtest_scores_by_series | View | view |
| features_daily | SharedMergeTree | 168456 |
| forecasts | SharedMergeTree | 1668011 |
| gpu_instances | SharedMergeTree | 85 |
| neocloud_weekly | SharedMergeTree | 17578 |
| outage_priors | SharedMergeTree | 7 |
| region_codes | SharedMergeTree | 34 |
| series_daily | SharedMergeTree | 168456 |
| sla_rules | SharedMergeTree | 7 |
| spot_hourly | SharedMergeTree | 58510522 |
| spot_interruption_snapshot | SharedMergeTree | 799 |
| spot_raw | SharedReplacingMergeTree | 6856686 |
| v_premium_quote | View | view |

Main objects:
- `series_daily` — **the Timestral target.** One daily series per region × GPU model, `series_id` = `aws_<region>_<GPU>` (for example `aws_us-east-1_H100`). Target column: `price_median` (spot $ per GPU-hour). Days 2026-03-01 to 2026-06-30 are missing in the source: feed NaN. Risk columns: `hours_at_cap` (hours where a zone is at the on-demand cap = no spot capacity), `hours_tension`, `spot_to_ondemand`, `dispersion_ratio` (p90/p10 across zones). `spot_to_ondemand`, `hours_tension` and `hours_at_cap` are NULL before 2025-06-01 for H100/H200/A100, because AWS cut those on-demand prices in June 2025 and the table holds only today's on-demand price (`ondemand_per_gpu_hour` itself is filled).
- `spot_raw` (price changes), `spot_hourly` (hourly grid per zone and instance) — the scale layer.
- `aws_contract_prices` (on-demand, 1-year, 3-year per instance and region), `neocloud_weekly` (neo-cloud prices by reservation term), `gpu_instances`, `spot_interruption_snapshot`, `sla_rules`, `outage_priors`, `availability_monthly`, `availability_by_gpu`.
- `forecasts`, `agent_outputs`, `backtest_cutoffs`, `backtest_scores` (view, per run), `backtest_scores_by_series` (view), `v_premium_quote` (parameterized view).

## 5. Data tools ready for your agents

Only `gpu.v_premium_quote` is stored on the server (`SHOW CREATE VIEW gpu.v_premium_quote`). The SQL for Q1–Q7 is in the file `showcase.sql`: Adam sends it with this brief. Parameters are ClickHouse query parameters: over HTTP send `?param_<name>=<value>`; in clickhouse_connect pass `parameters={...}`.

| Possible agent (roles from the event slide 'How the pieces fit') | Data tool available | What it returns |
|---|---|---|
| Orchestrator (Mistral Large 4) | — | plans, picks the series, calls the others, makes the final call |
| Data agent | Q1 cross-zone arbitrage (param `gpu_model`), Q2 tension radar, Q3 volatility leaderboard, Q7 scale query | market state, in SQL |
| Forecast agent | Timestral on `series_daily` (code in section 6), writes `gpu.forecasts` | q01–q99, 1–30 days |
| Critic | `SELECT * FROM gpu.backtest_scores WHERE run_id = ...`, `gpu.backtest_scores_by_series` | is the forecast trustworthy for this series? |
| Advisor / drafter | Q4 forecast lookup (param `series_id`), `gpu.v_premium_quote` | premium, components, stressed loss; draft quote for human approval |

Premium call (all 6 parameters are required):
```sql
SELECT * FROM gpu.v_premium_quote(series_id = 'aws_us-east-1_H100', n_gpus = 512, horizon_days = 30,
                                  sla_threshold_hours = 7, outage_hours = 2, spot_share = 0)   -- 0 = outage-only cover
```
Columns (each component is a column, so the advisor agent can explain it): `contract_usd_gpu_h`, `ondemand_usd_gpu_h`, `spot_mean_usd_gpu_h`, `p_shortage`, `failover_usd_gpu_h`, `expected_failures`, `lost_compute_per_failure_usd`, `failover_per_failure_usd`, `severity_per_failure_usd`, `outage_expected_loss_usd`, `spike_expected_loss_usd`, `premium_usd`, `broker_fee_usd`, `premium_usd_gpu_h`, `premium_pct_of_spot_spend`, `failures_p90`, `stressed_loss_p90_usd`, `price_source`, `shortage_source`.

Method (team decisions of 2026-12-05):
- **Frequency** = Llama 3 failure rate × GPUs × days. Timestral cannot forecast it: there is no public failure time series.
- **Severity per failure** = GPUs × outage hours × (**contract price paid for nothing** + **failover price**), only for outages **shorter** than the SLA threshold. An outage of the threshold or longer pays 0, because the operator refunds it. **So use the scenarios 0.5, 2 and 6 h, not 7 h.** One failed GPU stalls the whole synchronous job, so all GPUs count. Contract price = AWS 1-year commitment price per GPU-hour for that region and GPU.
- **Failover price** = P(shortage) × on-demand price + (1 − P(shortage)) × **mean** forecast spot price. The mean comes from the 9 forecast quantiles.
- **P(shortage)** = forecast `hours_at_cap` / 24, with a floor at its long-run rate since 2025-06-01 (a calm month must not erase a shortage regime that comes back). `hours_at_cap` counts the hours where **any** zone of the region is at the on-demand cap, so it is a conservative (high) measure of shortage. The stressed case uses the forecast q95, because `hours_at_cap` is bimodal (about 0 or 24 h a day). This is the **second Timestral target** (run `live_cap`, model `timestral_cap`, same table `gpu.forecasts`, values 0–24 hours per day).
- **Stressed loss (about 1 in 10)** = Poisson p90 failure count, q90 spot price and q90 shortage. Show it next to the premium.
- **Spike cover is optional**: `spot_share = 0` turns it off (outage-only cover, the wedge). With `spot_share > 0`, it adds a call option above today's price + 10 %.
- Premium = expected loss × 1.25 / (1 − 0.05 broker commission).
- Mistral Large 4 can present several scenarios (outage hours, spot share) for the negotiation with the broker and the startup.

**Show the uncertainty next to the decision:** call the quote for `outage_hours` = 0.5, 2 and 6, and show `stressed_loss_p90_usd` beside `premium_usd`.

## 6. Validation code that reads the dataset (tested: about 2 s per cutoff on CPU for ~190 series)

```python
# pip install git+https://github.com/mistralai/timestral.git certifi clickhouse-connect pandas
import datetime as dt, numpy as np, pandas as pd
from timestral import TimestralForecaster
fc = TimestralForecaster.from_pretrained("mistralai/Timestral-28M")
df = ch.query_df("SELECT series_id, day, price_median FROM gpu.series_daily")
wide = df.pivot(index="day", columns="series_id", values="price_median")
wide.index = pd.to_datetime(wide.index)
wide = wide.reindex(pd.date_range(wide.index.min(), wide.index.max(), freq="D"))  # NaN = missing day
cut, H = wide.index.max(), 30
ctx = wide.loc[:cut]
keep = ctx.columns[(ctx.notna().sum() >= 60) & ctx.iloc[-7:].notna().any()]   # active series
ctx = ctx[keep]; ctx = ctx.loc[ctx.notna().idxmax().min():]
out = fc.forecast(ctx.T.to_numpy(dtype=np.float32), prediction_length=H)
q = np.asarray(out.quantiles)[:, 0]                                  # (series, H, 21)
levels = [round(float(l), 4) for l in out.quantile_levels]
idx = [levels.index(w) for w in (0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99)]
made = dt.datetime.utcnow().replace(microsecond=0)
rows = [["live", sid, "timestral", "28M", made, cut.date(), (cut + dt.timedelta(days=h)).date(), h]
        + [float(q[b, h - 1, i]) for i in idx] + [0]
        for b, sid in enumerate(keep) for h in range(1, H + 1)]
ch.command("DELETE FROM gpu.forecasts WHERE run_id = 'live'")
ch.insert("gpu.forecasts", rows, column_names=["run_id", "series_id", "model", "model_size", "made_at", "cutoff",
          "target_day", "horizon", "q01", "q05", "q10", "q25", "q50", "q75", "q90", "q95", "q99", "is_backtest"])
```
For a backtest, use the cutoffs in `gpu.backtest_cutoffs` (split `history`, `recent`, `holdout`), horizon 1–28, `is_backtest = 1` and your own `run_id`. Then `SELECT * FROM gpu.backtest_scores` scores it in SQL.

## 7. Verified numbers for the pitch

**Scale.** 6,856,686 spot price changes, 2,661 zone-level series, 83 GPU instance types, 28 AWS regions, 2022-05-31 → 2026-11-30. 58,510,522 hourly points. 210 daily series (168,456 rows).
```sql
SELECT count(), uniqExact((az_id, instance_type)), uniqExact(instance_type), uniqExact(region), toDate(min(ts)), toDate(max(ts)) FROM gpu.spot_raw
SELECT count(), uniqExact(series_id) FROM gpu.spot_hourly
SELECT count(), uniqExact(series_id), min(day), max(day) FROM gpu.series_daily
```

**Same GPU, same region, same hour.** On 2026-11-01 00:00 UTC, `p5.48xlarge` (8 × H100) in us-east-1 cost 37.38 $/h in zone `use1-az4` and 20.6 $/h in `use1-az6` (+81 %).
```sql
SELECT az_id, round(argMax(price, ts), 2) FROM gpu.spot_raw WHERE instance_type = 'p5.48xlarge' AND az_id IN ('use1-az4', 'use1-az6') AND ts = '2026-11-01 00:00:00' GROUP BY az_id ORDER BY az_id
```

**H100 today across AWS.** 35 zones in 14 regions quote H100 spot in the last 7 days: from 1.91 to 6.45 $/GPU-hour, median 3.62. The cheapest zone is 47.3 % below the median.
```sql
WITH (SELECT max(hour) FROM gpu.spot_hourly) AS last_hour SELECT count(), uniqExact(region), round(min(p), 2), round(median(p), 2), round(max(p), 2), round(100 * (1 - min(p) / median(p)), 1) FROM ( SELECT region, az_id, min(price) AS p FROM (  SELECT region, az_id, instance_type, argMax(price_per_gpu_hour, hour) AS price FROM gpu.spot_hourly  WHERE hour > last_hour - INTERVAL 7 DAY AND gpu_model = 'NVIDIA H100'  GROUP BY region, az_id, instance_type) GROUP BY region, az_id)
```

**Shortage signal.** Since 2025-06-01, on 20.4 % of series-days at least one zone was at the on-demand cap (no spot discount left = no spare capacity). On 5.6 % of series-days, the median spot price was at 80 % of on-demand or more.
```sql
SELECT round(100 * avg(hours_at_cap > 0), 1), round(100 * avg(hours_tension > 0), 1) FROM gpu.series_daily WHERE day >= '2025-06-01'
```

**Backtest — holdout (2026-11-02 → 2026-11-30, never seen by the model), Timestral-28M vs a fair baseline** (last value + empirical band learned on the history split), on the same rows:
- 1–7 days: pinball loss 0.0243 vs 0.0393 (-38 %), MAPE 4.2 % vs 5.3 %.
- 8–14 days: pinball loss 0.068 vs 0.0961 (-29 %).

| split | horizon | model | n | mape_pct | cover_q10_q90_pct | pinball |
|---|---|---|---|---|---|---|
| holdout | 1-7d | naive_empirical | 1029 | 5.3 | 65.0 | 0.0393 |
| holdout | 1-7d | timestral | 1029 | 4.2 | 76.0 | 0.0243 |
| holdout | 15-28d | naive_empirical | 2058 | 17.6 | 72.0 | 0.1129 |
| holdout | 15-28d | timestral | 2058 | 16.1 | 74.0 | 0.1048 |
| holdout | 8-14d | naive_empirical | 1029 | 13.9 | 69.0 | 0.0961 |
| holdout | 8-14d | timestral | 1029 | 11.2 | 76.0 | 0.068 |
| recent | 1-7d | naive_empirical | 5894 | 4.1 | 74.0 | 0.024 |
| recent | 1-7d | timestral | 5894 | 3.4 | 82.0 | 0.016 |
| recent | 15-28d | naive_empirical | 11668 | 15.3 | 78.0 | 0.0918 |
| recent | 15-28d | timestral | 11668 | 15.1 | 77.0 | 0.0906 |
| recent | 8-14d | naive_empirical | 5886 | 9.5 | 76.0 | 0.0549 |
| recent | 8-14d | timestral | 5886 | 8.8 | 78.0 | 0.0466 |

```sql
WITH common AS (
  SELECT series_id, cutoff, target_day FROM gpu.forecasts
  WHERE is_backtest = 1 AND run_id IN ('data_validation', 'baseline') AND model IN ('timestral', 'naive_empirical')
  GROUP BY series_id, cutoff, target_day HAVING uniqExact(model) = 2)
SELECT c.split, multiIf(f.horizon <= 7, '1-7d', f.horizon <= 14, '8-14d', '15-28d') AS horizon, f.model,
  count() AS n,
  round(100 * avg(abs(f.q50 - s.price_median) / s.price_median), 1) AS mape_pct,
  round(100 * avg(s.price_median >= f.q10 AND s.price_median <= f.q90), 0) AS cover_q10_q90_pct,
  round(avg(arraySum(arrayMap((q, l) -> if(s.price_median >= q, l * (s.price_median - q), (1 - l) * (q - s.price_median)),
        [f.q01, f.q05, f.q10, f.q25, f.q50, f.q75, f.q90, f.q95, f.q99],
        [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99])) / 9), 4) AS pinball
FROM gpu.forecasts AS f
INNER JOIN common USING (series_id, cutoff, target_day)
INNER JOIN gpu.series_daily AS s ON s.series_id = f.series_id AND s.day = f.target_day
INNER JOIN gpu.backtest_cutoffs AS c ON c.cutoff = f.cutoff
WHERE f.is_backtest = 1 AND f.run_id IN ('data_validation', 'baseline') AND f.model IN ('timestral', 'naive_empirical')
GROUP BY c.split, horizon, f.model
ORDER BY c.split = 'holdout' DESC, c.split, horizon, f.model
```

**Premium quote, 512 H100, 30 days, us-east-1, SLA threshold 7 h** (price: be_desk @ 2026-11-30, shortage: live_cap, P(shortage) = 0.249):

| outage hours per failure | spike cover (spot share) | premium $ | premium $/GPU-h | % of spot spend | broker fee $ | expected loss $ | stressed (P90) loss without cover $ |
|---|---|---|---|---|---|---|---|
| 0.5 | 0.0 | 23,646 | 0.0641 | 1.37 | 1,182 | 17,971 | 30,021 |
| 2.0 | 0.0 | 94,583 | 0.2566 | 5.49 | 4,729 | 71,883 | 120,083 |
| 6.0 | 0.0 | 283,750 | 0.7697 | 16.47 | 14,187 | 215,650 | 360,250 |
| 2.0 | 0.5 | 150,397 | 0.408 | 8.73 | 7,520 | 114,301 | 253,639 |

```sql
SELECT outage_hours, spot_share, premium_usd, premium_usd_gpu_h, premium_pct_of_spot_spend, broker_fee_usd, expected_loss_usd, stressed_loss_p90_usd, p_shortage, price_source, shortage_source FROM gpu.v_premium_quote(series_id = 'aws_us-east-1_H100', n_gpus = 512, horizon_days = 30, sla_threshold_hours = 7, outage_hours = {oh:Float64}, spot_share = {ss:Float64})
```

**Outage prior (Meta, Llama 3, arXiv 2407.21783):** 419 unexpected interruptions on 16,384 H100 in 54 days = 0.4736 per 1,000 GPU-days.

## 8. Research on the validation forecast (optional for the backend)

Goal: improve the validation forecast. Rule: variants were chosen on the `history` and `recent` splits only; the holdout was run once, for the chosen variant. All variants are scored on the same rows.

**Recent split (6 cutoffs, 2026-08-10 → 2026-10-19):**

| run | horizon | n | pinball | mape_pct | cover_q10_q90_pct |
|---|---|---|---|---|---|
| cov_p1090 | 1-7d | 5894 | 0.01589 | 3.38 | 81.6 |
| data_validation | 1-7d | 5894 | 0.01601 | 3.42 | 81.7 |
| exp_209m | 1-7d | 5894 | 0.0158 | 3.42 | 79.9 |
| exp_ctx730 | 1-7d | 5894 | 0.016 | 3.41 | 81.9 |
| exp_ens | 1-7d | 5894 | 0.01582 | 3.41 | 81.1 |
| exp_log28m | 1-7d | 5894 | 0.01629 | 3.41 | 82.4 |
| cov_p1090 | 15-28d | 11668 | 0.08963 | 14.83 | 78.2 |
| data_validation | 15-28d | 11668 | 0.09064 | 15.15 | 77.5 |
| exp_209m | 15-28d | 11668 | 0.09076 | 15.26 | 76.1 |
| exp_ctx730 | 15-28d | 11668 | 0.09092 | 15.18 | 76.9 |
| exp_ens | 15-28d | 11668 | 0.09033 | 15.16 | 76.9 |
| exp_log28m | 15-28d | 11668 | 0.09669 | 15.3 | 78.2 |
| cov_p1090 | 8-14d | 5886 | 0.04619 | 8.68 | 79.2 |
| data_validation | 8-14d | 5886 | 0.04657 | 8.83 | 78.4 |
| exp_209m | 8-14d | 5886 | 0.04636 | 8.82 | 76.9 |
| exp_ctx730 | 8-14d | 5886 | 0.04669 | 8.85 | 78.4 |
| exp_ens | 8-14d | 5886 | 0.04627 | 8.81 | 78.0 |
| exp_log28m | 8-14d | 5886 | 0.04745 | 8.84 | 79.3 |

**Holdout (2026-11-02), chosen variant vs reference:**

| run | horizon | n | pinball | mape_pct | cover_q10_q90_pct |
|---|---|---|---|---|---|
| data_validation | 1-7d | 1029 | 0.02428 | 4.21 | 76.1 |
| exp_ens | 1-7d | 1029 | 0.02368 | 4.2 | 75.6 |
| data_validation | 15-28d | 2058 | 0.10476 | 16.1 | 74.1 |
| exp_ens | 15-28d | 2058 | 0.10163 | 15.83 | 74.6 |
| data_validation | 8-14d | 1029 | 0.06801 | 11.22 | 76.4 |
| exp_ens | 8-14d | 1029 | 0.06593 | 11.15 | 76.3 |

Runs: `data_validation` = Timestral-28M, full context, no covariates (reference). `exp_209m` = Timestral-209M. `exp_ens` = average of the 28M and 209M quantiles (model `timestral_ens`, size `28M+209M`). `cov_p1090` = 28M + past covariates `price_p10_zone`, `price_p90_zone`. `exp_ctx730` = 28M with the last 730 days only. `exp_log28m` = 28M on log(price).

**FPP-guided covariate tests (recent split, each covariate type alone vs the reference):** `fpp_rel` = related series as past covariates (FPP 10.6: same GPU in the other regions, other GPUs in the same region); `fpp_cap` = capacity signal as past covariates (`hours_at_cap`, `spot_to_ondemand`); `fpp_cal` = known-future calendar indicators (FPP 7.4: day of week, month end). Static categoricals were not tested: Timestral target-encodes a categorical over each series' own context, so a code that is constant within a series carries no information.

| run | horizon | n | pinball | mape_pct | cover_q10_q90_pct |
|---|---|---|---|---|---|
| data_validation | 1-7d | 5894 | 0.01601 | 3.42 | 81.7 |
| fpp_cal | 1-7d | 5894 | 0.01624 | 3.42 | 80.9 |
| fpp_cap | 1-7d | 5894 | 0.01597 | 3.4 | 81.5 |
| fpp_rel | 1-7d | 5894 | 0.01625 | 3.45 | 82.1 |
| data_validation | 15-28d | 11668 | 0.09064 | 15.15 | 77.5 |
| fpp_cal | 15-28d | 11668 | 0.09183 | 15.35 | 77.5 |
| fpp_cap | 15-28d | 11668 | 0.09195 | 15.11 | 77.2 |
| fpp_rel | 15-28d | 11668 | 0.09094 | 15.2 | 77.7 |
| data_validation | 8-14d | 5886 | 0.04657 | 8.83 | 78.4 |
| fpp_cal | 8-14d | 5886 | 0.04726 | 8.91 | 78.5 |
| fpp_cap | 8-14d | 5886 | 0.04664 | 8.79 | 78.4 |
| fpp_rel | 8-14d | 5886 | 0.04696 | 8.87 | 78.5 |

None of them lowers the pinball loss in any horizon bucket, so no holdout run was made for them. The 7-day seasonal naive baseline (`snaive7`, FPP 5.2) is worse than plain naive everywhere: GPU spot prices have no weekly seasonality.

Findings:
- The best variant is the 28M + 209M ensemble (`exp_ens`). The gain over the reference is small (pinball 0.3 % to 3.1 % lower; q10–q90 coverage about the same). The covariates give about the same small gain.
- The log transform and a shorter context make the forecast worse.
- Conclusion for the backend: Timestral-28M on `price_median` with full context is already a strong default. The ensemble is optional.
- The calibration tests (`conf_*` runs) bring the q10–q90 coverage to 80 % on `recent` but make the pinball loss slightly worse. They were not run on the holdout.

