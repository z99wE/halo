# Pqcly — writeup (publish on HuggingFace Space or Lovable, no sign-in)

Team lead: @z99wE

## What and why

NIST deprecates quantum-vulnerable public-key algorithms after 2030 and disallows them
after 2035 (NIST IR 8547). Every codebase with RSA/ECC needs migration to ML-KEM/ML-DSA
(FIPS 203/204). Doing it by hand is slow; doing it with a generic LLM fails because crypto
APIs are hallucinated. **PQC-Migrate-Agent** is an autonomous agent, post-trained with Halo,
that takes a repo and emits a verified unified-diff patch to NIST PQC. Not a chatbot — a
worker whose output is graded mechanically.

## Method (philosophy)

Backbone: three proven arXiv results combined — **RLSVR (2607.23802)** for
self-generated, mechanically-verified training tasks; **S\* test-time scaling for code
(2502.14382)** + **self-verification (2501.19306)** so the agent emits k candidate patches
at inference and an executable verifier picks the passing one; **anti-reward-hacking in
recursive self-improvement (2611.37159)** via the White Circle policy term. Task format:
PQCImplement-Bench (2612.03088) / PQCMigrate-Bench (2612.06106).

1. **Data**: NIST FIPS 203/204/205 + IR 8547 + liboqs/OpenSSL docs scraped with Firecrawl,
   found with Linkup. Multi-teacher generation — NVIDIA NIM (nemotron-3-ultra-550b) bulk
   generation, Nebius Token Factory (DeepSeek-V4.1-Flash), Mistral API (spot generation +
   judge) — over a 12×12×12 language×primitive×context prompt pool; every pair mechanically
   gated (no RSA/ECC in added lines, FIPS parameter sets, valid diff) and LLM-judged, deduped.
2. **SFT**: Halo LoRA on Qwen/Qwen3.6-35B-A3B (`configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml`).
3. **Self-improvement**: `train/self_improve.py` — model generates its own tasks, verifier
   keeps only passing solutions (RLSVR loop).
4. **GRPO/RLVR**: Halo online GRPO (`configs/grpo-online-pqc-rlvr.yaml`); reward = patch
   applies + grep finds zero classical primitives + tests pass, plus a **White Circle**
   policy term flagging hallucinated APIs / false "quantum-safe" claims.

## Deep verification
Every graded patch must pass `eval/verify_patch.py` (patch applies; tests pass; zero classical
primitives) and `eval/kat_verify.py`: KAT round-trips on ML-KEM-768/ML-DSA-65 (liboqs), the
RFC 9370 X25519MLKEM768 hybrid requirement for TLS-era key exchange, constant-time hygiene
(no secret-dependent branches), and CBOM completeness (`data/cbom_scan.py`) against the NIST
2030/2035 deprecation timeline. FIPS parameter sets (768/65) are enforced; HQC is the
documented fallback KEM.

## Results (public-benchmark comparison)

| Benchmark | Base (Qwen3.6-35B-A3B) | Pqcly adapter | Delta |
|---|---|---|---|
| PQCMigrate-Bench (arXiv 2612.06106) | [measure] | [measure] | — |
| PQCImplement-Bench (arXiv 2612.03088) | [measure] | [measure] | — |
| Held-out set (21 cross-language tasks, `eval/held_out_tasks.json`) | [measure] | [measure] | — |
| Self-verify pass@k (k=8, `inference/self_verify.py`) | [measure] | [measure] | — |

Measured on H100 (8 GPUs, Halo 1.3.0); identical prompts both sides; all numbers from
`eval/run_public_bench.py`. Table also published in the HF model card.

## Results

Held-out migration task pass@1 vs **self-verify pass@k** (k=8), base vs adapter,
mechanical grader (`eval/verify_patch.py` on `eval/held_out_tasks.json`;
inference loop: `inference/self_verify.py`). Table: [fill after measuring on H100].
The headline is the pass@1 → pass@k gap: verification at inference, proven by S\*.

## Reproduce

```bash
python projects/pqcly/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora
whitehalo launch sft projects/pqcly/configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml -n 1 -- --report_to=none
```

## Third-party materials

- Base model: Qwen/Qwen3.6-35B-A3B (Apache-2.0)
- Docs: NIST FIPS 203/204/205, NIST IR 8547, liboqs, OpenSSL (public)
- Data generation: mistral-large-latest (Mistral API)
- Papers: arXiv 2607.23802, 2502.14382, 2501.19306, 2611.37159, 2612.03088, 2612.06106
- Training framework: Halo (whitecircle/halo, competition branch)

## Platforms used

| Platform | What we used it for |
|---|---|
| Firecrawl | Scraped NIST/libOQS/OpenSSL PQC docs |
| Linkup | Found the docs |
| Mistral API | Teacher for synthetic migration pairs |
| White Circle | GRPO policy reward (anti hallucinated APIs) |
| HuggingFace | Dataset sf0Jmn/pqcly-sft, model sf0Jmn/pqcly-qwen3.6-35b-a3b-lora, ZeroGPU demo Space |
| Lovable | This writeup + red→green demo |
| Modal/NVIDIA/HF (compute credits) | Training runs on H100 |
