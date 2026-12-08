#!/usr/bin/env bash
# End-to-end OpenHealth QA pipeline. Needs .env filled (see .env.example).
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f .env ] && . ./.env; set +a

python data/collect_sources.py        --out data/raw/passages.jsonl
python data/generate_qa.py            --in data/raw/passages.jsonl --out data/processed/qa.jsonl
python data/generate_trajectories.py  --in data/raw/passages.jsonl --out data/processed/trajectories.jsonl
python data/build_dataset.py          --in data/processed/qa.jsonl

# Training runs on a GPU host (Modal / NVIDIA / HF Jobs) with whitehalo==1.3.0:
#   whitehalo launch sft configs/sft-llama31-8b-health-agent-lora.yaml -n 1 -- --report_to=none
# Online GRPO with White Circle policies (create them first):
#   halo run create-whitecircle-policies policies.json --environment <env-id>
#   WHITECIRCLE_API_KEY=wc-... whitehalo launch grpo/online configs/grpo-online-health-whitecircle.yaml -n 1 -- --report_to=none

# Eval base vs fine-tuned (held-out MCQ + PubMedQA/MedMCQA):
#   python eval/run_eval.py --model meta-llama/Llama-3.1-8B-Instruct \
#       --adapter ../../checkpoints/sft-llama31-8b-openhealth-agent-lora
#   python eval/run_benchmarks.py --model meta-llama/Llama-3.1-8B-Instruct \
#       --adapter ../../checkpoints/sft-llama31-8b-openhealth-agent-lora --n 500

# Free serving on Cloudflare Workers AI:
#   bash serve/upload_lora.sh ../../checkpoints/sft-llama31-8b-openhealth-agent-lora
#   cd serve && npx wrangler deploy
