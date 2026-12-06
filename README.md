# aheadOfTime: GPU outage cover, priced by Timestral, sold by brokers

**Ahead of Time hackathon, Paris, 5 Dec 2026. Open track (finance ops).**

AI startups rent GPUs through compute brokers. Operator SLAs only refund long outages (for example, only outages above 7 h are reimbursed), and a 2 h outage on 512 H100s stalls a synchronous training job and burns money nobody pays back. We sell **complementary cover for the hours the SLA leaves uncovered**. Brokers bundle it into the compute packages they already sell and earn a 5% commission.

- **Forecast:** Timestral forecasts the GPU spot price per AWS region × GPU, with quantiles q01 to q99, 1 to 30 days ahead.
- **Prescribe:** a team of agents led by Mistral Large 4 turns that forecast into a premium the broker can sign: *"Quote $X to cover median losses, or $Y to cover the q90 stressed loss"*. A human approves the quote before anything is sent.

## Architecture

```mermaid
flowchart LR
  B[Broker request] --> O[Orchestrator<br/>Mistral Large 4<br/>plans + picks series]
  O --> D[Data agent<br/>SQL on series_daily]
  O --> F[Forecast agent<br/>Timestral-209M]
  F --> C[Critic<br/>backtest_scores]
  D --> P[Pricing tool<br/>gpu.v_premium_quote<br/>0.5 / 2 / 6 h outages]
  C --> P
  P --> W[Drafter<br/>Mistral Large 4]
  W --> H{Human approval}
  subgraph ClickHouse gpu DB
    SD[(series_daily<br/>spot_hourly 58.5M rows)]
    FC[(forecasts)]
    AO[(agent_outputs)]
  end
  D -.-> SD
  F -.-> FC
  O & D & F & C & P & W & H -.-> AO
  O & D & F & C & P & W -.-> LF[Langfuse<br/>1 trace per run, scores, experiment]
```

| Agent | Langfuse type | Does | Writes |
|---|---|---|---|
| `plan-run` (orchestrator) | agent + generation | Mistral Large 4 maps the free-text request to a series, GPU count, horizon, SLA threshold and spot share, and lists the steps | `agent_outputs` |
| `pull-market-state` (data) | agent + SQL tools | Last 30 days: price range, hours at the on-demand cap, capacity tension, spot/on-demand ratio | `agent_outputs` |
| `forecast-price` (forecast) | agent + tool | Timestral-209M on the full daily history; stores all 9 quantiles × horizon | `forecasts` (`run_id = be_desk`), `agent_outputs` |
| `check-forecast` (critic) | evaluator | Reads the series' held-out backtest coverage and the band width; sets `trusted` | Langfuse scores `critic_trusted`, `forecast_band_width_pct` |
| `price-cover` (pricing) | tool | Calls `gpu.v_premium_quote` for 0.5, 2 and 6 h outages (v2 pays only outages shorter than the SLA threshold) | `agent_outputs` |
| `draft-quote` (drafter) | agent + generation | Mistral Large 4 writes the decision sentence with its range, negotiation guidance and risks; status `pending_human_approval` | `agent_outputs` |
| broker (human) | — | Approves, rejects, or sends a counter-note back to the drafter (`counter()`, traced as `broker-counter`) | `agent_outputs`, Langfuse score `human_approved` |

**The broker is the human in the loop.** The desk only *recommends*. In the broker desk page (`/desk`) or over MCP, the broker watches each agent finish, sees the Timestral forecast fan chart, the quote per outage scenario and the critic's verdict, then clicks **Approve**, **Reject**, or sends a counter-note. A counter-note re-runs the drafter with the note as `human_reviewer_notes`; the drafter answers in `reply_to_broker`. Every run and counter has its own Langfuse trace link on the page.

**Human in the loop at every hand-off.** When you run the desk yourself, it pauses after each agent (orchestrator, data, forecast, critic, pricing, drafter) and prints that agent's output. Type `y` to hand off to the next agent, `n` to stop the run, or a free-text note to continue: the drafter receives all notes as `human_reviewer_notes`. Each decision is stored in `gpu.agent_outputs` (`agent = human_review_<step>`) and scored in Langfuse as `human_approved_<step>`. A quote is only `approved_by_human` once the last checkpoint passes; nothing reaches a real broker or startup without it. The automated experiment runs with HITL off (`run(request, hitl=False)`, or `--no-hitl` on the CLI).

## Reference run (used in the video, slides and screenshots)

Request: *"512 H100s in us-east-1 for 30 days, SLA refunds outages over 7h, half on spot"*, approved by the broker. [Langfuse trace](https://cloud.langfuse.com/project/cmxaenlig00uead0gupt1liwh/traces/f6ab12584a8d8d461f6f31e3626495c9).

| Outage scenario | Premium | Stressed loss (q90) | P(shortage) |
|---|---|---|---|
| 0.5 h | $79,459 | $163,576 | 25% |
| 2 h | $150,397 | $253,639 | 25% |
| 6 h | $339,563 | $493,805 | 25% |

Latency 80 s, cost $0.026 per run (Mistral Large 4 at $0.70 / $2.10 per 1M input / output tokens: orchestrator 3.3k tokens, drafter 13.4k; [cost trace](https://cloud.langfuse.com/project/cmxaenlig00uead0gupt1liwh/traces/73d26ee1551dd6d939dc5169aeec65df)).

Series `aws_us-east-1_H100`, critic `trusted`, forecast band width 76.3%. Decision: *"Quote $150,397 (2h scenario) to cover expected losses; the q90 stressed loss is $253,639; the critic band is wide, so recommend a premium above the 2h quote."*

## Data (ClickHouse)

- **`gpu` database (main dataset, built by Adam):** AWS EC2 spot prices for every GPU instance type, 2022-05-31 to 2026-11-30. That is 6.86M price changes, 58.5M hourly points, 2,661 zone-level series, rolled up into 210 daily `aws_<region>_<GPU>` series in `series_daily` (target `price_median`; risk fields `hours_at_cap`, `hours_tension`, `spot_to_ondemand`, `dispersion_ratio`). It also holds contract prices, SLA rules, outage priors, backtest cutoffs and scores, `forecasts` and `agent_outputs`. Showcase SQL (arbitrage, capacity tension, volatility leaderboard, premium view) runs inside ClickHouse.
- **`default` database (public multi-provider layer, `ingest/`):** Azure retail GPU prices, Vast.ai live offers (snapshot every 5 min), the Silicon Data daily GPU rental index and forward curves, the AWS live spot price and Spot Advisor interruption rates, and 275 outage incidents from the status pages of Lambda, Nebius, Hyperstack, DigitalOcean, Scaleway and Paperspace. The broker web page reads this database.

Known gaps: `series_daily` has no data from 2026-03-01 to 2026-06-30 (left as NaN). The on-demand fields are not valid before AWS's mid-2025 GPU repricing.

Screenshots of the live ClickHouse service (tables, a 58.5M-row scan in 1 s, the premium view, stored forecasts, query activity, agent outputs): [`docs/clickhouse/`](docs/clickhouse/README.md).

## Backtest (held-out window the model never saw)

Rolling cutoffs from `gpu.backtest_cutoffs`, holdout split, scored in SQL by `gpu.backtest_scores`. Pinball loss averages q10/q50/q90; lower is better.

| Horizon | Timestral-209M pinball | Baseline pinball | Δ | MAPE 209M / baseline | Q10–Q90 coverage 209M / baseline |
|---|---|---|---|---|---|
| 1–7 d | 0.0234 | 0.0417 | −44% | 4.2% / 5.5% | 75% / 64% |
| 8–14 d | 0.0652 | 0.1059 | −38% | 11.1% / 14.3% | 75% / 67% |
| 15–28 d | 0.1028 | 0.1411 | −27% | 15.9% / 19.2% | 74% / 70% |

Covariates experiment (`ingest/backtest_cov.py`, `run_id = be_209m_cov`): Timestral-209M given 4 past covariates, `hours_at_cap`, `hours_tension`, `spot_to_ondemand` and `dispersion_ratio`, on the same holdout cutoffs.

| Horizon | 209M + covariates pinball | 209M pinball | Δ |
|---|---|---|---|
| 1–7 d | 0.0226 | 0.0234 | −3% |
| 8–14 d | 0.0674 | 0.0652 | +3% |
| 15–28 d | 0.1098 | 0.1028 | +7% |

The covariates help only at short horizons and hurt at longer ones, so the desk keeps plain 209M for the 30-day quotes.

## Observability and evaluation (Langfuse)

- One trace per desk run (`broker-desk`), with each agent, SQL query, Timestral call and Mistral generation as nested observations, plus token usage per generation.
- Scores on every trace: `critic_trusted`, `forecast_band_width_pct`, `human_approved`.
- Experiment `broker-desk` on the dataset `broker-requests` (`advisor/experiment.py`), with item evaluators `series_match`, `critic_trusted`, `premium_in_quote_range` and `decision_shows_range`, and the run evaluator `desk_pass_rate`.

## Install and run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`).

```bash
git clone https://github.com/Tsaousis/aheadOfTime && cd aheadOfTime
uv sync                      # installs torch and timestral (from GitHub)
cp .env.example .env         # then fill in the values below
```

`.env` (never commit it):

| Variable | Used by |
|---|---|
| `MISTRAL_API_KEY`, `MISTRAL_LARGE_MODEL=mistral-large-4` | orchestrator, drafter, broker page advice |
| `GPU_CH_PASSWORD` (optional `GPU_CH_HOST`, `GPU_CH_USER`) | multi-agent desk on the `gpu` DB (port 443) |
| `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT=443`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DATABASE=default` | ingestion and the broker page |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST=https://cloud.langfuse.com` | tracing, scores, experiment |
| `TIMESTRAL_MODEL` (default `mistralai/Timestral-209M`) | forecast agent |

The first Timestral call downloads about 837 MB of weights from Hugging Face. A CPU is fine; CUDA is used if available.

```bash
# Multi-agent desk, one run (prints plan, decision and Langfuse trace URL)
uv run python -m advisor.multiagent "512 H100s in us-east-1 for 30 days, SLA refunds outages over 7h, half on spot"

# Langfuse experiment over the broker-requests dataset
uv run python -m advisor.experiment

# Backtest: 209M + covariates on the holdout cutoffs
uv run python -m ingest.backtest_cov holdout

# Broker desk (multi-agent, broker approves): http://localhost:8000/desk
# Single quote page (public data layer):     http://localhost:8000
uv run uvicorn web.app:app --port 8000

# Windsurance chat (ChatGPT-style, Mistral Large 4 calls the desk tools): http://localhost:8000/chat
# MCP server (stdio) for Mistral Vibe CLI / Claude / Cursor: tools quote_cover, get_quote, counter_offer, approve_quote, reject_quote
uv run python -m advisor.mcp_server
# Same server over Streamable HTTP (http://127.0.0.1:8765/mcp) for Le Chat / Vibe Work, see "Le Chat connector" below
MCP_TOKEN=change-me uv run python -m advisor.mcp_server --http

# Refresh the public data layer and Timestral forecasts (default DB)
uv run python -m ingest.azure && uv run python -m ingest.silicon_data && uv run python -m ingest.incidents
uv run python -m ingest.features && uv run python -m ingest.timestral_forecast
uv run python -m ingest.vast --loop   # Vast.ai snapshot every 5 min
```

Venue Wi-Fi blocks port 8443: set `CLICKHOUSE_HOST` to the bare hostname (no `https://`, no `:8443`) and `CLICKHOUSE_PORT=443`. ClickHouse Cloud serves HTTPS on 443 too.

## Claude Desktop (local, no tunnel)

Claude Desktop runs the stdio server itself. Add it to `~/Library/Application Support/Claude/claude_desktop_config.json` (use absolute paths: Desktop starts servers from `/` with a bare `PATH`), then restart Desktop (⌘Q) if the tools do not show up:

```json
{
  "mcpServers": {
    "windsurance": {
      "command": "/opt/homebrew/bin/uv",
      "args": ["run", "--directory", "/absolute/path/to/aheadOfTime", "python", "-m", "advisor.mcp_server"]
    }
  }
}
```

The server loads `.env` from the repo, so no `env` block is needed. Logs: `~/Library/Logs/Claude/mcp-server-windsurance.log`. Only claude.ai on the web needs the HTTPS route below.

## Le Chat connector (Vibe Work web or desktop app)

Le Chat (Vibe Work, web and the macOS/Windows app) adds custom MCP servers as **Custom MCP Connectors**: a remote **Streamable HTTP** URL over **HTTPS** with a valid certificate, auth none, Bearer token / Basic, or OAuth 2.1. It runs the connector from Mistral's cloud, so a local server must be exposed with a tunnel; the desktop app uses the same connectors as the web app. Adding one is admin-only (on Free/Pro/Student the account owner is admin).

```bash
export MCP_TOKEN=$(openssl rand -hex 24)
uv run python -m advisor.mcp_server --http
cloudflared tunnel --url http://127.0.0.1:8765
```

In Le Chat: **Connectors** > **+ Add Connector** > **Custom MCP Connector**, name `windsurance`, server URL `https://<tunnel>.trycloudflare.com/mcp`, auth **Bearer token** = `$MCP_TOKEN`, **Connect**. Enable it in a chat from the tools menu and ask for a quote; Le Chat calls `quote_cover`, then `get_quote` until the agents finish. Keep `approve_quote` / `reject_quote` on manual approval (Connectors > My Connectors > windsurance > Functions).

**Claude Desktop / claude.ai, or Le Chat with OAuth:** these clients sign in with OAuth, so start the server with its public URL as well:

```bash
export MCP_TOKEN=$(openssl rand -hex 16)
cloudflared tunnel --url http://127.0.0.1:8765          # prints https://<tunnel>.trycloudflare.com
MCP_PUBLIC_URL=https://<tunnel>.trycloudflare.com uv run python -m advisor.mcp_server --http
```

Claude: **Settings** > **Connectors** > **Add custom connector**, URL `https://<tunnel>.trycloudflare.com/mcp`, then **Connect**. A Windsurance sign-in page opens; type `$MCP_TOKEN` as the access code. In Le Chat, pick auth **OAuth 2.1** with the same URL (or keep **Bearer token** = `$MCP_TOKEN`). To sign in with GitHub instead, create a GitHub OAuth app with callback `https://<tunnel>.trycloudflare.com/github/callback` and set `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` and `GITHUB_ALLOWED_USERS` (or `GITHUB_ALLOWED_ORG`). Tokens are kept in memory, so clients sign in again after a restart. See `advisor/mcp_oauth.py`.

**Venue Wi-Fi blocks cloudflared** (precheck fails on QUIC and HTTP/2 to `argotunnel.com`, port 7844): use ngrok, which tunnels over 443. The server port must match the port ngrok forwards to; the stdio servers Claude Desktop starts listen on no port.

```bash
ngrok http 8080 --url https://<your-domain>.ngrok-free.dev      # free accounts get one fixed dev domain
MCP_TOKEN=... MCP_PUBLIC_URL=https://<your-domain>.ngrok-free.dev uv run python -m advisor.mcp_server --http --port 8080
```

Le Chat connector URL: `https://<your-domain>.ngrok-free.dev/mcp`, auth **Bearer token** (or **OAuth 2.1**, access code) = `$MCP_TOKEN`. Keep both processes running while you use it.

`--host`, `--port` (or `MCP_HOST`, `MCP_PORT`) change the bind address. Without `MCP_TOKEN` the endpoint is open. While the tunnel runs, anyone with the URL (and token) can run quotes on your Mistral, ClickHouse and Langfuse keys; stop the tunnel after the demo.

## Repo map

| Path | What |
|---|---|
| `advisor/multiagent.py` | Orchestrator + agents, ClickHouse persistence, Langfuse tracing, human approval |
| `advisor/experiment.py` | Langfuse dataset + experiment with evaluators |
| `advisor/pricing.py`, `advisor/agent.py` | Pricing engine and single-agent advisor for the broker page |
| `ingest/` | Public data loaders, feature table, Timestral forecasts, covariates backtest |
| `advisor/mcp_server.py` | MCP server exposing the desk to chat clients |
| `web/` | FastAPI, the broker desk (`desk.html`) and the single quote page (`index.html`) |
| `data/` | CSV snapshots of the public data and `sla.json` |

## What was built during the event

Everything in this repo was built on 5 Dec 2026. The `gpu` dataset, its backtest views and showcase SQL were built during the event by teammate Adam. The Timestral and Mistral models are used as released, with no fine-tuning.
