# Patchwright — post-hackathon business model (free to monetize, B2B)

## Product
Autonomous SWE-fix agent on open weights (Qwen3-8B, Apache-2.0 — ours forever, no Halo
dependency at runtime). Given a GitHub issue + repo, it emits a **test-verified** PR.
Self-improving via RLSVR loop; self-verifying at inference (S* pass@k). Not a chatbot.

## Why this market (proven, profitable comps)
- **CodeRabbit**: ~$50M ARR, $1.5B valuation, 8,000+ paying businesses — AI code *review*
- **Cognition (Devin)**: $492M+ ARR, $25B+ valuation — autonomous SWE *agents*
- **GitHub Copilot**: 4.7M paid users; Cursor ~$4B ARR
- Market 2026: AI-native dev tools are the fastest-growing enterprise spend category.

## The moat
Review bots (CodeRabbit, Greptile, Qodo) **comment**; Patchwright **ships** — every PR it
opens has already passed the repo's tests (executable verification, not LLM-judged). That is
a checkable, defensible difference enterprises can audit.

## Monetization (open-core; the Apache-2.0 weights stay free forever)
| Tier | Price | What |
|---|---|---|
| Open weights (HF) | free | Apache-2.0 model + CLI — community, hiring funnel, brand |
| Cloud bot (SaaS) | $20–49 / repo / mo | GitHub App: issue → verified PR; hosted on **Baseten** |
| Team | per-seat | PR review queue, analytics, Slack/Linear |
| Enterprise self-hosted | $50k–250k / yr + SLA | VPC deploy, SSO, audit logs, custom verifiers |
| Usage API | per verified PR | pay only when tests pass |

## Costs after the hackathon
- Demo/community: **$0** — HF ZeroGPU Space, CLI on user machines
- Cloud bot inference: Baseten (keys in hand) or Nebius Token Factory for data gen/labeling at scale — usage-based, only when customers use it
- No 24/7 GPU needed unless enterprise traffic demands it

## Competition answer ("aren't others doing this?")
Yes — but they review, we verify-and-ship. Ship nothing unverified = the trust moat.
Positioning line: *"CodeRabbit tells you what's wrong. Patchwright opens the PR that fixes it — green."*
