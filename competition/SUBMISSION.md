# Submission

## Track

- Track: ft-hf
- Model: Qwen/Qwen3.6-35B-A3B
- Best-use tracks: firecrawl, white-circle, lovable, baseten, nebius
- Team lead: @z99wE
- Branch of the public fork that holds the final code: work

## What changed and why

**Pqcly** post-trains Qwen3.6-35B-A3B with Halo into an autonomous, self-verifying **PQC migration
agent**: given a repo using RSA/ECC, it opens an ML-KEM/ML-DSA (FIPS 203/204) PR with tests green. Not a chatbot — a worker
with mechanical, auditable output. SFT on Mistral-generated issue→patch pairs (seeded via
Linkup/Firecrawl), RLSVR self-improvement loop (arXiv 2607.23802), online GRPO with RLVR
rewards + White Circle policies (arXiv 2611.37159), S* self-verifying inference
(arXiv 2502.14382 / 2501.19306). Open-core B2B product (BUSINESS.md): free Apache-2.0
weights + paid cloud bot on Baseten, data gen on Nebius. Halo unchanged.

## Result

Held-out PQC migration task pass rate, base vs adapter, pass@1 and self-verify pass@k (k=8), graded
mechanically (patch applies + tests pass + no classical primitives). Numbers filled in
`submission.yaml` once measured on H100; not yet measured at this commit.

## How to reproduce

```bash
python projects/quill/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-quill-pqc-lora
```

Training (GPU host, whitehalo 1.3.0): `whitehalo launch sft projects/quill/configs/sft-qwen3.6-35b-a3b-quill-pqc-lora.yaml -n 1 -- --report_to=none`

## What it builds on

Halo (whitecircle/halo competition branch, base_commit d18283633f241412d888c2d9a3c3858698be38bd).
Base model Qwen/Qwen3.6-35B-A3B (Apache-2.0). Papers: arXiv 2607.23802, 2502.14382, 2501.19306,
2611.37159. Data generated with mistral-large-latest via Mistral API.

## Limits

Held-out set small at this commit (5 tasks; expand pre-final). Brand/mascot assets in projects/quill/assets/.

## Acknowledgment

- Rules read and accepted by: @z99wE, 2026-12-08
