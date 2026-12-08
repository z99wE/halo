# Pqcly — the quantum-proof migration agent (mascot: Pqcly the owl)

Deep-tech PQC in the truest sense: an autonomous agent (Halo-trained Qwen3.6-35B-A3B) that migrates
RSA/ECC code to ML-KEM/ML-DSA (FIPS 203/204) and **proves every patch with executable tests**.
Mascot: Quill, a cute fluffy intelligent owl (assets/mascot.svg).

Autonomous PQC migration agent post-trained with **Halo** on **Qwen/Qwen3.6-35B-A3B** (track `ft-hf`).
Given a repo, it emits a unified-diff **PR to NIST PQC** — every PR already test-verified.

## Philosophy (proven arXiv backbone)

1. **RLSVR — arXiv 2607.23802**: self-generated, mechanically-verified training tasks
   (`train/self_improve.py`)
2. **S\* test-time scaling for code — arXiv 2502.14382** + **self-verification
   (2501.19306)**: k candidate patches at inference, executable verifier picks the passing
   one (`inference/self_verify.py`)
3. **Anti-reward-hacking in recursive self-improvement — arXiv 2611.37159**: White Circle
   policy term in GRPO (no fake "fixed" claims, no test-gaming)
Task format: SWE-bench-style issue→patch, graded by the repo's own tests.

## Layout

- `configs/` — Halo SFT + online GRPO (RLVR reward: tests pass) configs
- `data/` — SWE pair generation (Mistral teacher, seeded from public issue/PR data via Linkup/Firecrawl)
- `train/self_improve.py` — RLSVR self-improvement loop
- `inference/self_verify.py` — S* self-verifying inference (pass@1 → pass@k)
- `eval/` — mechanical grader (apply patch + run tests) + held-out tasks
- `demo/` — clickable web demo (`index.html`) + Gradio app for HF ZeroGPU Space
- `export/export_gguf.sh` — on-device GGUF (Jetson/cyberdeck)
- `DESIGN.md` + `assets/` — brand system (blush/plum, 70px cards) and logo/hero SVG
- `BUSINESS.md` — B2B open-core monetization, comps, moat, costs

## Run

```bash
cp .env.example .env && bash run_pipeline.sh
whitehalo launch sft projects/quill/configs/sft-qwen3.6-35b-a3b-swefix-lora.yaml -n 1 -- --report_to=none
python projects/quill/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-swefix-lora
```

## IP / cost
Apache-2.0 base, published methods, NIST-free task — fully yours, commercially usable.
Post-hackathon: $0 demo (ZeroGPU), cloud bot on Baseten usage-based, data gen on Nebius.
