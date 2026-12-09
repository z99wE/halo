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

## Data generation (FROZEN — Dec 10)

**FINAL DATASET: 10,278 unique verified pairs** — 10,073 train / 205 test on `sf0Jmn/pqcly-sft`. Composition: ~5,100 grounded synthetic, ~2,900 real-code (Linkup + Firecrawl pools, 690 harvested snippets incl. SO/GitHub/arXiv/IACR), 529 multi-turn self-correction (from 4,417 repair traces), remainder prior batches across NINE teacher lineages (DeepSeek, Nemotron, Mistral, Kimi, Claude, GLM, GPT-5-mini, Gemini, Muse). Every pair passes the mechanical grader; contamination audit CLEAN (81 probes vs all pairs); eval-overlap purge gates every push. 20 sealed wild-eval tasks excluded.

**Training: COMPLETE — EP1 SFT on HuggingFace Jobs** (job 6b197a0e521aa6716e047ce8): 166 steps, 2 epochs, 33.5 min on 1xH200, final train_loss 0.143, 14.3M output tokens, token accuracy 96.4%. Adapter live at sf0Jmn/pqcly-qwen3.6-35b-lora/adapter/checkpoint-166. Total training spend under $8 (including two cheap pre-training aborts: FSDP dtype conflict, fp32 OOM — both caught before compute; plus fla#640 tilelang fix at first backward).

**Next: evals** — base vs adapter pass@1/pass@k on 21 synthetic held-out + 20 sealed wild tasks; frontier zero-shot baselines; measured numbers into manifest/writeup.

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
