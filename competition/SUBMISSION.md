# Submission

## Track

- Track: ft-hf
- Model: Qwen/Qwen3-8B
- Best-use tracks: firecrawl, white-circle, lovable
- Team lead: @z99wE
- Branch of the public fork that holds the final code: work

## What changed and why

PQC-Migrate-Agent post-trains Qwen3-8B with Halo into an **autonomous post-quantum
migration agent** — not a chatbot: given a repo using RSA/ECC, it emits a unified-diff
patch to ML-KEM-768 / ML-DSA-65 (NIST FIPS 203/204). SFT on Mistral-generated migration
pairs grounded in NIST docs (Firecrawl/Linkup), then online GRPO with RLVR rewards
(tests pass + zero classical primitives remain) plus White Circle anti-hallucination
policies. NIST deprecates quantum-vulnerable algorithms after 2030 — this agent does the
migration unattended. Project code: `projects/pqc-migrate-agent/`; Halo itself unchanged.

## Result

Held-out PQC migration task pass rate, base vs adapter, graded mechanically
(`eval/verify_patch.py`: patch applies + grep clean + tests pass) on
`eval/held_out_tasks.json`. Numbers filled in `submission.yaml` once measured on H100;
not yet measured at this commit.

## How to reproduce

```bash
python projects/pqc-migrate-agent/eval/run_eval.py --model Qwen/Qwen3-8B --adapter checkpoints/sft-qwen3-8b-pqc-lora
```

Training (GPU host, whitehalo 1.3.0): `whitehalo launch sft projects/pqc-migrate-agent/configs/sft-qwen3-8b-pqc-lora.yaml -n 1 -- --report_to=none`

## What it builds on

Halo (whitecircle/halo competition branch, base_commit d18283633f241412d888c2d9a3c3858698be38bd).
Base model Qwen/Qwen3-8B (Apache-2.0). Reference docs: NIST FIPS 203/204/205, NIST IR 8547,
liboqs/OpenSSL PQC docs. Data generated with mistral-large-latest via Mistral API.

## Limits

Eval set is small (5 held-out tasks at this commit; expand before final). Single-language
skew (Python/Go/C). Agent emits patches; it does not run CI itself.

## Acknowledgment

- Rules read and accepted by: @z99wE, 2026-12-08
