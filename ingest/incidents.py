"""Outage history of GPU clouds from their public Statuspage feeds (last 25-50 incidents each)."""
import httpx
import pandas as pd

from ingest.common import DATA_DIR, clickhouse, clickhouse_configured, ensure_schema

STATUS_PAGES = {
    "lambda": "status.lambda.ai",
    "nebius": "status.nebius.com",
    "hyperstack": "status.hyperstack.cloud",
    "digitalocean": "status.digitalocean.com",
    "scaleway": "status.scaleway.com",
    "paperspace": "status.paperspace.com",
}


def ts(s):
    return pd.Timestamp(s).tz_convert("UTC").tz_localize(None).to_pydatetime() if s else None


def main():
    rows = []
    with httpx.Client(timeout=30, follow_redirects=True) as http:
        for provider, host in STATUS_PAGES.items():
            for i in http.get(f"https://{host}/api/v2/incidents.json").json()["incidents"]:
                created, resolved = ts(i["created_at"]), ts(i.get("resolved_at"))
                rows.append({
                    "provider": provider, "incident_id": i["id"], "name": i["name"], "impact": i["impact"],
                    "created_at": created, "resolved_at": resolved,
                    "duration_h": (resolved - created).total_seconds() / 3600 if resolved else None,
                    "components": [c["name"] for c in i.get("components", [])], "source": host,
                })
    df = pd.DataFrame(rows)
    DATA_DIR.mkdir(exist_ok=True)
    df.to_csv(DATA_DIR / "incidents.csv", index=False)
    msg = f"incidents: {len(df)} rows -> incidents.csv"
    if clickhouse_configured():
        client = clickhouse()
        ensure_schema(client)
        client.insert_df("provider_incidents", df.astype({"resolved_at": object, "duration_h": object}).where(df.notna(), None))
        msg += " + clickhouse"
    print(msg)
    print(df.groupby("provider")["duration_h"].describe()[["count", "50%", "max"]].round(1))


if __name__ == "__main__":
    main()
