CREATE TABLE IF NOT EXISTS gpu_prices
(
    series_id          String,
    ts                 DateTime,
    provider           LowCardinality(String),
    region             LowCardinality(String),
    datacenter         String,
    gpu_model          LowCardinality(String),
    gpu_count          UInt8,
    instance_type      String,
    price_type         LowCardinality(String),
    price_per_gpu_hour Float64,
    instance_price     Float64,
    offers             UInt32 DEFAULT 1,
    reliability        Nullable(Float64),
    source             LowCardinality(String),
    ingested_at        DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(ingested_at)
ORDER BY (series_id, instance_type, ts);

CREATE TABLE IF NOT EXISTS gpu_forward_curve
(
    date        Date,
    gpu_model   LowCardinality(String),
    rate_type   LowCardinality(String),
    tenor_month UInt8,
    rate        Float64,
    source      LowCardinality(String)
)
ENGINE = ReplacingMergeTree
ORDER BY (gpu_model, rate_type, date, tenor_month);

CREATE TABLE IF NOT EXISTS spot_risk
(
    date                 Date,
    provider             LowCardinality(String),
    region               LowCardinality(String),
    instance_type        String,
    gpu_model            LowCardinality(String),
    interruption_bucket  LowCardinality(String),
    interruption_max_pct UInt8,
    savings_vs_on_demand_pct UInt8,
    source               LowCardinality(String)
)
ENGINE = ReplacingMergeTree
ORDER BY (provider, region, instance_type, date);

CREATE TABLE IF NOT EXISTS provider_incidents
(
    provider     LowCardinality(String),
    incident_id  String,
    name         String,
    impact       LowCardinality(String),
    created_at   DateTime,
    resolved_at  Nullable(DateTime),
    duration_h   Nullable(Float64),
    components   Array(String),
    source       LowCardinality(String)
)
ENGINE = ReplacingMergeTree
ORDER BY (provider, incident_id);

CREATE TABLE IF NOT EXISTS timestral_forecasts
(
    series_id    String,
    created_at   DateTime DEFAULT now(),
    horizon_days UInt16,
    q10          Float64,
    q50          Float64,
    q90          Float64,
    model        LowCardinality(String) DEFAULT 'timestral'
)
ENGINE = ReplacingMergeTree(created_at)
ORDER BY (series_id, horizon_days);
