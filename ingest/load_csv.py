"""Load data/*.csv into ClickHouse (for rows collected before ClickHouse was configured)."""
import sys

import pandas as pd

from ingest.common import COLUMNS, DATA_DIR, clickhouse, ensure_schema


def main(names):
    client = clickhouse()
    ensure_schema(client)
    for name in names:
        df = pd.read_csv(DATA_DIR / f"{name}.csv", parse_dates=["ts"])
        df["reliability"] = df["reliability"].astype(object).where(df["reliability"].notna(), None)
        client.insert_df("gpu_prices", df[COLUMNS])
        print(f"{name}: {len(df)} rows -> clickhouse")
    print(client.query("SELECT provider, count(), uniq(series_id) FROM gpu_prices GROUP BY provider").result_rows)


if __name__ == "__main__":
    main(sys.argv[1:] or ["azure", "vast"])
