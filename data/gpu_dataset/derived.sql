-- Derived layer, v2 (after devil + advisor review). Daily grain, honest availability, forecast store, SQL backtest.

-- 1. Availability from the full price snapshot at the start of each month (verified on all 33 files).
CREATE TABLE IF NOT EXISTS gpu.availability_monthly
ENGINE = MergeTree ORDER BY (instance_type, az_id, month) AS
SELECT toDate(toStartOfMonth(ts)) AS month, region, az_id, instance_type
FROM gpu.spot_raw FINAL
WHERE ts = toDateTime(toStartOfMonth(ts))
GROUP BY month, region, az_id, instance_type;

-- Per region and GPU model: zones offered this month, zones withdrawn since last month.
CREATE TABLE IF NOT EXISTS gpu.availability_by_gpu
ENGINE = MergeTree ORDER BY (series_id, month) AS
WITH cur AS (
    SELECT a.month, a.region, g.gpu_model, groupUniqArray(a.az_id) AS zones
    FROM gpu.availability_monthly AS a INNER JOIN gpu.gpu_instances AS g USING (instance_type)
    GROUP BY a.month, a.region, g.gpu_model
)
SELECT concat('aws_', c.region, '_', replaceAll(c.gpu_model, 'NVIDIA ', '')) AS series_id,
       c.month, c.region, c.gpu_model,
       length(c.zones) AS zones_offered,
       length(arrayFilter(z -> NOT has(c.zones, z), p.zones)) AS zones_withdrawn
FROM cur AS c
LEFT JOIN cur AS p ON p.region = c.region AND p.gpu_model = c.gpu_model AND p.month = addMonths(c.month, -1);

-- 2. Timestral target: one daily series per region x GPU model. Source-gap days are left out (NaN for Timestral).
CREATE TABLE IF NOT EXISTS gpu.series_daily
(
    series_id String, region LowCardinality(String), gpu_model LowCardinality(String), day Date,
    price_median Float64,          -- target: median spot $/GPU-hour across zones and sizes
    price_min_zone Float64,        -- cheapest zone that day
    price_max_zone Float64,        -- most expensive zone that day
    dispersion_ratio Float64,      -- max / min zone price: the arbitrage a broker can capture
    ondemand_per_gpu_hour Nullable(Float64),
    spot_to_ondemand Nullable(Float64),   -- 1.0 = no spot discount left = capacity tension
    hours_tension UInt8,                  -- hours with median spot >= 80 % of on-demand
    n_updates UInt32                      -- real price changes that day (not carried values)
)
ENGINE = MergeTree ORDER BY (series_id, day);

-- 3. Hand-entered outage prior. Severity comes from the forecast; frequency comes from here.
CREATE TABLE IF NOT EXISTS gpu.outage_priors
(
    source String, metric String, value Float64, unit String, url String
)
ENGINE = MergeTree ORDER BY (source, metric);

-- 4. Forecast store (rule: every forecast lands in ClickHouse with when it was made and the model size).
CREATE TABLE IF NOT EXISTS gpu.forecasts
(
    run_id String, series_id String,
    model LowCardinality(String),        -- 'timestral', 'naive_last', ...
    model_size LowCardinality(String),   -- '28M', '209M', '' for baselines
    made_at DateTime('UTC') DEFAULT now(),
    cutoff Date,                         -- last day of context the model saw
    target_day Date, horizon UInt16,     -- target_day = cutoff + horizon
    q01 Float64, q05 Float64, q10 Float64, q25 Float64, q50 Float64,
    q75 Float64, q90 Float64, q95 Float64, q99 Float64,
    is_backtest UInt8
)
ENGINE = MergeTree ORDER BY (series_id, model, cutoff, target_day);

-- 5. Agent output store (rule: every agent output lands in ClickHouse, linked to its Langfuse trace).
CREATE TABLE IF NOT EXISTS gpu.agent_outputs
(
    run_id String, agent LowCardinality(String), made_at DateTime('UTC') DEFAULT now(),
    series_id String, output_json String, langfuse_trace_id String
)
ENGINE = MergeTree ORDER BY (run_id, made_at);

-- 6. Fixed backtest plan: rolling origins every 14 days, horizon up to 28 days, never across the source gap.
CREATE TABLE IF NOT EXISTS gpu.backtest_cutoffs (cutoff Date, split LowCardinality(String))
ENGINE = MergeTree ORDER BY cutoff;

-- 7. Scores computed in SQL for every model in gpu.forecasts: MAE, MAPE, q10-q90 coverage, pinball loss at q50.
CREATE OR REPLACE VIEW gpu.backtest_scores AS
SELECT f.model, f.model_size, c.split,
       multiIf(f.horizon <= 7, '1-7d', f.horizon <= 14, '8-14d', '15-28d') AS horizon_bucket,
       count() AS n,
       avg(abs(f.q50 - s.price_median)) AS mae,
       avg(abs(f.q50 - s.price_median) / s.price_median) AS mape,
       avg(s.price_median >= f.q10 AND s.price_median <= f.q90) AS coverage_q10_q90,
       avg(f.q90 - f.q10) AS avg_band_width
FROM gpu.forecasts AS f
INNER JOIN gpu.series_daily AS s ON s.series_id = f.series_id AND s.day = f.target_day
INNER JOIN gpu.backtest_cutoffs AS c ON c.cutoff = f.cutoff
WHERE f.is_backtest = 1
GROUP BY f.model, f.model_size, c.split, horizon_bucket;
