"""Deterministic premium for complementary GPU outage cover (the hours below the operator's SLA threshold)."""
from dataclasses import asdict, dataclass

from ingest.common import clickhouse, ensure_schema

HOURS_PER_MONTH = 720


@dataclass
class Quote:
    gpu_model: str
    gpu_count: int
    provider: str
    sla_threshold_h: float
    forecast_source: str
    q10: float
    q50: float
    q90: float
    incidents_per_month: float
    share_outages_below_threshold: float
    uncovered_hours_per_month: float
    loss_per_gpu_hour: float
    expected_loss: float
    volatility_loading: float
    pure_premium: float
    broker_commission_pct: float
    insurer_margin_pct: float
    gross_premium: float
    broker_commission: float
    monthly_compute_bill: float
    premium_pct_of_bill: float


def forecast(client, gpu_model, horizon_days=30):
    """TimeStral quantiles if present in `timestral_forecasts`, else empirical quantiles of the last 30 days."""
    series = f"silicondata_global_{gpu_model}_neocloud"
    r = client.query(
        "SELECT q10, q50, q90 FROM timestral_forecasts FINAL WHERE series_id = %(s)s"
        " ORDER BY abs(horizon_days - %(h)s) LIMIT 1", {"s": series, "h": horizon_days},
    ).result_rows
    if r:
        return "timestral", *r[0]
    r = client.query(
        "SELECT quantile(0.1)(target), quantile(0.5)(target), quantile(0.9)(target) FROM timestral_features"
        " WHERE series_id = %(s)s AND ts >= (SELECT max(ts) FROM timestral_features WHERE series_id = %(s)s) - 30",
        {"s": series},
    ).result_rows
    if not r or r[0][1] != r[0][1]:
        raise ValueError(f"no price series for {gpu_model}")
    return "empirical_30d_baseline", *r[0]


def outage_stats(client, provider, threshold_h):
    months, n, below, uncovered = client.query(
        "SELECT greatest(dateDiff('day', min(created_at), now()) / 30.0, 1), count(),"
        " countIf(duration_h <= %(t)s) / count(), avg(least(duration_h, %(t)s))"
        " FROM provider_incidents WHERE provider = %(p)s AND impact != 'none' AND duration_h IS NOT NULL",
        {"p": provider, "t": threshold_h},
    ).result_rows[0]
    if not n:
        raise ValueError(f"no incident history for {provider}")
    per_month = n / months
    return per_month, below, per_month * uncovered


def quote(gpu_model="H100", gpu_count=64, provider="nebius", sla_threshold_h=7.0,
          broker_commission_pct=0.05, insurer_margin_pct=0.15):
    client = clickhouse()
    ensure_schema(client)
    return compute(gpu_model, gpu_count, provider, sla_threshold_h, forecast(client, gpu_model),
                   outage_stats(client, provider, sla_threshold_h), broker_commission_pct, insurer_margin_pct)


def compute(gpu_model, gpu_count, provider, sla_threshold_h, price_forecast, outages,
            broker_commission_pct=0.05, insurer_margin_pct=0.15):
    source, q10, q50, q90 = price_forecast
    per_month, below, uncovered_h = outages
    loss_per_gpu_hour = q90  # failover capacity bought at short notice, priced at the forecast tail
    expected_loss = uncovered_h * gpu_count * loss_per_gpu_hour
    volatility_loading = (q90 - q50) / q50
    pure = expected_loss * (1 + volatility_loading)
    gross = pure / (1 - broker_commission_pct - insurer_margin_pct)
    bill = gpu_count * HOURS_PER_MONTH * q50
    return Quote(
        gpu_model, gpu_count, provider, sla_threshold_h, source, round(q10, 4), round(q50, 4), round(q90, 4),
        round(per_month, 2), round(below, 2), round(uncovered_h, 2), round(loss_per_gpu_hour, 4),
        round(expected_loss, 2), round(volatility_loading, 4), round(pure, 2), broker_commission_pct,
        insurer_margin_pct, round(gross, 2), round(gross * broker_commission_pct, 2), round(bill, 2),
        round(gross / bill, 4),
    )


if __name__ == "__main__":
    import json

    print(json.dumps(asdict(quote()), indent=2))
