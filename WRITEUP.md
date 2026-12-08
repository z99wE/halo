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
   found with Linkup. Mistral teacher generates (classical snippet → PQC patch) pairs,
   pre-filtered mechanically (no RSA/ECC in added lines, real ML-KEM/ML-DSA APIs).
2. **SFT**: Halo LoRA on Qwen/Qwen3.6-35B-A3B (`configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml`).
3. **Self-improvement**: `train/self_improve.py` — model generates its own tasks, verifier
   keeps only passing solutions (RLSVR loop).
4. **GRPO/RLVR**: Halo online GRPO (`configs/grpo-online-pqc-rlvr.yaml`); reward = patch
   applies + grep finds zero classical primitives + tests pass, plus a **White Circle**
   policy term flagging hallucinated APIs / false "quantum-safe" claims.

## Deep verification
KAT round-trips on ML-KEM-768/ML-DSA-65 (liboqs), RFC 9370 hybrid requirement, constant-time
hygiene check, and CBOM completeness vs the NIST 2030/2035 timeline (`eval/kat_verify.py`,
`data/cbom_scan.py`).

## Results (public-benchmark comparison)
Base vs adapter on **PQCMigrate-Bench** (arXiv 2612.06106) and **PQCImplement-Bench**
(arXiv 2612.03088) via `eval/run_public_bench.py`, plus our held-out set
(`eval/held_out_tasks.json`); pass@1 and self-verify pass@k. Results table goes in the
HF model card (public). [fill after measuring on H100]

## Results

Held-out migration task pass@1 vs **self-verify pass@k** (k=8), base vs adapter,
mechanical grader (`eval/verify_patch.py` on `eval/held_out_tasks.json`;
inference loop: `inference/self_verify.py`). Table: [fill after measuring on H100].
The headline is the pass@1 → pass@k gap: verification at inference, proven by S\*.

## Reproduce

```bash
python projects/quill/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora
whitehalo launch sft projects/quill/configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml -n 1 -- --report_to=none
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
| HuggingFace | Dataset sf0Jmn/quill-pqc-sft, model sf0Jmn/pqcly-qwen3.6-35b-a3b-lora, ZeroGPU demo Space |
| Lovable | This writeup + red→green demo |
| Modal/NVIDIA/HF (compute credits) | Training runs on H100 |
