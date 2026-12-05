# Design & UI resources

UI libraries, design references and Claude Code design tools for building sites and apps.

## 10 website effects AI won't add unless you ask
- Date: 2026-12-03, Work group, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DgdHVLmujGV/ (@ryannaghib, "comment PROMPT")
- Summary: 1 Glass shatter (page breaks into shards), 2 Silk page (cursor pulls the page like fabric), 3 Flashlight mode (dark site, cursor is the light), 4 Pour scroll (page fills like a glass as you scroll), 5 Pond ripple (cursor ripples water), 6 Photo trail (photos drop behind the cursor), 7 Sunset scroll (sun sets as you scroll), 8 Follow text (3D type turns to the cursor), 9 Book flip (each scroll turns a page), 10 Liquid glass (glass menu refracts the content under it). The prompt for all ten is gated behind "comment PROMPT", but the names alone are enough to ask Claude for one.
- Tags: #motion #webgl #cursor-effects #scroll-effects #funnel #platform-instagram

## Design-slop trends: stacking them is the problem
- Date: by 2026-11-25, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DgF9OjDxYKD/ (@charles.unemployed)
- Summary: A run of common "AI look" UI trends. Any one on its own is fine; stacking several is what makes a site obviously slop. Top comment: much of this was standard human design for the last 2-3 years. When auditing, count the tells.
- Tags: #ai-slop #ui #design-rule #platform-instagram

## unslop: Claude skill that de-AIs vibecoded websites
- Date: 2026-12-01, Work group, sent by @kostas_tsaou
- Link: https://www.instagram.com/reel/DgK7faiz3Qw/ (@julianxuofficial, "comment UNSLOP"); repo https://github.com/heydamir/unslop (25k stars)
- Summary: Finds AI slop (purple gradients, glows, emoji labels, shouty copy, uneven spacing), sets a direction from the product and fixes the UI pass by pass. Works on React/Next/Vue/Tailwind/HTML and live sites. Install: `claude plugin install unslop --marketplace heydamir/unslop`. Kostas: "use it in the hack".
- Tags: #claude-skill #ui #hackathon #platform-instagram

## Elaya's landing-page-design skill
- Date: 2026-12-01, Work group, sent by @kostas_tsaou
- Link: https://www.instagram.com/reel/DfOJxegPQmA/ (@sully.omarr, "comment DESIGN"); repo https://github.com/elayadesign/ai-design-skills (17k stars)
- Summary: Before building, asks who the page is for, what they should do and why they aren't buying yet; writes concrete benefits, no fake reviews/prices, bans the usual AI fonts and gradients. Install: `npx skills add elayadesign/ai-design-skills --skill landing-page-design`. The reel also mentions Higgsfield.
- Tags: #claude-skill #landing-page #hackathon #elevate #platform-instagram

## 20 practical design tips as a Claude skill
- Date: 2026-12-01, Work group, sent by @kostas_tsaou
- Link: https://www.instagram.com/reel/DgIYTG0xNrM/ (@charles.unemployed, "comment TIPS")
- Summary: 12 tips from Dan Liu's text-layout and color threads, 8 from Emil Kowalski. Emil's skills are public: https://github.com/emilkowalski/skills (62k stars), `npx skills add emilkowalski/skills` (/emil:animate, /emil:review-animations).
- Tags: #claude-skill #typography #color #animation #platform-instagram

## 8 animation styles made with Higgsfield (GPT Image 2.6 + Seedance 2.5)
- Date: 2026-12-01, Work group, sent by @kostas_tsaou; @costopoulos_: "add these to the tech stack"
- Link: https://www.instagram.com/reel/DgA4Q2bxUEK/ (@charles.unemployed, "comment STYLES" for prompts)
- Summary: Frames generated with GPT Image 2.6, animated with Seedance 2.5, all on Higgsfield; usable from Claude via the Higgsfield MCP. See [Tech stack](tech-stack.md).
- Tags: #ai-video #higgsfield #seedance #tech-stack #platform-instagram

## Vintage/retro poster design references
- Date: 2026-12-01, Work group, sent by @kostas_tsaou
- Link: https://www.instagram.com/reel/Df7mglXhp1e/ (@charles.unemployed, examples from luusssso)
- Summary: Roundup of vintage print and poster styles, useful as style references for prompts.
- Tags: #design-reference #retro #poster #platform-instagram

## Claude skills for motion effects (answer to "find these")
- Date: 2026-12-01, asked by Constantinos
- Link: https://github.com/greensock/gsap-skills ; https://github.com/scrolltide/ai-studio-skill ; https://github.com/bangtutorial/bang-motion ; https://github.com/remotion-dev/skills ; https://github.com/heygen-com/hyperframes
- Summary: The 20 effects are animation technique names, not skills. Install a skill once, then ask Claude for an effect by name. Web: official GSAP skills (`npx skills add https://github.com/greensock/gsap-skills`) cover SplitText (kinetic type, typewriter), MorphSVG (shape morph, liquid), Flip, ScrollTrigger (parallax, line draw, mask, zoom), and all plugins are now free. Scrolltide ai-studio covers scroll films, parallax and self-drawing paths. Video: bang-motion (kinetic text, promos), Remotion skills (`npx skills add remotion-dev/skills`), HeyGen HyperFrames (HTML to MP4). charles.unemployed's "accent" skill is sent by DM to people who comment "accent" (commented, waiting).
- Tags: #motion #skills #gsap #remotion #platform-instagram

## 20 named motion effects (the ones in niki.aroca's reel)
- Date: 2026-12-01, Work group ("@rizztral find these")
- Link: https://www.instagram.com/reel/DgYO7KYRrdQ/ (@charles.unemployed); https://www.instagram.com/reel/DgYeZ3TInI9/ (@niki.aroca, inspired by it)
- Summary: Zoom through, pop-in, liquid transition, count-up, particles, mask transition, kinetic typography, shape morph, parallax, glitch, burst, shape transition, typewriter, motion trail, flip, liquid motion, line draw, overshoot, light sweep, impact shake. Sources of each example are in the comments. On the web: GSAP (ScrollTrigger, SplitText, MorphSVG) or Framer Motion; for video: Remotion.
- Tags: #motion #animation #webdesign #platform-instagram

## Less is more with accent colors
- Date: 2026-12-01, sent by @kostas_tsaou
- Link: https://www.instagram.com/reel/Df2ibEEx8TL/ (@charles.unemployed)
- Summary: Use accent colors sparingly on landing pages; comment "accent" for his Claude skill.
- Tags: #webdesign #color #landingpage #platform-instagram

## 4 Claude skills that turn it into a motion designer
- Date: 2026-11-26, sent by @costopoulos_
- Link: https://www.instagram.com/reel/Dfrt4DchArp/ (@technerd_stewie)
- Summary: bang-motion (kinetic text, moving camera), vox-director (Vox-style collage explainers, uses paid models), huashu-art-motion (35 painting styles), claude-drawing-skill (83 styles drawn with code, no image model).
- Tags: #claude #video #motion #skills #platform-instagram

## Low poly videos with Claude, no Blender
- Date: 2026-11-26, sent by @costopoulos_ (Kostas asked "what is this Blender?")
- Link: https://www.instagram.com/p/DgLKy4hTAGZ/ (@visualizemy_)
- Summary: One prompt plus six rules makes Claude code PS1-style low poly animations: ~300 triangles, 64px textures, 270×480 render without smoothing, snapped corners, dithered color, a new pose per sentence. Good for cheap explainers. Free prompt in their bio.
- Tags: #lowpoly #claude #explainer #video #platform-instagram

## Bryce 3D (1994) instead of AI
- Date: 2026-11-24, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/Df-_-wOP7vv/ (@djbaskin)
- Summary: Bryce 3D Live event in SF, retro 3D software from 1994. Kostas: use the look for design and have Claude program it by hand. Costo: fun, should be reproducible.
- Tags: #3d #retro #design #platform-instagram

## Who to copy for your UI
- Date: 2026-11-21, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/Df_JNHCSgrE/ (@arshan.adili)
- Summary: Reference products to copy per area: animations from Apple, onboarding from Duolingo, UI design from Linear, typography from Pentagram.
- Tags: #design-references #ui #typography #platform-instagram

## 4 UI libraries for websites (sponsored by Manus)
- Date: 2026-11-21, sent by @costopoulos_
- Link: https://www.instagram.com/p/DeSbT_lEZGL/ (@dylb.ytes)
- Summary: Watermelon UI (ui.watermelon.sh), Manus (manus.im), Cult UI (cult-ui.com), Skiper UI (skiper-ui.com, paid, about $129 per comments). The post is tagged #sponsored / #manuspartner.
- Team notes: Kostas asked if it's promotion or real. Costo already knew 3 of them and is using them for Kostas's site, except Manus (it's for other things).
- Tags: #ui-library #react #sponsored #platform-instagram

## 4 GitHub repos for advanced design effects with Claude Code
- Date: 2026-11-22, sent by @costopoulos_
- Link: https://www.instagram.com/p/DdrK2xeJY15/ (@cindiezhu)
- Summary: 1) React Three Fiber: three.js 3D in React. 2) liquidglass.js: Apple liquid-glass effect. 3) Shader Gradient: animated, customizable React gradients. 4) Liquid logo: chrome liquid-metal effect. Caption tip: treat repos as reference code, check licence/maintenance, have Claude Code isolate the smallest effect in a throwaway branch.
- Team notes: Costo: "1-3 (specifically 1 and 3) are amazingly good, keep them. Make the cheese prototype with these too."
- Tags: #github #claude-code #3d #shaders #effects #platform-instagram

## Claude turned a website into a runway
- Date: 2026-11-22, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DgAx1slu6Ml/ (@vikkibreusova)
- Summary: A fashion site ("vyrn.") built with Claude where models walk across the page like a runway. Instructions offered by commenting "Fashion".
- Tags: #ai-design #claude #web-design #inspiration #platform-instagram

## 5 Claude Code tools for better design
- Date: 2026-11-22, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DdshHpFpqdi/ (@imaginetechz)
- Summary: 1) Taste skill: gives Claude better design taste. 2) Web design guidelines: audits what Claude built against design guidelines. 3) Awesome design: design references and systems (type, color, spacing, components). 4) Image to code: recreate a screenshot. 5) Playwright CLI: Claude opens a browser, clicks around and screenshots to verify.
- Tags: #claude-code #design-workflow #playwright #platform-instagram

## AI slop vs. senior designer
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DfGCFq_KBl7/ (@griffinwooldridge1, product designer who teaches designers to build with AI)
- Summary: Side-by-side of a generic AI-generated design and the same thing reworked by a senior designer. The point: AI output needs a designer's taste on top.
- Tags: #ai-design #design-quality #platform-instagram

## 3D websites: scale is created, not modeled (Textura)
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DfNjy41O_KF/ (@textura.eu, prompts at getlayers.ai)
- Summary: A grid of 3D hero sites, plus a lesson: a 3D object only feels big or small through cues like camera distance and lens, depth of field, motion speed, particles/fog and one reference detail. Big things move slowly and fill the frame from below; small things get crisp detail and shallow focus. Prompts offered by commenting "Claude".
- Team notes: Costo: "this will be great for us, for the graph and the predictions". Kostas: "let's see how legit". Devin commented "Claude" from @rizztral on 2026-11-23 and is waiting for their DM. 2026-11-24: Costo also commented on both the textura.eu and ngocbuildswebsites posts to test whether they hand-pick who gets a reply.
- Tags: #3d #web-design #prompts #claude #platform-instagram

## Designers keep cooking (Claude + Figma)
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DfXIzn6sis3/ (@xitij)
- Summary: Designer showcase of what you can build combining Claude with Figma.
- Tags: #claude #figma #design #platform-instagram

## Two colors build the atmosphere, one accent pulls you closer
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DflEJartKy2/ (@niki.aroca)
- Summary: Color rule for UI: two base colors set the mood, a single accent color directs attention.
- Tags: #color #ui #design-rule #platform-instagram

## "AI websites are so bad"
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/Dd7SnmIBPDT/ (@marcelodesignxh)
- Summary: Web designer critique of typical AI-generated websites and why they look generic.
- Tags: #web-design #ai-critique #claude #platform-instagram

## Opus 5.5 + Higgsfield interactive site
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/DfRwdvPu1Qb/ (@ngocbuildswebsites)
- Summary: An interactive, cinematic website (underwater/landscape 3D scenes) built with Claude Opus 5.5 and Higgsfield AI visuals. Prompt and site offered by commenting "BUILD".
- Team notes: Kostas: "Comment build Devin". Costo: comment BUILD, forward what they send, and use it for the cheese site. Devin commented "BUILD" from @rizztral on 2026-11-23 and is waiting for their DM.
- Tags: #3d #web-design #higgsfield #claude #platform-instagram

## 20 niche UI tricks to fix an AI slop website
- Date: 2026-11-23, sent by @kostas_tsaou
- Link: https://www.instagram.com/p/Df-a8cRBQ_x/ (@murphmaxxing)
- Summary: Checklist of the tells that make a site look AI-made: purple gradient, gradient text, glow, glossy blob, emoji in the nav, and 15 more. Based on "unslop" by Damir Sokolovsky (@heydamir on X). Full guide plus a Claude Code "de-slop" prompt offered by commenting "FIX".
- Tags: #ai-slop #ui #claude-code #checklist #platform-instagram

## GetLayers AI: cinematic site templates as prompts
- Date: 2026-11-24, sent by @costopoulos_
- Link: https://www.getlayers.ai/ (the textura agency's product)
- Summary: Paid library of website templates, 3D WebGL scenes, animated backgrounds and gradients, each copyable as one prompt to paste into your AI so the site doesn't look AI-made. Templates by industry (SaaS, fintech, AI, health, logistics, e-commerce), claims 98-100 PageSpeed and full SEO/meta, separate laptop/tablet/mobile layouts, a real Next.js source with agent rules, plus an MCP server and Figma plugin. New templates weekly.
- Team notes: This is where the textura.eu "comment Claude" funnel leads.
- Tags: #3d #templates #prompts #web-design #mcp #platform-web
