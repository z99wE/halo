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
