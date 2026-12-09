#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f .env ] && . ./.env; set +a

python data/collect_pqc_docs.py
python data/generate_migration_pairs.py --count 600 --append --teacher nvidia --judge nvidia --workers 16
# (merge + HF push happens at the end of each gen run)

# Training (GPU host, 8xH100, whitehalo 1.3.0):
#   whitehalo launch sft configs/sft-qwen3.6-35b-a3b-pqcly-lora.yaml -n 8 -- --report_to=none
# GRPO (vLLM server on GPU 0 + EP=2 train GPUs):
#   WHITECIRCLE_API_KEY=... whitehalo launch grpo/online configs/grpo-online-pqcly-rlvr.yaml -n 3 -- --report_to=none
# Distill student:
#   whitehalo launch sft configs/sft-qwen3-4b-distilled.yaml -n 1 -- --report_to=none

# Eval:
#   python eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter ../../checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora
#   python inference/self_verify.py --model Qwen/Qwen3.6-35B-A3B --adapter ../../checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora --k 8

# On-device export (student or merged teacher):
#   bash export/export_gguf.sh
