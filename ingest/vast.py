"""Vast.ai marketplace snapshot, aggregated per country + GPU. Run with --loop SECONDS to build a live series."""
import json
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone

import httpx

from ingest.common import series_id, write

GPUS = {"H100 SXM": "H100", "H100 NVL": "H100-NVL", "H100 PCIE": "H100-PCIe", "H200": "H200",
        "A100 SXM4": "A100-SXM", "A100 PCIE": "A100-PCIe", "B200": "B200"}
URL = "https://console.vast.ai/api/v0/bundles/"


def snapshot():
    ts = datetime.now(timezone.utc).replace(second=0, microsecond=0, tzinfo=None)
    groups = defaultdict(list)
    with httpx.Client(timeout=60) as http:
        for name, gpu in GPUS.items():
            q = {"gpu_name": {"eq": name}, "rentable": {"eq": True}, "limit": 1000}
            for o in http.get(URL, params={"q": json.dumps(q)}).json().get("offers", []):
                country = (o.get("geolocation") or "unknown").split(",")[-1].strip() or "unknown"
                groups[(country, gpu)].append(o)
    rows = []
    for (country, gpu), offers in groups.items():
        per_gpu = [o["dph_total"] / o["num_gpus"] for o in offers if o.get("num_gpus")]
        rel = [o["reliability2"] for o in offers if o.get("reliability2") is not None]
        rows.append({
            "series_id": series_id("vast", country, gpu, "marketplace"),
            "ts": ts, "provider": "vast", "region": country, "datacenter": country,
            "gpu_model": gpu, "gpu_count": 1, "instance_type": "marketplace",
            "price_type": "marketplace", "price_per_gpu_hour": statistics.median(per_gpu),
            "instance_price": min(per_gpu), "offers": len(per_gpu),
            "reliability": statistics.mean(rel) if rel else None, "source": "vast_bundles",
        })
    write(rows, "vast")


if __name__ == "__main__":
    if "--loop" in sys.argv:
        every = int(sys.argv[sys.argv.index("--loop") + 1])
        while True:
            snapshot()
            time.sleep(every)
    snapshot()
