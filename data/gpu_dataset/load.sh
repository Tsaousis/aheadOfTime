#!/usr/bin/env bash
# Load all layers into ClickHouse Cloud. The server downloads Zenodo itself.
# Usage: CH_HOST=xxx.clickhouse.cloud CH_PASSWORD=... ./load.sh [schema|dims|spot|hourly|all]
set -euo pipefail
cd "$(dirname "$0")"
: "${CH_HOST:?set CH_HOST}" "${CH_PASSWORD:?set CH_PASSWORD}"
CH_USER="${CH_USER:-default}"
URL="https://${CH_HOST}/"  # port 443: the venue Wi-Fi blocks 8443

q() { # run one query, query text on stdin
  curl -sS --fail-with-body -u "${CH_USER}:${CH_PASSWORD}" "${URL}?max_execution_time=0&$1" --data-binary @-
}

schema() {
  # one statement per request
  python3 -I -c 'import sys,re;t=re.sub(r"--[^\n]*","",open(sys.argv[1]).read());[print(" ".join(s.split())) for s in t.split(";") if s.strip()]' schema.sql |
  while IFS= read -r stmt; do echo "$stmt" | q ""; done
  echo "schema ok"
}

dims() {
  for t in gpu_instances region_codes aws_contract_prices neocloud_weekly spot_interruption_snapshot; do
    echo "TRUNCATE TABLE gpu.$t" | q ""
    q "query=INSERT%20INTO%20gpu.$t%20FORMAT%20CSVWithNames&input_format_null_as_default=1&input_format_csv_empty_as_default=1" < "dims/$t.csv"
    echo "$t: $(echo "SELECT count() FROM gpu.$t" | q "")"
  done
  echo "TRUNCATE TABLE gpu.sla_rules" | q ""
  q "query=INSERT%20INTO%20gpu.sla_rules%20FORMAT%20CSVWithNames" < dims/sla_rules.csv
}

ZENODO="https://zenodo.org/api/records/24708457/files"
FILES="2022 2023 2024-01 2024-02 2024-03 2024-04 2024-05 2024-06 2024-07 2024-08 2024-09 2024-10 2024-11 2024-12
2025-01 2025-02 2025-03 2025-04 2025-05 2025-06 2025-07 2025-08 2025-09 2025-10 2025-11 2025-12
2026-01 2026-02 2026-07 2026-08 2026-09 2026-10 2026-11"

spot_one() {
  local f="$1"
  q "" <<SQL
INSERT INTO gpu.spot_raw
SELECT s.az_id, r.region, s.instance_type, s.price, parseDateTime64BestEffort(s.ts_str) AS ts, '$f'
FROM url('${ZENODO}/${f}.tsv.zst/content', 'TSV',
         'az_id String, instance_type String, product String, price Float64, ts_str String', 'zstd') AS s
LEFT JOIN gpu.region_codes AS r ON r.region_code = splitByString('-az', s.az_id)[1]
WHERE s.product = 'Linux/UNIX'
  AND s.instance_type IN (SELECT instance_type FROM gpu.gpu_instances)
SQL
  echo "$f: $(echo "SELECT count() FROM gpu.spot_raw WHERE source_file='$f'" | q "")"
}

spot() {
  # newest first, so the Timestral colleague can start on recent data; 4 files in parallel
  local f
  for f in $(echo "$FILES" | tr ' ' '\n' | sort -r); do
    # skip a file already loaded
    [ "$(echo "SELECT count() FROM gpu.spot_raw WHERE source_file='$f'" | q "")" != "0" ] && { echo "$f: already loaded"; continue; }
    while [ "$(jobs -rp | wc -l)" -ge 4 ]; do sleep 2; done
    spot_one "$f" || echo "$f: FAILED" &
  done
  wait
}

hourly() {
  echo "TRUNCATE TABLE gpu.spot_hourly" | q ""
  q "" <<'SQL'
INSERT INTO gpu.spot_hourly
SELECT
    concat('aws_', region, '_', az_id, '_', instance_type) AS series_id,
    region, az_id, instance_type, gpu_model, hour, price,
    if(gpu_count > 0, price / gpu_count, price) AS price_per_gpu_hour,
    n_updates,
    toUInt8(hour >= '2026-03-01' AND hour < '2026-07-01') AS in_source_gap
FROM
(
    SELECT region, az_id, instance_type, any(g.gpu_model) AS gpu_model, any(g.gpu_count) AS gpu_count,
           toStartOfHour(ts) AS hour, argMax(price, ts) AS price, toUInt32(count()) AS n_updates
    FROM gpu.spot_raw AS s FINAL
    LEFT JOIN gpu.gpu_instances AS g USING (instance_type)
    GROUP BY region, az_id, instance_type, hour
    ORDER BY region, az_id, instance_type, hour
    WITH FILL STEP toIntervalHour(1)
    INTERPOLATE (gpu_model AS gpu_model, gpu_count AS gpu_count, price AS price, n_updates AS 0)
)
SETTINGS use_with_fill_by_sorting_prefix = 1
SQL
  echo "spot_hourly: $(echo "SELECT count(), uniq(series_id), min(hour), max(hour) FROM gpu.spot_hourly" | q "")"
}

case "${1:-all}" in
  schema) schema ;; dims) dims ;; spot) spot ;; hourly) hourly ;;
  all) schema; dims; spot; hourly ;;
esac
