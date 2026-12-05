---
name: windsurance-ui
description: Design rules for every Windsurance / aheadOfTime UI (broker desk, chat, quote page, slides, video). Use before building or changing any page in web/ or any visual asset.
---

# Windsurance UI

Team design rules (from `design/design-playbook.md`, the Belief/Elevate design library). Sources and links are in `design/design-ui-resources.md`.

## Direction
- Reference: Linear for UI, Apple for motion. Calm, dense, numbers first: a broker reads premiums, ranges and risks.
- The product is a recommendation; the broker decides. Approve / Reject / Counter must always be visible next to the quote.

## Color & type
- The palette is the Mistral one from `/underwriter` (tokens in `web/ui.css`; use nothing else). Base: black `#000`, panels `#0c0c0c` / `#141414`, lines `#232323` / `#3a3a3a`. Text `#f5f5f0`, muted `#a3a3a0`, dim `#7a7a76`. Brand ramp: `#e10500` `#fa500f` `#ff8205` `#ffaf00` `#ffd800`, as solid blocks only (5-step top strip, pixel mark, category squares); never as gradient text or gradient buttons. Orange `#ff8205` is the accent (q50 line, recommended row, key word in a headline). Primary buttons are off-white with black text. Ok `#7ee0a1`. Square corners (4px).
- Type: Inter for UI, Geist Mono for figures, chart labels and meta. Sentence-case labels, no uppercase tracking.
- Success `#3ecf8e` only for "approved", danger `#ff5d5d` only for "reject".
- No purple/blue gradients, glows, glossy blobs or emoji labels. Left-align text. Tabular numbers for money.

## Layout & motion
- Show the real product: forecast fan chart (history, q10–q90 band, q50), quote table per outage scenario, critic verdict, Langfuse trace link.
- One or two motion effects at most: count-up on the premium, a subtle pop-in when each agent finishes.

## Before showing anything
- Run the AI-slop checklist (unslop: spacing, color, icons, copy, type, layout, details, visuals, motion).
- Playwright screenshots at 390 px and 1440 px wide.
- Useful skills: `claude plugin install unslop --marketplace heydamir/unslop`, `npx skills add elayadesign/ai-design-skills --skill landing-page-design`, `npx skills add emilkowalski/skills`.
