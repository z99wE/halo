#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f .env ] && . ./.env; set +a
python data/collect_pqc_docs.py
python data/generate_migration_pairs.py
# train on GPU host:  whitehalo launch sft configs/sft-qwen3-8b-pqc-lora.yaml -n 1 -- --report_to=none
# GRPO:                 WHITECIRCLE_API_KEY=... whitehalo launch grpo/online configs/grpo-online-pqc-rlvr.yaml -n 1 -- --report_to=none
# eval:                 python eval/run_eval.py --model Qwen/Qwen3-8B --adapter ../../checkpoints/sft-qwen3-8b-pqc-lora
# on-device export:     bash export/export_gguf.sh ../../checkpoints/sft-qwen3-8b-pqc-lora
