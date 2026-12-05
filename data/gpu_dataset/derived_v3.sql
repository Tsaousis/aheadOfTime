-- Step 3 fixes after devil review 2 + advisor.
-- (a) dispersion = p90/p10 across zones (max/min was cap vs floor). (b) hours_at_cap = shortage signal (spot capped at on-demand).
-- (c) on-demand ratios NULL before the AWS GPU price cut of 2025-06-01 for H100/H200/A100 (today's on-demand price is not valid before).
-- (d) backtest_scores by run_id with pinball loss; per-series scores. (e) naive band from empirical residuals (fair baseline).

DROP TABLE IF EXISTS gpu.series_daily_v3;

CREATE TABLE gpu.series_daily_v3
(
    series_id String, region LowCardinality(String), gpu_model LowCardinality(String), day Date,
    price_median Float64,                 -- target: median spot $/GPU-hour across zones and sizes
    price_min_zone Float64, price_max_zone Float64,   -- kept for compatibility (min can be the 10 % floor)
    price_p10_zone Float64, price_p90_zone Float64,
    dispersion_ratio Float64,             -- p90 / p10 zone price: the spread a broker can capture
    ondemand_per_gpu_hour Nullable(Float64),
    spot_to_ondemand Nullable(Float64),   -- NULL before 2025-06-01 for H100/H200/A100
    hours_tension Nullable(UInt8),        -- hours with median spot >= 80 % of on-demand
    hours_at_cap Nullable(UInt8),         -- hours where some zone is at the on-demand cap: no spot capacity left
    n_updates UInt32
)
ENGINE = MergeTree ORDER BY (series_id, day);

INSERT INTO gpu.series_daily_v3
WITH od AS (
    SELECT c.region, g.gpu_model, median(c.ondemand / g.gpu_count) AS od
    FROM gpu.aws_contract_prices AS c INNER JOIN gpu.gpu_instances AS g USING (instance_type)
    WHERE g.gpu_count > 0
    GROUP BY c.region, g.gpu_model
),
hourly AS (
    SELECT h.region, h.gpu_model, h.hour,
           median(h.price_per_gpu_hour) AS p_med,
           min(h.price_per_gpu_hour) AS p_min, max(h.price_per_gpu_hour) AS p_max,
           quantile(0.1)(h.price_per_gpu_hour) AS p10,
           quantile(0.9)(h.price_per_gpu_hour) AS p90,
           max(c.ondemand > 0 AND h.price >= 0.99 * c.ondemand) AS at_cap,  -- guard: an unmatched join gives 0
           sum(h.n_updates) AS upd
    FROM gpu.spot_hourly AS h
    LEFT JOIN gpu.aws_contract_prices AS c ON c.instance_type = h.instance_type AND c.region = h.region
    WHERE h.gpu_model != '' AND h.in_source_gap = 0
    GROUP BY h.region, h.gpu_model, h.hour
)
SELECT concat('aws_', x.region, '_', replaceAll(x.gpu_model, 'NVIDIA ', '')) AS series_id,
       x.region, x.gpu_model, toDate(x.hour) AS day,
       median(x.p_med), min(x.p_min), max(x.p_max), median(x.p10), median(x.p90),
       median(x.p90) / nullIf(median(x.p10), 0),
       nullIf(any(o.od), 0),
       if(stale, NULL, median(x.p_med) / nullIf(any(o.od), 0)),
       if(stale, NULL, toUInt8(countIf(o.od > 0 AND x.p_med >= 0.8 * o.od))),
       if(stale, NULL, toUInt8(countIf(x.at_cap))),
       toUInt32(sum(x.upd))
FROM hourly AS x
LEFT JOIN od AS o ON o.region = x.region AND o.gpu_model = x.gpu_model
GROUP BY x.region, x.gpu_model, day,
         (toDate(x.hour) < toDate('2025-06-01') AND x.gpu_model IN ('NVIDIA H100', 'NVIDIA H200', 'NVIDIA A100')) AS stale;

EXCHANGE TABLES gpu.series_daily AND gpu.series_daily_v3;

DROP TABLE gpu.series_daily_v3;

-- Fair naive baseline: last value x empirical quantiles of actual/last, learned on the history split only.
-- Scored on recent and holdout only (no leakage).
ALTER TABLE gpu.forecasts DELETE WHERE model = 'naive_empirical';

INSERT INTO gpu.forecasts (run_id, series_id, model, model_size, cutoff, target_day, horizon,
                           q01, q05, q10, q25, q50, q75, q90, q95, q99, is_backtest)
WITH ratios AS (
    SELECT f.horizon AS h,
           quantiles(0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99)(s.price_median / f.q50) AS q
    FROM gpu.forecasts AS f
    INNER JOIN gpu.series_daily AS s ON s.series_id = f.series_id AND s.day = f.target_day
    INNER JOIN gpu.backtest_cutoffs AS c ON c.cutoff = f.cutoff
    WHERE f.model = 'naive_last' AND c.split = 'history'
    GROUP BY h
)
SELECT 'baseline', s.series_id, 'naive_empirical', '', c.cutoff, c.cutoff + r.h, r.h,
       s.price_median * r.q[1], s.price_median * r.q[2], s.price_median * r.q[3], s.price_median * r.q[4],
       s.price_median * r.q[5], s.price_median * r.q[6], s.price_median * r.q[7], s.price_median * r.q[8],
       s.price_median * r.q[9], 1
FROM gpu.series_daily AS s
INNER JOIN gpu.backtest_cutoffs AS c ON s.day = c.cutoff
CROSS JOIN ratios AS r
WHERE c.split IN ('recent', 'holdout');

-- Scores per run and model. pinball = mean quantile loss over the 9 stored quantiles (lower is better).
CREATE OR REPLACE VIEW gpu.backtest_scores AS
SELECT f.run_id, f.model, f.model_size, c.split,
       multiIf(f.horizon <= 7, '1-7d', f.horizon <= 14, '8-14d', '15-28d') AS horizon_bucket,
       count() AS n,
       avg(abs(f.q50 - s.price_median)) AS mae,
       avg(abs(f.q50 - s.price_median) / s.price_median) AS mape,
       avg(s.price_median >= f.q10 AND s.price_median <= f.q90) AS coverage_q10_q90,
       avg(f.q90 - f.q10) AS avg_band_width,
       avg(arraySum(arrayMap((q, l) -> if(s.price_median >= q, l * (s.price_median - q), (1 - l) * (q - s.price_median)),
               [f.q01, f.q05, f.q10, f.q25, f.q50, f.q75, f.q90, f.q95, f.q99],
               [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99])) / 9) AS pinball
FROM gpu.forecasts AS f
INNER JOIN gpu.series_daily AS s ON s.series_id = f.series_id AND s.day = f.target_day
INNER JOIN gpu.backtest_cutoffs AS c ON c.cutoff = f.cutoff
WHERE f.is_backtest = 1
GROUP BY f.run_id, f.model, f.model_size, c.split, horizon_bucket;

-- Per-series scores: where the model wins and where it misses.
CREATE OR REPLACE VIEW gpu.backtest_scores_by_series AS
SELECT f.run_id AS run_id, f.model AS model, f.series_id AS series_id, c.split AS split, count() AS n,
       avg(abs(f.q50 - s.price_median) / s.price_median) AS mape,
       avg(s.price_median >= f.q10 AND s.price_median <= f.q90) AS coverage_q10_q90
FROM gpu.forecasts AS f
INNER JOIN gpu.series_daily AS s ON s.series_id = f.series_id AND s.day = f.target_day
INNER JOIN gpu.backtest_cutoffs AS c ON c.cutoff = f.cutoff
WHERE f.is_backtest = 1
GROUP BY f.run_id, f.model, f.series_id, c.split;
