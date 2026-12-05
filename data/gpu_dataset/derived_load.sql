-- Fill the derived tables. Run after derived.sql.

TRUNCATE TABLE gpu.series_daily;

INSERT INTO gpu.series_daily
WITH od AS (
    SELECT c.region, g.gpu_model, median(c.ondemand / g.gpu_count) AS od
    FROM gpu.aws_contract_prices AS c INNER JOIN gpu.gpu_instances AS g USING (instance_type)
    WHERE g.gpu_count > 0
    GROUP BY c.region, g.gpu_model
),
hourly AS (
    SELECT region, gpu_model, hour,
           median(price_per_gpu_hour) AS p_med, min(price_per_gpu_hour) AS p_min, max(price_per_gpu_hour) AS p_max,
           sum(n_updates) AS upd
    FROM gpu.spot_hourly
    WHERE gpu_model != '' AND in_source_gap = 0
    GROUP BY region, gpu_model, hour
)
SELECT concat('aws_', h.region, '_', replaceAll(h.gpu_model, 'NVIDIA ', '')) AS series_id,
       h.region, h.gpu_model, toDate(h.hour) AS day,
       median(h.p_med) AS price_median,
       min(h.p_min) AS price_min_zone,
       max(h.p_max) AS price_max_zone,
       max(h.p_max) / nullIf(min(h.p_min), 0) AS dispersion_ratio,
       any(o.od) AS ondemand_per_gpu_hour,
       median(h.p_med) / nullIf(any(o.od), 0) AS spot_to_ondemand,
       toUInt8(countIf(h.p_med >= 0.8 * o.od)) AS hours_tension,
       toUInt32(sum(h.upd)) AS n_updates
FROM hourly AS h
LEFT JOIN od AS o ON o.region = h.region AND o.gpu_model = h.gpu_model
GROUP BY h.region, h.gpu_model, day;

TRUNCATE TABLE gpu.outage_priors;
INSERT INTO gpu.outage_priors VALUES
('llama3_meta_2024', 'cluster_gpus', 16384, 'H100 GPUs', 'https://arxiv.org/pdf/2407.21783'),
('llama3_meta_2024', 'period', 54, 'days', 'https://arxiv.org/pdf/2407.21783'),
('llama3_meta_2024', 'unexpected_interruptions', 419, 'count', 'https://arxiv.org/pdf/2407.21783'),
('llama3_meta_2024', 'interruptions_per_1000_gpu_days', 419 / (16384 * 54) * 1000, 'rate', 'https://arxiv.org/pdf/2407.21783'),
('llama3_meta_2024', 'share_faulty_gpu', 0.301, 'fraction of unexpected', 'https://arxiv.org/pdf/2407.21783'),
('llama3_meta_2024', 'share_hbm3', 0.172, 'fraction of unexpected', 'https://arxiv.org/pdf/2407.21783'),
('llama3_meta_2024', 'share_hardware', 0.78, 'fraction of unexpected', 'https://arxiv.org/pdf/2407.21783');

TRUNCATE TABLE gpu.backtest_cutoffs;
INSERT INTO gpu.backtest_cutoffs
SELECT toDate('2025-01-05') + 14 * number AS cutoff, 'history' FROM numbers(28) WHERE cutoff + 28 < toDate('2026-03-01');
INSERT INTO gpu.backtest_cutoffs
SELECT toDate('2026-11-02') - 14 * number AS cutoff, if(number = 0, 'holdout', 'recent')
FROM numbers(7) WHERE cutoff >= toDate('2026-07-31');

-- Naive baseline (last value, no band) for every cutoff and horizon 1..28: the bar Timestral must beat.
ALTER TABLE gpu.forecasts DELETE WHERE model = 'naive_last';
INSERT INTO gpu.forecasts (run_id, series_id, model, model_size, cutoff, target_day, horizon,
                           q01, q05, q10, q25, q50, q75, q90, q95, q99, is_backtest)
SELECT 'baseline', s.series_id, 'naive_last', '', c.cutoff, c.cutoff + h AS target_day, h,
       s.price_median, s.price_median, s.price_median, s.price_median, s.price_median,
       s.price_median, s.price_median, s.price_median, s.price_median, 1
FROM gpu.series_daily AS s
INNER JOIN gpu.backtest_cutoffs AS c ON s.day = c.cutoff
ARRAY JOIN range(1, 29) AS h;
