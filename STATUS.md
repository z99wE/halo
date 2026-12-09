# Pqcly — Project Status

**Halo Competition · Track: ft-hf · Model: Qwen/Qwen3.6-35B-A3B (distilled to Qwen3-4B for serving)**

## Data pipeline (in progress)

- NIST PQC reference corpus collected (FIPS 203/204/205, IR 8547, liboqs/OpenSSL docs) via Firecrawl + Linkup.
- Verified (classical → ML-KEM/ML-DSA) migration-pair generation running across three teacher providers in parallel:
  - Nebius Token Factory (DeepSeek-V4.1-Flash)
  - NVIDIA NIM (nemotron-3-ultra-550b-a55b) with GLM-5.3-Flash judge
  - Mistral API (spot-generation + quality judge)
- Every pair passes mechanical gates (patch applies · zero classical primitives · FIPS parameter sets) plus an LLM judge; duplicates deduplicated on write.
- Target: 10,000+ unique verified pairs. Progress flushed incrementally to `projects/pqcly/data/processed/` and pushed to `sf0Jmn/pqcly-sft` (HuggingFace, private until final submission).

## Data generation (grounded, mechanically verified)

**Current: ~2,390 verified pairs across five teacher lineages** — DeepSeek-V4.1-Flash (Nebius Token Factory), Nemotron-550B (NVIDIA NIM), mistral-large, Kimi K3.1 Pro (Fireworks), Claude Sonnet 5.5 (OpenRouter) — plus the earlier description-level batch. Claude batch: 92/100 kept within the $5 OpenRouter cap. Mistral batch: 197/200 (98.5% yield). Dataset on HuggingFace: `sf0Jmn/pqcly-sft` (train 2,344 / test 47), re-pushed at each milestone via `data/push_dataset.py`.

Pairs are now **grounded**: the teacher writes a realistic classical-crypto source file, then a unified diff migrating it to ML-KEM-768 / ML-DSA-65 / X25519MLKEM768. Every pair must pass the mechanical grader before it is kept (diff applies to the classical file, patched result has PQC primitives and zero classical residue); failed pairs get up to 3 verifier-feedback self-repair rounds. Bulk runs (Nebius, NVIDIA NIM, Kimi/Fireworks) write to `data/processed/grounded_*.jsonl`; the merged, deduped dataset auto-pushes to HuggingFace (`sf0Jmn/pqcly-sft`) at the end of each run, and `python3 data/push_dataset.py` pushes on demand. Earlier description-level pairs are retained for breadth. Every grounded pair is re-verifiable: a batch audit re-grades the whole file through the mechanical grader (49/49 passing at last audit).

## Quality assurance

- `eval/verify_patch.py` — mechanical grader (patch application + primitive scan + tests).
- `eval/kat_verify.py` — KAT round-trips (liboqs ML-KEM-768 / ML-DSA-65), RFC 9370 hybrid rule, constant-time hygiene, CBOM completeness.
- `eval/run_public_bench.py` — public-benchmark comparison mode (PQCMigrate-Bench, PQCImplement-Bench).
- `data/cbom_scan.py` — crypto inventory mapped to the NIST 2030/2035 deprecation timeline.
- `tests/test_core.py` — 17-case regression suite for the grader stack (diff applier, grade/deep_grade, KAT structure, CBOM scan, held-out integrity); all green. The suite caught and fixed a real applier bug: `apply_diff` now handles LLM-style diffs (missing hunk positions, no context lines) with a content-search fallback, and graded tests run sandboxed (temp cwd, 60s timeout).

## Next milestones

1. SFT (Halo LoRA) on 8×H100 — configs validated: `projects/pqcly/configs/sft-qwen3-8b-pqcly-pqc-lora.yaml`
2. RLSVR self-improvement rounds + online GRPO with White Circle policy rewards
3. Distillation to Qwen3-4B student on verifier-kept teacher outputs
4. Public-benchmark evaluation (base vs adapter, pass@1 / self-verify pass@k)
5. Writeup, demo deployment, and final submission before Dec 13, 11:59 PM PT

## Partner platforms

Firecrawl & Linkup (reference corpus + held-out task sourcing) · Nebius Token Factory (bulk data generation) · NVIDIA NIM (frontier teacher) · Mistral API (teacher/judge) · White Circle (GRPO policy rewards) · Baseten (model serving for eval/demo) · HuggingFace (dataset, model, demo Space) · Lovable (public writeup).

## Product

Open-core B2B: Apache-2.0 weights + cloud migration bot (per-repo SaaS) + enterprise self-host. See `projects/pqcly/BUSINESS.md`. Brand: `projects/pqcly/DESIGN.md`.
