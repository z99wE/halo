# PQC-Migrate-Agent — writeup (publish on HuggingFace Space or Lovable, no sign-in)

Team lead: @z99wE

## What and why

NIST deprecates quantum-vulnerable public-key algorithms after 2030 and disallows them
after 2035 (NIST IR 8547). Every codebase with RSA/ECC needs migration to ML-KEM/ML-DSA
(FIPS 203/204). Doing it by hand is slow; doing it with a generic LLM fails because crypto
APIs are hallucinated. **PQC-Migrate-Agent** is an autonomous agent, post-trained with Halo,
that takes a repo and emits a verified unified-diff patch to NIST PQC. Not a chatbot — a
worker whose output is graded mechanically.

## Method (philosophy)

Backbone: **RLSVR — arXiv 2607.23802, "From RLVR to RLSVR: task transformation induces
self-verifiable rewards for open-ended LLM self-improvement"** — instead of human labels,
the agent generates its own migration tasks, and only outputs that pass an exact mechanical
checker are kept as training signal. Benchmarks: PQCImplement-Bench (arXiv 2612.03088) and
PQCMigrate-Bench (arXiv 2612.06106) motivate the task format.

1. **Data**: NIST FIPS 203/204/205 + IR 8547 + liboqs/OpenSSL docs scraped with Firecrawl,
   found with Linkup. Mistral teacher generates (classical snippet → PQC patch) pairs,
   pre-filtered mechanically (no RSA/ECC in added lines, real ML-KEM/ML-DSA APIs).
2. **SFT**: Halo LoRA on Qwen/Qwen3-8B (`configs/sft-qwen3-8b-pqc-lora.yaml`).
3. **Self-improvement**: `train/self_improve.py` — model generates its own tasks, verifier
   keeps only passing solutions (RLSVR loop).
4. **GRPO/RLVR**: Halo online GRPO (`configs/grpo-online-pqc-rlvr.yaml`); reward = patch
   applies + grep finds zero classical primitives + tests pass, plus a **White Circle**
   policy term flagging hallucinated APIs / false "quantum-safe" claims.

## Results

Held-out migration task pass rate, base vs adapter, mechanical grader
(`eval/verify_patch.py` on `eval/held_out_tasks.json`). Table: [fill after measuring on H100].

## Reproduce

```bash
python projects/pqc-migrate-agent/eval/run_eval.py --model Qwen/Qwen3-8B --adapter checkpoints/sft-qwen3-8b-pqc-lora
whitehalo launch sft projects/pqc-migrate-agent/configs/sft-qwen3-8b-pqc-lora.yaml -n 1 -- --report_to=none
```

## Third-party materials

- Base model: Qwen/Qwen3-8B (Apache-2.0)
- Docs: NIST FIPS 203/204/205, NIST IR 8547, liboqs, OpenSSL (public)
- Data generation: mistral-large-latest (Mistral API)
- Papers: arXiv 2607.23802, 2612.03088, 2612.06106
- Training framework: Halo (whitecircle/halo, competition branch)

## Platforms used

| Platform | What we used it for |
|---|---|
| Firecrawl | Scraped NIST/libOQS/OpenSSL PQC docs |
| Linkup | Found the docs |
| Mistral API | Teacher for synthetic migration pairs |
| White Circle | GRPO policy reward (anti hallucinated APIs) |
| HuggingFace | Dataset z99wE/pqc-migrate-sft, model z99wE/pqc-migrate-qwen3-8b-lora, ZeroGPU demo Space |
| Lovable | This writeup + red→green demo |
| Modal/NVIDIA/HF (compute credits) | Training runs on H100 |
