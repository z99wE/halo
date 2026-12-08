# Patchwright — DESIGN.md (brand system, modeled on the MetaMask design-spec format)

version: alpha
name: "Patchwright"
description: >-
  An autonomous, self-verifying software engineer that ships test-passing pull requests.
  Brand borrows the MetaMask playbook: warm blush canvas instead of crypto-dark, deep plum
  ink at display scale, ultra-heavy condensed display type, 70px superellipse cards, and a
  mono voice for code. One audience (engineering teams), so one domain color: plum.

seo:
  title: "Patchwright — the self-verifying engineer that ships fixes"
  metaDescription: "Patchwright reads a GitHub issue, writes the fix, runs the tests, and opens a verified PR. Open weights, self-verifying by construction."

colors:
  ink: "#0a0a0a"
  ink-plum: "#3d065f"          # brand primary — display + structural ink
  canvas: "#ffffff"
  canvas-blush: "#fff1eb"      # page floor (warm, not dark)
  surface-1: "#e9edf6"
  hairline: "#c8ceda"
  accent-chartreuse: "#baf24a" # PASS / verified badge
  accent-bad: "#c81e4a"        # FAIL / classical-bug red
  accent-orange: "#ffa680"     # fox-orange stand-in: the "wrench" mark
  feature-indigo: "#190066"    # enterprise tile

typography:
  display-xl: { fontFamily: "Anybody, 'Arial Narrow', sans-serif (variable width axis ~ Bebas Neue substitute)", fontSize: 160px, fontWeight: 800, lineHeight: 0.95, letterSpacing: -0.02em }
  display-lg: { fontFamily: "Anybody, sans-serif", fontSize: 96px, fontWeight: 800, lineHeight: 1, letterSpacing: -0.015em }
  heading-lg: { fontFamily: "'DM Sans', Nunito, sans-serif", fontSize: 24px, fontWeight: 700 }
  body-md: { fontFamily: "'DM Sans', Nunito, sans-serif", fontSize: 16px, fontWeight: 500, lineHeight: 1.4 }
  code: { fontFamily: "'JetBrains Mono', 'IBM Plex Mono', monospace", fontSize: 14px }

rounded: { sm: 4px, md: 8px, lg: 12px, card: 70px, pill: 9999px }

components:
  hero: blush canvas, plum 160px headline "SHIP THE FIX.", orange wrench triangle marks
  card: white fill, 70px radius
  badge-pass: chartreuse pill, ink text, mono "PASS — tests green"
  badge-fail: red pill, white text, mono "FAIL"
  button-primary: ink fill, white text, pill

assets: ["assets/logo.svg", "assets/hero.svg"]
