# OpenHealth QA — plain-language public-health Q&A with Halo

Post-training track `ft-hf` (Halo Competition): fine-tune **`meta-llama/Llama-3.1-8B-Instruct`**
with **Halo** (LoRA SFT, optional offline GRPO) into a plain-language health-information
assistant for the general public, and serve the adapter **free on Cloudflare Workers AI**.

## Pipeline

```
public sources (MedlinePlus, NIH, WHO, CDC)
   │  Firecrawl (scrape) + Linkup (search)          -> data/collect_sources.py
   ▼
source passages
   │  Mistral API (mistral-large-latest) generates + self-filters Q&A pairs
   ▼                                              -> data/generate_qa.py
SFT dataset (messages format) on HuggingFace    -> data/build_dataset.py
   │  Halo SFT (LoRA)  whitehalo launch sft ...    -> configs/sft-llama31-8b-health-lora.yaml
   ▼  (optional) offline GRPO with White Circle reward on agentic trajectories
adapter on HuggingFace                          -> configs/grpo-offline-health.yaml
   │  wrangler ai finetune create (BYO LoRA)      -> serve/upload_lora.sh
   ▼
Cloudflare Worker, free inference tier          -> serve/worker.js
```

## Why this task

Health questions are the most common thing people ask small models, and the most common
place they get confidently wrong answers. A small, open, fine-tuned model that answers in
plain language, cites its sources, and says "ask a doctor" for anything diagnostic is
useful to the general public and cheap to serve.

## Why Llama-3.1-8B as the base (and not MedGemma)

MedGemma is itself just a post-trained Gemma — the medical ability comes from the fine-tune,
not the base weights, which is exactly what this track rewards. The base choice is constrained
by two hard requirements:

1. **Halo must train it.** Llama-3.1-8B is in Halo's supported "any HF model with a
   `tp_plan`" row (standard FSDP, TP-capable, LoRA verified). Gemma 3 / MedGemma checkpoints
   are multimodal and not in Halo's compatibility matrix — risky with 5 days left.
2. **Free inference on Cloudflare.** Workers AI BYO-LoRA only accepts adapters whose
   `model_type` is `llama`, `mistral`, or `gemma` **and** whose base matches a Cloudflare
   `-lora` variant. `@cf/meta-llama/llama-3.1-8b-instruct-lora` is exactly that; a MedGemma
   adapter would not load, and self-hosting a 4B+ model is not free.

## Public benchmarks

Besides our held-out set (`eval/held_out.json`), base and fine-tuned adapter are scored with
identical 5-shot prompts on **PubMedQA (pqa_labeled)** and **MedMCQA (validation)** via
`eval/run_benchmarks.py`. Results (base vs fine-tuned, deltas) go into the HuggingFace model
card and the public writeup — the public leaderboard-style comparison.

## Layout

- `configs/` — Halo training configs (SFT LoRA + offline GRPO)
- `data/` — collection (Firecrawl/Linkup), generation (Mistral), dataset build (HF hub)
- `eval/` — held-out eval, base vs fine-tuned
- `serve/` — Cloudflare Worker + wrangler config + LoRA upload
- `run_pipeline.sh` — end-to-end driver
- `.env.example` — keys needed (never commit `.env`)

## Quick start

```bash
cp .env.example .env        # fill in HF_TOKEN, FIRECRAWL_API_KEY, LINKUP_API_KEY, MISTRAL_API_KEY, WHITECIRCLE_API_KEY
bash run_pipeline.sh        # collect -> generate -> dataset -> (train on GPU host) -> eval -> serve
```

Training needs Hopper/Blackwell GPUs; launch it on a compute provider with `whitehalo`:

```bash
pip install whitehalo==1.3.0
whitehalo setup
whitehalo launch sft projects/health-qa/configs/sft-llama31-8b-health-lora.yaml -n 1 -- --report_to=none
```
