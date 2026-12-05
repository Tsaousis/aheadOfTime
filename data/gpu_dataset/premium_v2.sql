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
FROM base
