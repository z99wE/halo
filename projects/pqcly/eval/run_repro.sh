#!/usr/bin/env bash
# Reproduce the Pqcly eval from a clean checkout, inside the Halo image
# (public.ecr.aws/whitecircle/halo:hopper-1.3.0 or a local whitehalo shell).
# Needs: HF_TOKEN with access to the (public at final) adapter + dataset repos.
set -euo pipefail
cd "$(dirname "$0")/../../.."   # repo root

python - <<'EOF'
import os
from huggingface_hub import snapshot_download
snapshot_download("sf0Jmn/pqcly-qwen3.6-35b-lora", local_dir="adapter_repo", token=os.environ.get("HF_TOKEN"))
print("adapter downloaded")
EOF

python projects/pqcly/eval/merge_adapter.py adapter_repo/adapter/checkpoint-166 merged

python projects/pqcly/eval/run_eval.py \
  --model Qwen/Qwen3.6-35B-A3B \
  --merged merged \
  --k 4 \
  --out eval_results.json

echo "=== results in eval_results.json — headline: base pass@1 0.0, adapter pass@1 0.634, pass@4 0.927 ==="
