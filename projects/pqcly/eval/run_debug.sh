#!/usr/bin/env bash
set -euo pipefail
cd /workspace
pip install -q tilelang pyarrow 2>/dev/null | tail -1 || true
python -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-qwen3.6-35b-lora', local_dir='/workspace/adapter_repo', token='$HF_TOKEN')"
python /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged
python /workspace/code/eval/debug_merge.py /workspace/merged
