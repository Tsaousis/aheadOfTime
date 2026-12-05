-- GPU compute hedge: showcase queries. SQL does the heavy lifting, agents call these as tools.
-- Read-only: SELECT, plus CREATE VIEW gpu.v_* (no table is changed).
-- Parameters use ClickHouse query parameters: over HTTP, send ?param_<name>=<value>
--   (for example ?param_gpu_model=NVIDIA%20H100&param_series_id=aws_us-east-1_H100).
-- "Today" = the last day in the data (2026-11-30), not now().


-- Q1. Cross-zone arbitrage now: per GPU model, cheapest vs most expensive zone (all regions) and the % saving.
--     The "same H100, N x cheaper elsewhere" headline. Caller: market analyst agent / broker agent.
--     Optional filter: param gpu_model ('' = all models).
WITH (SELECT max(hour) FROM gpu.spot_hourly) AS last_hour,
last_price AS (   -- the forward fill stops at each series' last change, so take the last price in 7 days
    SELECT gpu_model, region, az_id, instance_type,
           argMax(price_per_gpu_hour, hour) AS price, max(hour) AS seen
    FROM gpu.spot_hourly
    WHERE hour > last_hour - INTERVAL 7 DAY
      AND gpu_model != ''
      AND ({gpu_model:String} = '' OR gpu_model = {gpu_model:String})
    GROUP BY gpu_model, region, az_id, instance_type
),
zone_now AS (
    SELECT gpu_model, region, az_id,
           min(price) AS price,                        -- cheapest instance size for that GPU in that zone
           dateDiff('hour', max(seen), last_hour) AS age_hours
    FROM last_price
    GROUP BY gpu_model, region, az_id
)
SELECT gpu_model,
       count() AS zones_quoted,
       uniqExact(region) AS regions,
       argMin(concat(region, ' / ', az_id), price) AS cheapest_zone,
       round(min(price), 3) AS cheapest_usd_gpu_h,
       argMax(concat(region, ' / ', az_id), price) AS priciest_zone,
       round(max(price), 3) AS priciest_usd_gpu_h,
       round(median(price), 3) AS median_usd_gpu_h,
       round(max(price) / min(price), 2) AS max_min_ratio,
       round(100 * (1 - min(price) / max(price)), 1) AS saving_pct_vs_priciest,
       round(100 * (1 - min(price) / median(price)), 1) AS saving_pct_vs_median,
       max(age_hours) AS oldest_quote_hours
FROM zone_now
GROUP BY gpu_model
ORDER BY max_min_ratio DESC;


-- Q2. Capacity tension radar: series closest to on-demand (no spot discount left) over the last 30 days,
--     with zones withdrawn last month and today's AWS interruption bucket. Caller: risk agent.
--     spot_to_ondemand uses today's on-demand price for all history (AWS cut GPU on-demand ~2025-06),
--     so only days >= 2025-07-01 are valid. Series with no on-demand price are left out.
WITH (SELECT max(day) FROM gpu.series_daily) AS today,
tension AS (
    SELECT series_id, region, gpu_model,
           avg(spot_to_ondemand) AS avg_spot_to_od,
           max(spot_to_ondemand) AS max_spot_to_od,
           sum(hours_tension) AS hours_tension_30d,
           argMax(price_median, day) AS price_today,
           any(ondemand_per_gpu_hour) AS ondemand_gpu_h
    FROM gpu.series_daily
    WHERE day > today - 30 AND day >= '2025-07-01' AND ondemand_per_gpu_hour > 0
    GROUP BY series_id, region, gpu_model
),
avail AS (
    SELECT series_id, argMax(zones_offered, month) AS zones_offered,
           argMax(zones_withdrawn, month) AS zones_withdrawn_last_month
    FROM gpu.availability_by_gpu
    WHERE month >= toStartOfMonth(today) - INTERVAL 1 MONTH
    GROUP BY series_id
),
interrupt AS (
    SELECT s.region, g.gpu_model, max(s.interruption_bucket) AS worst_bucket,
           argMax(s.interruption_label, s.interruption_bucket) AS worst_interruption
    FROM gpu.spot_interruption_snapshot AS s INNER JOIN gpu.gpu_instances AS g USING (instance_type)
    GROUP BY s.region, g.gpu_model
)
SELECT t.series_id,
       round(t.price_today, 3) AS spot_gpu_h,
       round(t.ondemand_gpu_h, 3) AS ondemand_gpu_h,
       round(t.avg_spot_to_od, 3) AS avg_spot_to_od_30d,
       round(t.max_spot_to_od, 3) AS max_spot_to_od_30d,
       t.hours_tension_30d,
       a.zones_offered, a.zones_withdrawn_last_month,
       i.worst_interruption
FROM tension AS t
LEFT JOIN avail AS a ON a.series_id = t.series_id
LEFT JOIN interrupt AS i ON i.region = t.region AND i.gpu_model = t.gpu_model
ORDER BY t.hours_tension_30d DESC, t.avg_spot_to_od DESC, a.zones_withdrawn_last_month DESC
LIMIT 20;


-- Q3. Market volatility leaderboard: per GPU model, volatility of daily log returns of price_median
--     (30 days and 1 year) and the 1-year max/min ratio, computed over all its series. Caller: pricing agent.
WITH (SELECT max(day) FROM gpu.series_daily) AS today,
ret AS (
    SELECT gpu_model, series_id, day, price_median,
           log(price_median / lagInFrame(price_median) OVER w) AS r,
           dateDiff('day', lagInFrame(day) OVER w, day) AS gap_days
    FROM gpu.series_daily
    WHERE day > today - 366 AND price_median > 0
    WINDOW w AS (PARTITION BY series_id ORDER BY day ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)
),
per_series AS (
    SELECT gpu_model, series_id,
           stddevSampIf(r, day > today - 30 AND gap_days = 1) AS vol_30d,
           stddevSampIf(r, gap_days = 1) AS vol_1y,
           max(price_median) / min(price_median) AS max_min_1y,
           argMax(price_median, day) AS price_today
    FROM ret
    GROUP BY gpu_model, series_id
)
SELECT gpu_model,
       count() AS n_series,
       round(100 * median(vol_30d), 2) AS daily_vol_30d_pct,
       round(100 * median(vol_1y), 2) AS daily_vol_1y_pct,
       round(100 * median(vol_1y) * sqrt(365), 1) AS annualized_vol_1y_pct,
       round(median(max_min_1y), 2) AS median_max_min_1y,
       round(max(max_min_1y), 2) AS worst_max_min_1y,
       argMax(series_id, max_min_1y) AS worst_series,
       round(median(price_today), 3) AS median_price_today
FROM per_series
GROUP BY gpu_model
ORDER BY annualized_vol_1y_pct DESC;


-- Q4. Forecast lookup: latest stored forecast (any model, live first, then backtest) for one series,
--     q10/q50/q90 per day, next to on-demand and 1y/3y commitment per GPU-hour (the hedge strike).
--     Caller: advisor agent (Mistral Large). Param: series_id.
WITH latest AS (
    SELECT run_id, model, model_size, cutoff, max(made_at) AS made_at
    FROM gpu.forecasts
    WHERE series_id = {series_id:String}
    GROUP BY run_id, model, model_size, cutoff, is_backtest
    ORDER BY is_backtest ASC, (run_id = 'live') DESC, startsWith(model, 'naive') ASC, cutoff DESC, made_at DESC
    LIMIT 1
),
meta AS (
    SELECT any(region) AS region, any(gpu_model) AS gpu_model, argMax(price_median, day) AS last_price,
           max(day) AS last_day
    FROM gpu.series_daily WHERE series_id = {series_id:String}
),
strike AS (
    SELECT median(c.ondemand / g.gpu_count) AS ondemand_gpu_h,
           median(c.commit_1y_noupfront / g.gpu_count) AS commit_1y_gpu_h,
           median(c.commit_3y_noupfront / g.gpu_count) AS commit_3y_gpu_h
    FROM gpu.aws_contract_prices AS c INNER JOIN gpu.gpu_instances AS g USING (instance_type)
    WHERE g.gpu_count > 0
      AND c.region = (SELECT region FROM meta) AND g.gpu_model = (SELECT gpu_model FROM meta)
)
SELECT f.series_id, f.run_id, f.model, f.model_size, f.cutoff, f.made_at, f.target_day, f.horizon,
       round(f.q10, 3) AS q10, round(f.q50, 3) AS q50, round(f.q90, 3) AS q90,
       round(f.q90 - f.q10, 3) AS band_q10_q90,
       round((SELECT last_price FROM meta), 3) AS last_actual,
       round((SELECT ondemand_gpu_h FROM strike), 3) AS ondemand_gpu_h,
       round((SELECT commit_1y_gpu_h FROM strike), 3) AS commit_1y_gpu_h,
       round((SELECT commit_3y_gpu_h FROM strike), 3) AS commit_3y_gpu_h,
       f.q90 > (SELECT commit_1y_gpu_h FROM strike) AS q90_above_1y_strike
FROM gpu.forecasts AS f
WHERE f.series_id = {series_id:String}
  AND (f.run_id, f.model, f.model_size, f.cutoff) IN (SELECT run_id, model, model_size, cutoff FROM latest)
  AND f.horizon BETWEEN 1 AND 28
ORDER BY f.target_day;


-- Q5. Premium calculator v2 (parameterized view). Caller: advisor agent / quote API.
-- Premium v2 (team decisions 2026-12-05: A1=b, A2 mean + q90, B1 shortage target, B2 spike cover optional).
-- premium = (expected failures x severity + optional spike payout) x (1 + loading) / (1 - broker commission)
-- severity per failure = n_gpus x uncovered hours x (contract price paid for nothing + failover price)
-- failover price = P(shortage) x on-demand + (1 - P(shortage)) x mean forecast spot price
--   P(shortage) = forecast hours_at_cap / 24 (run 'live_cap'), else the last 30 days.
-- Stressed (about 1 in 10) loss: Poisson p90 failure count, q90 spot price, q95 shortage (bimodal target).
-- P(shortage) has a floor at its long-run rate since 2025-06-01. Outages >= SLA threshold pay 0 (the operator refunds them).
-- Spike cover (optional): spot_share = 0 turns it off.
CREATE OR REPLACE VIEW gpu.v_premium_quote AS
WITH
    (SELECT value / 1000 FROM gpu.outage_priors
     WHERE source = 'llama3_meta_2024' AND metric = 'interruptions_per_1000_gpu_days') AS rate_per_gpu_day,
    ifNull((SELECT argMax(price_median, day) FROM gpu.series_daily WHERE series_id = {series_id:String}), 0) AS price_today,
    price_today * 1.10 AS spike_strike,
    ifNull((SELECT max(day) FROM gpu.series_daily WHERE series_id = {series_id:String}), toDate(0)) AS last_day_s,
    [0.03, 0.045, 0.1, 0.2, 0.25, 0.2, 0.1, 0.045, 0.03] AS w,   -- trapezoid weights of q01..q99 (sum = 1)
    0.25 AS loading,
    0.05 AS broker_commission,
hist AS (
    SELECT max(day) AS last_day,
           argMaxIf(ondemand_per_gpu_hour, day, ondemand_per_gpu_hour IS NOT NULL) AS ondemand_today,
           avgIf(price_median, day > last_day_s - 30) AS mean_30d,
           maxIf(price_median, day > last_day_s - 30) AS max_30d,
           avgIf(ifNull(hours_at_cap, 0), day > last_day_s - 30) / 24 AS p_short_30d,
           avgIf(hours_at_cap, day >= toDate('2025-06-01') AND hours_at_cap IS NOT NULL) / 24 AS p_short_base,  -- long-run rate
           avgIf(greatest(price_median - spike_strike, 0), day > last_day_s - 30) AS call_30d,
           any(region) AS region, any(gpu_model) AS gpu_model
    FROM gpu.series_daily
    WHERE series_id = {series_id:String}
),
contract AS (
    SELECT median(c.commit_1y_noupfront / g.gpu_count) AS contract_usd_gpu_h
    FROM gpu.aws_contract_prices AS c INNER JOIN gpu.gpu_instances AS g USING (instance_type)
    WHERE g.gpu_count > 0 AND c.commit_1y_noupfront > 0
      AND c.region = (SELECT region FROM hist) AND g.gpu_model = (SELECT gpu_model FROM hist)
),
fc AS (   -- price forecast: the freshest non-backtest timestral run (price_source shows which)
    SELECT count() AS n_days,
           avg(arraySum(arrayMap((q, x) -> q * x, [q01, q05, q10, q25, q50, q75, q90, q95, q99], w))) AS mean_price,
           avg(q90) AS q90_price,
           avg(arraySum(arrayMap((q, x) -> x * greatest(q - spike_strike, 0), [q01, q05, q10, q25, q50, q75, q90, q95, q99], w))) AS call_mean,
           avg(greatest(q90 - spike_strike, 0)) AS call_p90,
           any(run_id) AS fc_run, any(cutoff) AS fc_cutoff
    FROM gpu.forecasts
    WHERE series_id = {series_id:String} AND horizon BETWEEN 1 AND {horizon_days:UInt16}
      AND (run_id, cutoff) IN (
          SELECT run_id, cutoff FROM gpu.forecasts
          WHERE series_id = {series_id:String} AND model = 'timestral'
          ORDER BY is_backtest ASC, cutoff DESC, made_at DESC LIMIT 1)   -- freshest live forecast wins (backend be_desk or live)
),
fcap AS (  -- shortage forecast: run 'live_cap' (hours_at_cap, 0-24 h per day)
    SELECT count() AS n_days,
           avg(arraySum(arrayMap((q, x) -> q * x, [q01, q05, q10, q25, q50, q75, q90, q95, q99], w))) / 24 AS p_short,
           avg(q95) / 24 AS p_short_q95   -- hours_at_cap is bimodal (0 or 24 h): q90 is near 0, use q95
    FROM gpu.forecasts
    WHERE series_id = {series_id:String} AND run_id = 'live_cap' AND horizon BETWEEN 1 AND {horizon_days:UInt16}
),
base AS (
    SELECT {series_id:String} AS series_id, {n_gpus:UInt32} AS n_gpus, {horizon_days:UInt16} AS horizon_days,
           {sla_threshold_hours:Float64} AS sla_threshold_hours, {outage_hours:Float64} AS outage_hours,
           {spot_share:Float64} AS spot_share,
           h.last_day, price_today, h.ondemand_today,
           ifNull(k.contract_usd_gpu_h, h.ondemand_today) AS contract_usd_gpu_h,
           f.n_days > 0 AS has_price_fc, p.n_days > 0 AS has_cap_fc,
           if(has_price_fc, concat(f.fc_run, ' @ ', toString(f.fc_cutoff)), 'history_30d') AS price_source,
           if(has_cap_fc, 'live_cap', 'history_30d') AS shortage_source,
           if(has_price_fc, f.mean_price, h.mean_30d) AS spot_mean_usd_gpu_h,
           if(has_price_fc, f.q90_price, h.max_30d) AS spot_q90_usd_gpu_h,
           -- floor at the long-run base rate: a calm last month must not erase a regime that comes back
           least(1, greatest(ifNull(h.p_short_base, 0), if(has_cap_fc, p.p_short, h.p_short_30d))) AS p_shortage,
           least(1, greatest(p_shortage, if(has_cap_fc, p.p_short_q95, p_shortage))) AS p_shortage_p90,
           if(has_price_fc, f.call_mean, h.call_30d) AS spike_mean_usd_gpu_h,
           if(has_price_fc, f.call_p90, greatest(h.max_30d - spike_strike, 0)) AS spike_p90_usd_gpu_h
    FROM hist AS h CROSS JOIN contract AS k CROSS JOIN fc AS f CROSS JOIN fcap AS p
)
SELECT series_id, n_gpus, horizon_days, sla_threshold_hours, outage_hours, spot_share,
       last_day, round(price_today, 4) AS price_today_gpu_h, price_source, shortage_source,
       round(contract_usd_gpu_h, 4) AS contract_usd_gpu_h,
       round(ondemand_today, 4) AS ondemand_usd_gpu_h,
       round(spot_mean_usd_gpu_h, 4) AS spot_mean_usd_gpu_h,
       round(p_shortage, 4) AS p_shortage,
       round(p_shortage * ondemand_today + (1 - p_shortage) * spot_mean_usd_gpu_h, 4) AS failover_usd_gpu_h,
       rate_per_gpu_day,
       round(rate_per_gpu_day * n_gpus * horizon_days, 3) AS expected_failures,
       if(outage_hours < sla_threshold_hours, outage_hours, 0) AS uncovered_hours_per_failure,  -- operator refunds outages >= threshold
       -- one failed GPU stalls the whole synchronous job: the loss counts all n_gpus
       round(n_gpus * uncovered_hours_per_failure * contract_usd_gpu_h, 2) AS lost_compute_per_failure_usd,
       round(n_gpus * uncovered_hours_per_failure * failover_usd_gpu_h, 2) AS failover_per_failure_usd,
       round(lost_compute_per_failure_usd + failover_per_failure_usd, 2) AS severity_per_failure_usd,
       round(expected_failures * severity_per_failure_usd, 2) AS outage_expected_loss_usd,
       round(spike_mean_usd_gpu_h * n_gpus * 24 * horizon_days * spot_share, 2) AS spike_expected_loss_usd,
       round(outage_expected_loss_usd + spike_expected_loss_usd, 2) AS expected_loss_usd,
       loading, broker_commission,
       round(expected_loss_usd * (1 + loading) / (1 - broker_commission), 2) AS premium_usd,
       round(premium_usd * broker_commission, 2) AS broker_fee_usd,
       round(premium_usd / (n_gpus * 24 * horizon_days), 4) AS premium_usd_gpu_h,
       round(100 * premium_usd / (price_today * n_gpus * 24 * horizon_days), 2) AS premium_pct_of_spot_spend,
       premium_pct_of_spot_spend AS premium_pct_of_spend,   -- v1 name, kept for the backend
       ceil(expected_failures + 1.2816 * sqrt(expected_failures)) AS failures_p90,
       round(failures_p90 * n_gpus * uncovered_hours_per_failure
             * (contract_usd_gpu_h + p_shortage_p90 * ondemand_today + (1 - p_shortage_p90) * spot_q90_usd_gpu_h)
             + spike_p90_usd_gpu_h * n_gpus * 24 * horizon_days * spot_share, 2) AS stressed_loss_p90_usd
FROM base;


-- Q6. Backtest leaderboard: every model in gpu.forecasts, scored in SQL against actuals. Caller: judge/eval agent.
SELECT run_id, model, model_size, split,
       sum(n) AS n_forecasts,
       round(sum(mae * n) / sum(n), 4) AS mae,
       round(100 * sum(mape * n) / sum(n), 2) AS mape_pct,
       round(100 * sum(coverage_q10_q90 * n) / sum(n), 1) AS coverage_q10_q90_pct,   -- target 80 %
       round(sum(avg_band_width * n) / sum(n), 4) AS avg_band_width,
       groupArray((horizon_bucket, round(mape, 4))) AS mape_by_horizon
FROM gpu.backtest_scores
GROUP BY run_id, model, model_size, split
ORDER BY split, mape_pct;


-- Q7. Scale: hourly cross-zone dispersion per GPU model per month, over all 58.5 M hourly rows
--     (2661 zone-level series). Caller: market analyst agent; also the "at scale" slide.
--     Measured 2026-12-05: 58,510,522 rows read, 819 MB, 1.1-1.3 s, 574 result rows.
--     Note: max/min here is over every instance size, so it is wider than Q1 (cheapest size per zone).
WITH per_hour AS (
    SELECT gpu_model, hour,
           max(price_per_gpu_hour) / nullIf(min(price_per_gpu_hour), 0) AS dispersion,
           count() AS n_series                  -- one row per live zone-level series per hour
    FROM gpu.spot_hourly
    WHERE gpu_model != '' AND in_source_gap = 0
    GROUP BY gpu_model, hour
)
SELECT gpu_model, toStartOfMonth(hour) AS month,
       round(avg(dispersion), 2) AS avg_hourly_max_min,
       round(quantile(0.95)(dispersion), 2) AS p95_hourly_max_min,
       max(n_series) AS max_series_live
FROM per_hour
GROUP BY gpu_model, month
ORDER BY gpu_model, month;
