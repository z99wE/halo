# PQC-Migrate-Agent — autonomous post-quantum code migration agent (Halo, ft-hf)

Not a chatbot: **input = a code repo, output = a patch** that replaces RSA/ECC with
NIST PQC (ML-KEM / ML-DSA / SLH-DSA, FIPS 203/204/205). Graded mechanically:

1. repo's own tests pass (`pytest` / `go test` / `npm test`),
2. `grep` finds zero remaining classical public-key primitives,
3. patch applies cleanly to the base commit.

Fully autonomous — judges feed it fixed repos; no user paste, no upload UI.

## Philosophy (arXiv backbone)

Three proven ideas, combined into one agent that checks its own work:

1. **RLSVR — arXiv 2607.23802**: the agent generates its *own* migration tasks; only
   mechanically-verified solutions become training signal (self-improvement, no human
   labels). Loop in `train/self_improve.py`.
2. **S\* test-time scaling for code — arXiv 2502.14382** + **self-verification
   (arXiv 2501.19306)**: at inference the agent emits k candidate patches and an
   *executable* verifier picks the passing one (`inference/self_verify.py`) — proven
   Pass@k gains, and immune to LLM-judge reward hacking because the checker is exact.
3. **Anti-reward-hacking in recursive self-improvement — arXiv 2611.37159**: White Circle
   policy term in GRPO flags hallucinated PQC APIs / false "quantum-safe" claims.

Task format follows **PQCImplement-Bench (2612.03088)** / **PQCMigrate-Bench (2612.06106)**.
The 2050 story: an autonomous engineer that migrates code to post-quantum standards and
*proves every patch with tests before shipping it*.

## Pipeline

```
NIST FIPS 203/204/205 + migration guidance + liboqs/OpenSSL docs
   │  Firecrawl scrapes, Linkup finds            -> data/collect_pqc_docs.py
   ▼
Mistral teacher generates (classical code -> PQC patch + test) pairs, self-filtered
                                                 -> data/generate_migration_pairs.py
   │  Halo LoRA SFT                               -> configs/sft-qwen3-8b-pqc-lora.yaml
   ▼  Halo online GRPO, RLVR reward = tests pass + grep clean, White Circle policy term
                                                 -> configs/grpo-online-pqc-rlvr.yaml
   │  eval: held-out repos, mechanical graders    -> eval/verify_patch.py, eval/held_out/
   ▼  merge + GGUF quantize for on-device runs   -> export/export_gguf.sh (Jetson/cyberdeck)
```

## Run

```bash
cp .env.example .env && bash run_pipeline.sh
# training on GPU host (whitehalo 1.3.0):
whitehalo launch sft projects/pqc-migrate-agent/configs/sft-qwen3-8b-pqc-lora.yaml -n 1 -- --report_to=none
# eval base vs adapter:
python projects/pqc-migrate-agent/eval/run_eval.py --model Qwen/Qwen3-8B --adapter checkpoints/sft-qwen3-8b-pqc-lora
```

## IP / cost

Apache-2.0 base (Qwen3-8B), NIST PQC algorithms royalty-free, published RLVR methods —
fully yours, commercially usable, no patents. Post-hackathon serving is a CLI agent you run
on demand: $0/mo unless hosted; optional free HF ZeroGPU Space demo.

## Clickable demo

Open `demo/index.html` in any browser — pick a sample (or paste classical crypto code),
click **Migrate**, and the mechanical verifier grades the patch live (PASS/FAIL). Works
standalone with a built-in demo patch; set the HF Space endpoint field to use the real
trained model (deploy `demo/app.py` as a free ZeroGPU HF Space).
