# GPU dataset (ClickHouse database `gpu`)

The SQL that builds the `gpu` database that the backend reads. Full description, verified numbers and data contract: [`DATASET_BRIEF.md`](DATASET_BRIEF.md).

Build order:
1. `schema.sql`: tables.
2. `load.sh schema|dims|spot|hourly`: loads 33 monthly AWS spot price files from Zenodo (record 24708457) server-side with `url()`, then the hourly grid. Credentials come from environment variables, never from files.
3. `derived.sql`, then `derived_load.sql`: availability, daily series, forecast store, agent-output store, backtest plan, naive baseline, outage prior.
4. `derived_v3.sql`: final `series_daily` (shortage signal, zone dispersion), fair baseline, backtest score views.
5. `premium_v2.sql`: the premium view `gpu.v_premium_quote`.

`showcase.sql`: queries for agents and the demo (cross-zone arbitrage, capacity tension, volatility, forecast lookup, premium, backtest leaderboard, a 58.5M-row scale query).

Reference CSVs for `load.sh dims` are not in git. Sources: instances.vantage.sh (instance specs, on-demand and commitment prices), getdeploying.com/dataset/gpu-prices (CC BY 4.0), AWS Spot Instance Advisor, Meta Llama 3 paper (arXiv 2407.21783).
