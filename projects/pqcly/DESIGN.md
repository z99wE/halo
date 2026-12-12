# GetPQCly — DESIGN.md (Trigger.dev-style dev-tools system)

version: alpha
name: "GetPQCly"
website: "https://getpqcly.pages.dev"
description: >-
  Charcoal near-black canvas with one electric-lime CTA, Satoshi Variable 600 display over
  Geist 300 body, GeistMono for all code, binary 4px-or-pill radius, graph-paper hairline grid.
  Applied to the getpqcly marketing app (Cloudflare Pages) and the HF static Space.

seo:
  title: "GetPQCly — PQC migration agent UI: electric lime on charcoal"
  metaDescription: "GetPQCly's charcoal canvas, single #a8ff53 CTA, Satoshi 600 display over Geist 300 body, GeistMono code."

colors:
  primary: "#a8ff53"          # electric lime — CTA-only, sole chromatic voltage
  accent-lime-soft: "#d9f07c"  # code comments only
  canvas: "#1c1e21"           # page floor (charcoal, not pure black)
  surface-deep: "#121317"    # footer + code blocks
  surface-1: "#272a2e"        # card fill / borders
  surface-2: "#3b3e45"        # hairline + secondary button border
  ink: "#e5e7eb"              # brightest text
  ink-bright: "#d7d9dd"       # body text on dark
  ink-muted: "#878c99"        # muted paragraphs
  ink-soft: "#b5b8c0"
  hairline: "#3b3e45"

typography:
  display-xl: { fontFamily: "Satoshi Variable", fontSize: "60px", fontWeight: 600, lineHeight: "60px" }
  display-lg: { fontFamily: "Satoshi Variable", fontSize: "48px", fontWeight: 600, lineHeight: "48px" }
  display-md: { fontFamily: "Satoshi Variable", fontSize: "36px", fontWeight: 600, lineHeight: "40px" }
  heading-lg: { fontFamily: "Satoshi Variable", fontSize: "30px", fontWeight: 600, lineHeight: "36px" }
  body-md:    { fontFamily: "Geist", fontSize: "16px", fontWeight: 300, lineHeight: "24px" }
  body-sm:    { fontFamily: "Geist", fontSize: "14px", fontWeight: 300, lineHeight: "20px" }
  button-md:  { fontFamily: "Geist", fontSize: "16px", fontWeight: 400, lineHeight: "24px" }
  nav-link:   { fontFamily: "Geist", fontSize: "14px", fontWeight: 400, lineHeight: "20px" }
  mono-md:    { fontFamily: "Geist Mono", fontSize: "14px", fontWeight: 400, lineHeight: "20px" }

rounded:
  none: "0px"
  sm: "4px"        # cards, code panels, CTA — the only content radius
  full: "9999px"   # tag chips only

spacing:
  xxs: "2px"; xs: "4px"; sm: "6px"; base: "8px"; md: "12px"; lg: "16px"; xl: "28px"; 2xl: "40px"

notes:
  - Lime appears only on primary CTAs (hero "Start migrating", nav CTA, Space send button).
  - Body copy is Geist 300 in ink-muted — documentation register, not marketing white.
  - No shadow tier; elevation via surface-deep vs canvas tonal lift + hairline borders.
  - Graph-paper grid: 1px #3b3e45 at 35% opacity, 56px cells, behind content.
  - Fonts: Satoshi Variable via Fontshare CDN; Geist + Geist Mono via Fontsource (bundled in app, CDN on Space).
