-- Q8. Shortage radar: where Timestral sees a GPU shortage coming in the next 14 days,
--     compared with the last 30 days of real data. Read-only on gpu.forecasts (run live_cap) and gpu.series_daily.
CREATE OR REPLACE VIEW gpu.v_shortage_radar AS
WITH (SELECT max(day) FROM gpu.series_daily) AS today
SELECT f.series_id AS series_id,
       round(a.cap_30d, 1) AS shortage_h_per_day_last_30d,
       round(avg(f.q50), 1) AS shortage_h_per_day_next_14d_q50,
       round(avg(f.q90), 1) AS shortage_h_per_day_next_14d_q90,
       round(avg(f.q90) - a.cap_30d, 1) AS rise_q90_h,
       argMax(f.target_day, f.q90) AS worst_day,
       multiIf(avg(f.q50) - a.cap_30d >= 2, 'ALERT: shortage coming',
               avg(f.q90) - a.cap_30d >= 4, 'WATCH: shortage possible',
               'calm') AS status
FROM gpu.forecasts AS f
INNER JOIN (SELECT series_id, avg(hours_at_cap) AS cap_30d FROM gpu.series_daily
            WHERE day > today - 30 GROUP BY series_id) AS a USING (series_id)
WHERE f.run_id = 'live_cap' AND f.horizon BETWEEN 1 AND 14
GROUP BY f.series_id, a.cap_30d;

-- Q9. Cover priced ahead of time: the same cover priced three ways for one series.
--     1. last 30 days: P(shortage) from the recent past (what a desk without a forecast does)
--     2. Timestral: P(shortage) forecast by Timestral (run live_cap), as in gpu.v_premium_quote
--     3. injected scenario (SIMULATED): full shortage, P(shortage) = 1. Not real data.
--     Same formula as gpu.v_premium_quote with spot_share = 0. It reads that view, does not change it.
CREATE OR REPLACE VIEW gpu.v_cover_ahead_of_time AS
WITH q AS (
    SELECT * FROM gpu.v_premium_quote(series_id = {series_id:String}, n_gpus = {n_gpus:UInt32},
        horizon_days = {horizon_days:UInt16}, sla_threshold_hours = {sla_threshold_hours:Float64},
        outage_hours = {outage_hours:Float64}, spot_share = 0)
),
past AS (
    SELECT avg(hours_at_cap) / 24 AS p FROM gpu.series_daily
    WHERE series_id = {series_id:String} AND day > (SELECT max(day) FROM gpu.series_daily) - 30
),
cases AS (
    SELECT arrayJoin([('1. last 30 days (no forecast)', (SELECT p FROM past)),
                      ('2. Timestral forecast', (SELECT p_shortage FROM q)),
                      ('3. injected scenario (SIMULATED): full shortage', 1.0)]) AS c
)
SELECT c.1 AS pricing_basis, q.series_id, q.n_gpus, q.horizon_days, q.outage_hours,
       round(c.2, 3) AS p_shortage,
       round(c.2 * q.ondemand_usd_gpu_h + (1 - c.2) * q.spot_mean_usd_gpu_h, 4) AS failover_usd_gpu_h,
       round(q.n_gpus * q.uncovered_hours_per_failure * (q.contract_usd_gpu_h + failover_usd_gpu_h), 2) AS severity_per_failure_usd,
       round(q.expected_failures * severity_per_failure_usd * (1 + q.loading) / (1 - q.broker_commission), 2) AS premium_usd
FROM cases, q
ORDER BY pricing_basis;
