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
- The palette (tokens in `web/ui.css`; use nothing else). Graphite ramp: deep `#0f0f10`, page `#141415`, card `#19191b`, raised `#232325`; lines `rgba(237,237,237,.08)` / `.14`. Text off-white `#ededed`, muted `#a1a1a6`, dim `#85858b`. One accent, soft amber `#f0a35e`, only for the q50 line, the recommended row, short-outage dots and one eyebrow. Status: ok `#4cc38a`, bad `#e5484d`. Primary buttons are off-white with dark text, not amber.
- Type: Geist for UI, Geist Mono for figures, chart labels and meta.
- Success `#3ecf8e` only for "approved", danger `#ff5d5d` only for "reject".
- No purple/blue gradients, glows, glossy blobs or emoji labels. Left-align text. Tabular numbers for money.

## Layout & motion
- Show the real product: forecast fan chart (history, q10–q90 band, q50), quote table per outage scenario, critic verdict, Langfuse trace link.
- One or two motion effects at most: count-up on the premium, a subtle pop-in when each agent finishes.

## Before showing anything
- Run the AI-slop checklist (unslop: spacing, color, icons, copy, type, layout, details, visuals, motion).
- Playwright screenshots at 390 px and 1440 px wide.
- Useful skills: `claude plugin install unslop --marketplace heydamir/unslop`, `npx skills add elayadesign/ai-design-skills --skill landing-page-design`, `npx skills add emilkowalski/skills`.
