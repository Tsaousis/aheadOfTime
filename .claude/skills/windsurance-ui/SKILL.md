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
- Two base colors + one accent, 60/30/10. Base: near-black `#0b0d12` and card `#141821`; text `#e7eaf0`, muted `#8b93a5`. Accent: Mistral orange `#ff7000`, used only for the recommended premium, the q50 line and the primary action.
- Success `#3ecf8e` only for "approved", danger `#ff5d5d` only for "reject".
- No purple/blue gradients, glows, glossy blobs or emoji labels. Left-align text. Tabular numbers for money.

## Layout & motion
- Show the real product: forecast fan chart (history, q10–q90 band, q50), quote table per outage scenario, critic verdict, Langfuse trace link.
- One or two motion effects at most: count-up on the premium, a subtle pop-in when each agent finishes.

## Before showing anything
- Run the AI-slop checklist (unslop: spacing, color, icons, copy, type, layout, details, visuals, motion).
- Playwright screenshots at 390 px and 1440 px wide.
- Useful skills: `claude plugin install unslop --marketplace heydamir/unslop`, `npx skills add elayadesign/ai-design-skills --skill landing-page-design`, `npx skills add emilkowalski/skills`.
