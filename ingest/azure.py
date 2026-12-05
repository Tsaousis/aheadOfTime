"""Azure public retail price list: GPU VM spot / low-priority / on-demand prices per region."""
import httpx

from ingest.common import now_hour, series_id, write

SKUS = {
    "Standard_NC40ads_H100_v5": ("H100", 1),
    "Standard_NC80adis_H100_v5": ("H100", 2),
    "Standard_ND96isr_H100_v5": ("H100", 8),
    "Standard_ND96isr_H200_v5": ("H200", 8),
    "Standard_NC24ads_A100_v4": ("A100-80GB", 1),
    "Standard_NC48ads_A100_v4": ("A100-80GB", 2),
    "Standard_NC96ads_A100_v4": ("A100-80GB", 4),
    "Standard_ND96asr_v4": ("A100-40GB", 8),
    "Standard_ND96amsr_A100_v4": ("A100-80GB", 8),
}
URL = "https://prices.azure.com/api/retail/prices"


def price_type(sku_name):
    if "Spot" in sku_name:
        return "spot"
    if "Low Priority" in sku_name:
        return "low_priority"
    return "on_demand"


def main():
    sku_filter = " or ".join(f"armSkuName eq '{s}'" for s in SKUS)
    params = {"$filter": f"serviceName eq 'Virtual Machines' and priceType eq 'Consumption' and ({sku_filter})"}
    ts, rows, url = now_hour(), [], URL
    with httpx.Client(timeout=60) as http:
        while url:
            d = http.get(url, params=params if url == URL else None).json()
            for i in d["Items"]:
                if "Windows" in i["productName"] or i["unitOfMeasure"] != "1 Hour":
                    continue
                gpu, count = SKUS[i["armSkuName"]]
                pt = price_type(i["skuName"])
                region = i["armRegionName"]
                rows.append({
                    "series_id": series_id("azure", region, gpu, pt),
                    "ts": ts, "provider": "azure", "region": region, "datacenter": region,
                    "gpu_model": gpu, "gpu_count": count, "instance_type": i["armSkuName"],
                    "price_type": pt, "price_per_gpu_hour": i["retailPrice"] / count,
                    "instance_price": i["retailPrice"], "offers": 1, "reliability": None,
                    "source": "azure_retail_prices",
                })
            url = d.get("NextPageLink")
    write(rows, "azure")


if __name__ == "__main__":
    main()
