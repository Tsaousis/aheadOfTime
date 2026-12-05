-- GPU compute hedge: ClickHouse schema.
-- Layer 1: price time series (Timestral). Layer 2: operators and contracts. Layer 3: risk and SLA.

CREATE DATABASE IF NOT EXISTS gpu;

-- Layer 1: raw AWS spot price changes, GPU instances only, Linux only.
-- Source: Zenodo "AWS Spot Price History" (record 24708457), 2022 to 2026-11.
CREATE TABLE IF NOT EXISTS gpu.spot_raw
(
    az_id         LowCardinality(String),
    region        LowCardinality(String),
    instance_type LowCardinality(String),
    price         Float64,              -- USD per instance-hour
    ts            DateTime('UTC'),
    source_file   LowCardinality(String)
)
ENGINE = ReplacingMergeTree
ORDER BY (instance_type, az_id, ts);

-- Reference: instance type to GPU model and count (source: instances.vantage.sh).
CREATE TABLE IF NOT EXISTS gpu.gpu_instances
(
    instance_type String, family LowCardinality(String), gpu_model LowCardinality(String),
    gpu_count Float32, gpu_memory_gb Float32  -- fractional GPUs exist (g6f)
   , vcpu UInt16, memory_gb Float32
)
ENGINE = MergeTree ORDER BY instance_type;

-- Reference: AZ id prefix to region name.
CREATE TABLE IF NOT EXISTS gpu.region_codes (region_code String, region String)
ENGINE = MergeTree ORDER BY region_code;

-- Layer 2: AWS contract prices today (the "strike" of a hedge). Source: instances.vantage.sh.
CREATE TABLE IF NOT EXISTS gpu.aws_contract_prices
(
    instance_type LowCardinality(String), region LowCardinality(String),
    ondemand Float64, commit_1y_noupfront Nullable(Float64), commit_3y_noupfront Nullable(Float64)
)
ENGINE = MergeTree ORDER BY (instance_type, region);

-- Layer 2: neo-cloud market per GPU model, weekly, with reservation terms (term structure).
-- Source: getdeploying.com/dataset/gpu-prices (CC BY 4.0), from 2026-08.
CREATE TABLE IF NOT EXISTS gpu.neocloud_weekly
(
    gpu_slug LowCardinality(String), date Date, billing_type LowCardinality(String),
    reservation_months Nullable(UInt16), min_price Float64, max_price Float64, median_price Float64,
    provider_median_price Float64, provider_count UInt32, offering_count UInt32
)
ENGINE = MergeTree ORDER BY (gpu_slug, billing_type, date);

-- Layer 3: interruption risk snapshot today. Source: AWS Spot Instance Advisor.
CREATE TABLE IF NOT EXISTS gpu.spot_interruption_snapshot
(
    region LowCardinality(String), instance_type LowCardinality(String),
    savings_vs_ondemand_pct UInt8, interruption_bucket UInt8, interruption_label String
)
ENGINE = MergeTree ORDER BY (instance_type, region);

-- Layer 3: SLA rules, entered by hand. The 7 h threshold is the product hypothesis.
CREATE TABLE IF NOT EXISTS gpu.sla_rules
(
    provider LowCardinality(String), rule String, value Float64, unit String, source String
)
ENGINE = MergeTree ORDER BY (provider, rule);

-- Timestral input: one regular hourly grid per series, last known price carried forward.
-- series_id = aws_<region>_<az_id>_<instance_type>. price_per_gpu_hour allows comparison across GPU models.
CREATE TABLE IF NOT EXISTS gpu.spot_hourly
(
    series_id          String,
    region             LowCardinality(String),
    az_id              LowCardinality(String),
    instance_type      LowCardinality(String),
    gpu_model          LowCardinality(String),
    hour               DateTime('UTC'),
    price              Float64,
    price_per_gpu_hour Float64,
    n_updates          UInt32,              -- 0 = carried forward (no change in this hour)
    in_source_gap      UInt8                -- 1 = 2026-03..06, missing in the source: do not train or score on it
)
ENGINE = MergeTree
ORDER BY (series_id, hour);
