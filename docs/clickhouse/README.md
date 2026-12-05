# ClickHouse in the project: screenshots from the live service

ClickHouse Cloud service `AOT` (London, eu-west-2, version 26.6), database `gpu`. Screenshots taken in the ClickHouse Cloud SQL console on 5 Dec 2026, 15:30–15:37. Each query below can be pasted in the SQL console to reproduce the screenshot.

## 1. The warehouse: 16 tables and 3 views

58.5M hourly spot prices, 6.86M raw AWS price changes, 1.67M Timestral forecasts, every agent output.

```sql
SELECT name, engine, total_rows, formatReadableSize(total_bytes) AS size
FROM system.tables WHERE database = 'gpu' ORDER BY total_rows DESC NULLS LAST;
```

![Tables](01-tables.png)

## 2. Scale: one query reads all 58.5M hourly rows in about 1 s

Hourly cross-zone price dispersion per GPU per month. Elapsed 1.046 s, 58,510,522 rows read (819 MB).

```sql
SELECT gpu_model, toStartOfMonth(hour) AS month,
       round(avg(mx / nullIf(mn, 0)), 2) AS avg_max_min_ratio, count() AS hours
FROM (SELECT gpu_model, hour, max(price_per_gpu_hour) AS mx, min(price_per_gpu_hour) AS mn
      FROM gpu.spot_hourly WHERE gpu_model != '' AND in_source_gap = 0
      GROUP BY gpu_model, hour)
GROUP BY gpu_model, month ORDER BY gpu_model, month;
```

![Full scan](02-full-scan-58M-rows.png)
![Full scan chart](03-full-scan-chart.png)

## 3. The premium is a SQL view

`gpu.v_premium_quote` is a parameterized view. It reads the freshest live Timestral price forecast (`be_desk`, Timestral-209M) and the `hours_at_cap` forecast for P(shortage). 512 H100, us-east-1, 30 days, SLA threshold 7 h, 2 h outage: premium $94,583, stressed P90 loss $120,083. Elapsed 101 ms.

This query uses `spot_share = 0` (outage-only cover). The reference run in the main README asks for "half on spot", so it adds the price-spike cover and gives $150,397 for the same 2 h outage.

```sql
SELECT outage_hours, premium_usd, premium_usd_gpu_h, premium_pct_of_spot_spend,
       stressed_loss_p90_usd, p_shortage, price_source
FROM gpu.v_premium_quote(series_id = 'aws_us-east-1_H100', n_gpus = 512, horizon_days = 30,
                         sla_threshold_hours = 7, outage_hours = 2, spot_share = 0);
```

![Premium view](04-premium-view.png)

## 4. Every forecast is stored

`gpu.forecasts`: 23 runs (live and backtest), each with the model, the model size, the time it was made and 9 quantiles.

```sql
SELECT run_id, model, model_size, if(is_backtest, 'backtest', 'live') AS kind,
       count() AS rows, uniqExact(series_id) AS series, max(made_at) AS last_made_at
FROM gpu.forecasts GROUP BY ALL ORDER BY kind DESC, rows DESC;
```

![Forecasts](05-forecasts-stored.png)

## 5. The team and the agents query ClickHouse all day

Finished queries on the `gpu` database per 15 minutes, from `system.query_log`.

```sql
SELECT toStartOfFifteenMinutes(event_time) AS t, count() AS queries,
       formatReadableQuantity(sum(read_rows)) AS rows_read, round(avg(query_duration_ms)) AS avg_ms
FROM clusterAllReplicas(default, system.query_log)
WHERE event_date = today() AND type = 'QueryFinish' AND has(databases, 'gpu')
GROUP BY t ORDER BY t;
```

![Query activity](06-query-log-activity.png)

## 6. Every agent output is stored, with its Langfuse trace id

The last desk run: data, forecast, critic, pricing, drafter, then human approval. The `langfuse_trace_id` links each row to its trace in Langfuse.

```sql
SELECT agent, made_at, run_id, langfuse_trace_id, left(output_json, 120) AS output
FROM gpu.agent_outputs ORDER BY made_at DESC LIMIT 10;
```

![Agent outputs](07-agent-outputs.png)

## 7. Service monitoring: storage per table

![Monitoring](08-monitoring-storage.png)

## 8. Ahead of time: the shortage radar

`gpu.v_shortage_radar` compares the Timestral forecast of shortage hours per day (`hours_at_cap`, run `live_cap`) for the next 14 days with the last 30 days of real data, for the 151 live series. SQL: `data/gpu_dataset/ahead_of_time.sql`.

```sql
SELECT * FROM gpu.v_shortage_radar WHERE status != 'calm' ORDER BY rise_q90_h DESC;
```

Top row on 5 Dec 2026: `aws_eu-central-1_L4` (Frankfurt), 2.9 h of shortage per day over the last 30 days, forecast 7.6 h per day (q50) and up to 24 h per day (q90) over the next 14 days: `ALERT: shortage coming`.

![Shortage radar](09-shortage-radar.png)

## 9. The same cover priced ahead of time

`gpu.v_cover_ahead_of_time` prices one cover three ways: with the shortage rate of the last 30 days (no forecast), with the Timestral forecast (the same result as `gpu.v_premium_quote`), and with an injected scenario. **Row 3 is a simulation (full shortage), not real data.**

```sql
SELECT pricing_basis, p_shortage, failover_usd_gpu_h, severity_per_failure_usd, premium_usd
FROM gpu.v_cover_ahead_of_time(series_id = 'aws_eu-central-1_L4', n_gpus = 512, horizon_days = 14,
                               sla_threshold_hours = 7, outage_hours = 2);
```

| Pricing basis | P(shortage) | Premium |
|---|---|---|
| 1. last 30 days (no forecast) | 0.119 | $11,158 |
| 2. Timestral forecast | 0.427 | $12,763 |
| 3. injected scenario (SIMULATED): full shortage | 1.0 | $15,760 |

![Cover priced ahead of time](10-cover-ahead-of-time.png)

A desk without the forecast underprices this cover by $1,605 (−13 %) just before the shortage that Timestral sees coming.
