#!/usr/bin/env bash
set -euo pipefail
cd /workspace
python3 -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-qwen3.6-35b-lora', local_dir='/workspace/adapter_repo', token='$HF_TOKEN')"
python3 /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged
python3 -m pip install -q datasets 2>&1 | tail -1 || true
cd /workspace/code/eval
CODE_BENCH_CH=6 python3 -u run_code_bench.py --model /workspace/merged --tag adapter_chat --chat-template --out /workspace/code_bench_adapter_chat.json
# base model is evaluated via the HF router API (eval/run_code_bench_router.py), not on GPU
