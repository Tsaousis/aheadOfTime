"""AWS EC2 spot price history (last 90 days, all regions) for GPU instances."""
from datetime import datetime, timedelta, timezone

import boto3

from ingest.common import series_id, write

INSTANCES = {
    "p5.48xlarge": ("H100", 8),
    "p5e.48xlarge": ("H200", 8),
    "p5en.48xlarge": ("H200", 8),
    "p4d.24xlarge": ("A100-40GB", 8),
    "p4de.24xlarge": ("A100-80GB", 8),
    "p6-b200.48xlarge": ("B200", 8),
}


def main(days=90):
    start = datetime.now(timezone.utc) - timedelta(days=days)
    regions = [r["RegionName"] for r in boto3.client("ec2", region_name="us-east-1").describe_regions()["Regions"]]
    rows = []
    for region in regions:
        ec2 = boto3.client("ec2", region_name=region)
        pages = ec2.get_paginator("describe_spot_price_history").paginate(
            InstanceTypes=list(INSTANCES), ProductDescriptions=["Linux/UNIX"], StartTime=start
        )
        n = 0
        for page in pages:
            for p in page["SpotPriceHistory"]:
                gpu, count = INSTANCES[p["InstanceType"]]
                price = float(p["SpotPrice"])
                az = p["AvailabilityZone"]
                rows.append({
                    "series_id": series_id("aws", az, gpu, "spot"),
                    "ts": p["Timestamp"].replace(tzinfo=None),
                    "provider": "aws", "region": region, "datacenter": az,
                    "gpu_model": gpu, "gpu_count": count, "instance_type": p["InstanceType"],
                    "price_type": "spot", "price_per_gpu_hour": price / count,
                    "instance_price": price, "offers": 1, "reliability": None,
                    "source": "aws_spot_price_history",
                })
                n += 1
        if n:
            print(f"  {region}: {n}")
    write(rows, "aws_spot")


if __name__ == "__main__":
    main()
