import csv
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

COLUMNS = [
    "series_id", "ts", "provider", "region", "datacenter", "gpu_model", "gpu_count",
    "instance_type", "price_type", "price_per_gpu_hour", "instance_price", "offers",
    "reliability", "source",
]
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def series_id(provider, datacenter, gpu_model, price_type):
    return f"{provider}_{datacenter}_{gpu_model}_{price_type}"


def now_hour():
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)


def clickhouse():
    import clickhouse_connect

    host = os.environ["CLICKHOUSE_HOST"].strip().split("://")[-1].rstrip("/")
    host, _, port = host.partition(":")
    return clickhouse_connect.get_client(
        host=host,
        port=int(port or os.environ.get("CLICKHOUSE_PORT", 8443)),
        username=os.environ.get("CLICKHOUSE_USER", "default"),
        password=os.environ["CLICKHOUSE_PASSWORD"],
        database=os.environ.get("CLICKHOUSE_DATABASE", "default"),
        secure=True,
    )


def ensure_schema(client):
    for stmt in (Path(__file__).parent / "schema.sql").read_text().split(";"):
        if stmt.strip():
            client.command(stmt)


def clickhouse_configured():
    return bool(os.environ.get("CLICKHOUSE_HOST") and os.environ.get("CLICKHOUSE_PASSWORD"))


def write(rows, name):
    """Append rows to data/<name>.csv, and insert into ClickHouse when configured."""
    if not rows:
        print(f"{name}: 0 rows")
        return
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"{name}.csv"
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if new:
            w.writeheader()
        w.writerows(rows)
    msg = f"{name}: {len(rows)} rows -> {path.name}"
    if clickhouse_configured():
        client = clickhouse()
        ensure_schema(client)
        client.insert("gpu_prices", [[r[c] for c in COLUMNS] for r in rows], column_names=COLUMNS)
        msg += " + clickhouse"
    print(msg)
