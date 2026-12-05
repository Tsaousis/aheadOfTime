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
