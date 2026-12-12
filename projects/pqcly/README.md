# Pqcly — the quantum-proof migration agent 🦉

Post-trained with **Halo** on **Qwen/Qwen3.6-35B-A3B** (track `ft-hf`), Pqcly takes
classical RSA/ECC code and emits a **unified-diff patch to NIST PQC
(ML-KEM-768 / ML-DSA-65, FIPS 203/204)** — and every patch is **proven by an
executable mechanical verifier**, not by an LLM's vibes. Not a chatbot: a worker
whose output is graded mechanically.

Mascot: Pqcly, a fluffy intelligent owl (`assets/pqcly-mascot.svg`).

## Results at a glance (measured, sealed 41-task eval, RTX 6000 PRO)

| Model | pass@1 | pass@4 (verifier in loop) |
|---|---|---|
| Qwen3.6-35B-A3B base | **0.0%** | — |
| DeepSeek-V4.1-Flash zero-shot | 29.3% | — |
| Nemotron-3-ultra-550B zero-shot | 31.7% | — |
| Muse-ember free zero-shot | 51.2% | — |
| **Pqcly (this work)** | **63.4%** | **92.7%** (100% on the 21 held-out) |

Public real-repo proxies (PQCMigrate-Bench / PQCImplement-Bench source repos):
0/19 and 0/8 strict for *every* model single-shot — but Pqcly's diffs are
PQC-introducing on 15/19 with **89% mean hunk context-match**; the gap is the
all-or-nothing apply gate, which the self-verify retry loop closes. Full honest
breakdown in [WRITEUP.md](../../WRITEUP.md).

## Demo videos (real eval output, no mockups)

![Pqcly vs frontier, side by side](demo/pqcly_side_by_side.gif)

- `demo/pqcly_side_by_side.mp4` — 22s, 1080p: line-by-line hit/miss diffs from the sealed eval + a real frontier split-screen
- `demo/pqcly_side_by_side_v3.mp4` / `.gif` — frontier comparison with a **real gpt-oss-120b output via the HF router** (graded fail: prose, no diff) vs pqcly's passing diff on the same sealed task; raw evidence in `eval/hf_frontier_sample.json`
- `demo/pqcly_side_by_side_v2.mp4` — same with the real claude-sonnet-4.5 sample (`eval/claude_sealed_sample*.json`)
- `demo/pqcly_side_by_side_v4.mp4` / `.gif` — **latest gpt-5.6-sol via the OpenAI API** (real output, graded fail) vs pqcly's passing diff; evidence in `eval/openai_gpt-5_6-sol_sample.json` + `openai_gpt56sol_batch.json`
- `demo/pqcly_side_by_side_v5.mp4` / `.gif` — **gpt-6.3-astra (latest OpenAI, on your platform key) vs pqcly**, model names in big type on both panes; evidence in `eval/openai_gpt63astra_sample.json` + `openai_gpt63astra_batch.json`
- `demo/pqcly_split_screen.gif` / `.mp4` — 27s metrics split-screen (63.4% vs frontier 29–51%, 92.7% pass@4, 89% hunk-match honesty)
- `demo/pqcly_results_terminal.mp4` — 16s terminal replay of all measured results

## Pipeline

```mermaid
flowchart LR
    A[Classical code<br/>RSA / ECC / X25519] --> B[Prompt pool<br/>12×12×12 lang×primitive×context]
    B --> C[Multi-teacher generation<br/>NVIDIA NIM · Nebius · Mistral · OpenRouter]
    C --> D[Mechanical gate<br/>valid diff · no classical in + lines · FIPS params]
    D --> E[Contamination audit<br/>vs sealed eval sets]
    E --> F[Halo SFT LoRA<br/>Qwen3.6-35B-A3B]
    F --> G[Mechanical verifier<br/>apply · KATs · CBOM · constant-time]
    G --> H[Self-verify pass@k<br/>63.4% → 92.7%]
    F -. attempted, stopped: NCCL on HF Jobs .-> I[Online GRPO + White Circle policies<br/>reward = verifier, judge-free]
```

```mermaid
flowchart TB
    subgraph EVAL[Eval tiers — all reported, none hidden]
        T1[Tier 1 · sealed synthetic held-out · 21 tasks<br/>76.2% pass@1 / 100% pass@4]
        T2[Tier 2 · wild real snippets · 20 tasks<br/>50.0% pass@1 / 85.0% pass@4]
        T3[Tier 3 · public repo migrations · 19+8 tasks<br/>0 strict — 89% hunk context-match]
    end
    EVAL --> V[Same mechanical grader + identical prompts for base, adapter, frontier]
```

## Layout

- `configs/` — Halo SFT (LoRA) + online GRPO configs
- `data/` — teacher pair generation + contamination audit + dataset push
- `train/self_improve.py` — RLSVR self-improvement loop (arXiv 2607.23802)
- `inference/self_verify.py` — S\* self-verifying inference, pass@1 → pass@k
- `eval/` — mechanical grader, sealed tasks, public-bench harvesters, failure analysis, White Circle scoring
- `grpo/` — online GRPO attempt: verifier reward patch + launch scripts + diagnosis
- `demo/` — terminal replay video of the measured results + web demo
- `assets/`, `DESIGN.md` — brand system and mascot
- `BUSINESS.md` — open-core B2B model

## Run

```bash
cp .env.example .env && bash run_pipeline.sh
whitehalo launch sft projects/pqcly/configs/sft-qwen3.6-35b-a3b-pqcly-lora.yaml -n 1 -- --report_to=none
python projects/pqcly/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora
python projects/pqcly/eval/failure_analysis.py   # public-bench failure breakdown
```

## IP / cost

Apache-2.0 base model, published methods, NIST-free task — commercially usable.
Post-hackathon: $0 demo (HF ZeroGPU Space), cloud bot on Baseten usage-based,
data generation on Nebius. See `BUSINESS.md`.
