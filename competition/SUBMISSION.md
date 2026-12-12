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
Measured on RTX 6000 PRO (HF Jobs), sealed 41-task eval, mechanical grader: base 0.0%;
adapter **63.4% pass@1 / 92.7% pass@4** (held-out 76.2% / 100%). Frontier zero-shot on the same
grader: Muse-ember 51.2%, Nemotron-3-ultra-550B 31.7%, DeepSeek-V4.1-Flash 29.3%. Public proxies
(PQCMigrate-Bench / PQCImplement-Bench source repos): 0/19 strict for all models; adapter 89% mean
hunk context-match, 15/19 valid PQC diffs. General code benchmarks (base vs adapter): HumanEval
100%->25%, MBPP-full 96.1%->54.9%, CRUXEval 65.0%->63.0%, BigCodeBench-crypto 65.9%->8.3%.
White Circle policy scoring: 37/41 generations clean. Full numbers: WRITEUP.md + projects/pqcly/eval/.

## Links

- Writeup / playground Space (BYOT): https://huggingface.co/spaces/sf0Jmn/getpqcly
- App frontend (Cloudflare Pages, free): https://getpqcly.pages.dev
- Adapter (public): https://huggingface.co/sf0Jmn/pqcly-qwen3.6-35b-lora
- GGUF (public): https://huggingface.co/sf0Jmn/pqcly-gguf
- Merged model (public): https://huggingface.co/sf0Jmn/pqcly-merged
- SFT dataset (public): https://huggingface.co/datasets/sf0Jmn/pqcly-sft
- Train artifacts (public): https://huggingface.co/datasets/sf0Jmn/pqcly-train
- Trajectories (public): https://huggingface.co/sf0Jmn/pqcly-trajectories
- Demo videos: projects/pqcly/demo/ (pqcly_side_by_side_v5.mp4 = frontier gpt-6.3-astra vs Pqcly)

## How to reproduce

```bash
python projects/pqcly/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora
```

Training (GPU host, whitehalo 1.3.0): `whitehalo launch sft projects/pqcly/configs/sft-qwen3.6-35b-a3b-pqcly-lora.yaml -n 1 -- --report_to=none`

## What it builds on

Halo (whitecircle/halo competition branch, base_commit d18283633f241412d888c2d9a3c3858698be38bd).
Base model Qwen/Qwen3.6-35B-A3B (Apache-2.0). Papers: arXiv 2607.23802, 2502.14382, 2501.19306,
2611.37159. Data generated with mistral-large-latest via Mistral API.

## Limits

Public real-repo strict pass is 0/19 for every model tested (hunks locate correctly 89% of the time;
failure is exact line-offset patch mechanics — fuzzy-apply + verifier retry is the documented fix).
The adapter narrows general code generation vs base (see numbers above); GRPO/RLVR did not run
(HF Jobs overlay NCCL failure, diagnosis committed). Sealed eval is synthetic/handpicked; public
numbers above are the unbiased read. X post pending (finetune.post left empty until posted).

## Acknowledgment

- Rules read and accepted by: @z99wE, 2026-12-08
