# Design playbook

Concrete rules for building visual websites, distilled from the IG Work-group reels. Sources are in [design-ui-resources.md](design-ui-resources.md); tools the team pays for are in [tech-stack.md](tech-stack.md).

## Before you build
- Pick references per job: Apple (motion), Duolingo (onboarding), Linear (UI), Pentagram (type). Then fit them to what the site is for. *(arshan.adili)*
- Write a full page describing the finished result, fill every gap, and delete the "how". Agents guess whatever you leave out. *(champmack)*

## Color & type
- Left-align long text; centered body copy is hard to read. Sources: Dan Liu's text-layout and color threads, Emil Kowalski. *([charles.unemployed](https://www.instagram.com/p/DgIYTG0xNrM/))*
- Two base colors plus one accent. The accent appears only in the one or two moments that matter. A 60/30/10 split is a good default. *(niki.aroca, charles.unemployed, unslop)*
- No purple/blue AI gradients, glows or glossy blobs. *(murphmaxxing / unslop)*
- One or two "AI look" trends is a style choice; stacking five is slop. Count the tells when auditing. *([charles.unemployed](https://www.instagram.com/p/DgF9OjDxYKD/))*

## AI-slop checklist (run before showing anything)
- Run **unslop** (github.com/heydamir/unslop, free, CC BY 4.0): audit, then direction, then passes in order: spacing, color, icons, copy, type, layout, details, visuals, motion. *(murphmaxxing, griffinwooldridge1)*
- Run Vercel's **web-design-guidelines** skill and take Playwright screenshots at mobile and desktop widths. *(imaginetechz)*
- No emoji in nav or labels, no shouty copy, no uneven spacing. Show the real product, not a decorative blob. *(unslop)*

## 3D & motion
- Name the motion effect you want (mask transition, count-up, overshoot, light sweep, etc.) and use one or two per site. Cursor/scroll ideas to ask for by name: glass shatter, silk page, flashlight mode, pour scroll, pond ripple, photo trail, sunset scroll, follow text, book flip, liquid glass. *([charles.unemployed](https://www.instagram.com/p/DgYO7KYRrdQ/), [ryannaghib](https://www.instagram.com/p/DgdHVLmujGV/))*
- Scale is created, not modeled. Big objects move slowly, fill the frame from below, and sit in fog or particles. Small, hand-held objects get crisp detail and shallow depth of field. Add one reference detail. *(textura.eu)*
- Effect repos are reference code. Check license, maintenance and framework, isolate the smallest effect, and adapt it in a throwaway branch. *(cindiezhu)*
- Stack for the cheese prototype: React Three Fiber + Shader Gradient. *(cindiezhu, Costo's pick)*
- Budget heavy effects and test on a mid-range phone. *(xitij comments)*
- A memorable hero doesn't replace a clear path to the content or CTA. Flashy 3D often loses conversion tests. *(marcelodesignxh comments)*

## Video & social assets
- Low-poly explainer clips are code, not AI video: three.js with ~300 triangles, 64px textures, a 270×480 frame with no smoothing, snapped vertices, dithered color, and a new pose on every sentence. Render with a headless browser + ffmpeg or Remotion. *(visualizemy_)*
- HyperFrames (heygen-com/hyperframes) for AI-edited video. *(charlieautomates)*
- Motion-design skills (MIT): bang-motion (kinetic text/camera), huashu-art-motion (art styles), claude-drawing-skill (code-painted art); vox-director needs paid models. *(technerd_stewie)*

## AI images & video
- Higgsfield (GPT Image 2.6 stills, Seedance 2.5 animation) for hero video/images and Elevate creatives, not whole sites. Setup and pricing: [tech-stack.md](tech-stack.md).
- Ask it to show the plan and price before generating.

## Before launch
- Run claude-seo (AgriciDaniel/claude-seo) on client sites. *(charlieautomates)*

## Libraries & tools
| Tool | Cost | Verdict |
|---|---|---|
| unslop | free | use |
| Vercel web-design-guidelines skill | free | use |
| Taste Skill (tasteskill.dev) | free | try |
| Awesome Design MD (VoltAgent) | free | reference |
| Image-to-Code skill (LeonxInx/taste-skill) | free | try |
| Playwright CLI | free | use for screenshot checks |
| Cult UI, Watermelon UI | free | use for React pieces |
| Skiper UI | paid (~$129) | skip unless needed |
| GetLayers (getlayers.ai) | paid ($29 one-off) | maybe, Costo's call |
| Higgsfield (+ MCP for Claude) | paid, monthly | hero video/images; see [tech-stack.md](tech-stack.md) |
| GSAP skills (greensock/gsap-skills) | free | use for named web motion effects |
| Scrolltide ai-studio-skill | free | try for scroll films / parallax |
| elayadesign/ai-design-skills (landing-page-design) | free | use for landing pages |
| emilkowalski/skills | free | reference (source of charles.unemployed's tips) |
| Remotion skills, HyperFrames, bang-motion | free | use for code-rendered video |
