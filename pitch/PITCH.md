# Windsurance: pitch

Ahead of Time hackathon, Paris, 5 Dec 2026. Launchpad format: a cover, three slides, and a live demo.

The deck is in Figma Slides. Exports of each slide are in [`slides/`](slides/).

| # | Slide | Role |
|---|---|---|
| 0 | [Windsurance: insurance for GPU outages](slides/00-cover.png) | Cover |
| 1 | [Compute is the oil of AI. We're building its insurance layer.](slides/01-vision.png) | Long-term vision |
| 2 | [A 2-hour outage. You pay for 1,024 GPU-hours of nothing.](slides/02-problem.png) | Recurring problem |
| 3 | [Windsurance: outage cover, priced by Timestral. LIVE DEMO](slides/03-product-demo.png) | Product + live demo (`/desk`) |

A team slide is still to add.

## What we sell

Cover for the GPU outage hours the operator's SLA does not refund.

- **Covered event:** an outage **shorter than the SLA threshold**. Outages at or above the threshold pay nothing from us, because the operator credits them.
- **Payout per outage:** GPUs × outage hours × (contract price paid for nothing + failover price to rent replacement capacity). All GPUs count: one failed node stalls a synchronous training job.
- **Optional spike cover:** with part of the compute on spot, we pay the spot price above today's price + 10 %.
- **Pricing:** Timestral forecasts the GPU spot price (q01 to q99, 30 days) and the probability of a capacity shortage. Outage frequency is a prior from the Llama 3 paper. Premium = expected loss × 1.25 / (1 − 5 % broker commission), shown next to the q90 stressed loss.
- **Distribution:** the broker who already sells the compute offers the cover and keeps 5 % of each transaction. The broker approves every quote.

Method and columns: [`data/gpu_dataset/DATASET_BRIEF.md`](../data/gpu_dataset/DATASET_BRIEF.md).

## Talk track

**0. Cover (5 s).** Windsurance, insurance for GPU outages.

**1. Vision (45 s).** Oil powered the industrial economy, and it came with a full risk market: about $56T of derivatives traded in 2025, and insurers such as Lloyd's, Munich Re, Swiss Re, AXA XL, Allianz and AIG. Compute powers the AI economy. Its market is being built now (Silicon Data and SemiAnalysis for indices and ratings, Vast.ai and SF Compute as marketplaces), but no one covers compute risk yet. We're building that insurance layer.

**2. Problem (45 s).** An AI startup trains on 512 H100s in one synchronous job. One node goes down for 2 hours, and every GPU stalls: 1,024 GPU-hours paid for zero progress. AWS gives back 16 GPU-hours, for the failed node only, and monthly SLA credits only start after 3.6 h of downtime, never in cash. The startup absorbs 1,008 GPU-hours. It happens often: Llama 3 training saw an unexpected interruption about every 3 hours.

**3. Product + live demo (2 to 3 min).** A broker types a request: *"512 H100s in us-east-1 for 30 days, SLA refunds outages over 7h."* The agents read the market in ClickHouse, forecast with Timestral, check the forecast against the backtest, price the outage scenarios and draft a quote. The broker approves, rejects or counters. Reference run: $150,397 premium for the 2 h scenario, q90 stressed loss $253,639 ([Langfuse trace](https://cloud.langfuse.com/project/cmxaenlig00uead0gupt1liwh/traces/f6ab12584a8d8d461f6f31e3626495c9)).

## Figures and sources

| Figure | Source |
|---|---|
| Oil derivatives ~$56T traded (2025) | Forward Compute whitepaper, Exhibit 1.1 (ICE) |
| WTI price curve 1986–2026 | EIA monthly data (datasets/oil-prices mirror) |
| AWS EC2 SLA: instance-level 99.5 %, credits from 3.6 h of monthly downtime, credits only | [aws.amazon.com/compute/sla](https://aws.amazon.com/compute/sla/) (updated May 25, 2022) |
| 419 unexpected interruptions on 16,384 H100s in 54 days (~1 every 3 h) | Meta, *The Llama 3 Herd of Models*, arXiv 2407.21783 |
| 16 GPU-h refunded = one p5 node of 8 H100 × 2 h | our assumption |
| −44 % / −38 % / −27 % pinball loss vs baseline | README, backtest section |

## Open points

- The demo request says "over 7h"; the Problem slide uses the AWS 3.6 h threshold. Align them before the pitch.

## Likely jury questions

- *Where does the outage rate come from?* A prior from the Llama 3 paper. A broker pilot replaces it with measured rates.
- *Why does Timestral matter if it doesn't forecast outages?* The cost of each outage depends on the price of replacement capacity and on shortages. Timestral forecasts both.
- *How good is the forecast?* 44 % lower error than the baseline at 1 to 7 days on held-out data. The q10 to q90 band covers 75 % of outcomes instead of 80 %, so the critic widens the price when the band is wide.
- *Who carries the risk?* To decide before the pitch.
